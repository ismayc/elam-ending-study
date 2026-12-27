"""Verify the R and Python pipelines agree, cell by cell.

Two independent implementations from the same raw inputs: R/01_import.R
reads the raw play-by-play, liveData, and LeagueGameLog files itself and
builds its own event table and game table, and every later R script reads
only R-built tables (since November 28, 2026; before that the R tiers read
Python's event table). So this gate covers the import, the trigger, the
scoring distributions, and every tier.

Tolerance: every compared column must match exactly (text and integers) or
within 1e-9 (rates and model probabilities). The one exception is the
bootstrap endpoints in intervals.csv: random draws cannot match across
languages, so a bootstrap "lo" or "hi" may differ by at most 10% of the
Python interval's width (estimates and Wilson endpoints are still held to
1e-9). The event tables (data/, local) are compared on every column that
later steps read. Non-zero exit on any mismatch, so this gates a commit.

Run after both pipelines:  python python/03_reconcile.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
TOL = 1e-9
BOOT_TOL = 0.10  # share of the interval's width, bootstrap endpoints only

# (python file, R file, join keys)
TABLES = [
    ("games.csv", "games_r.csv", ["gameId"]),
    ("ppp_distributions.csv", "ppp_distributions_r.csv", ["scope", "league", "season", "team_id"]),
    ("replay_games.csv", "replay_games_r.csv", ["gameId"]),
    ("replay_summary.csv", "replay_summary_r.csv", ["league", "season", "season_type"]),
    ("replay_by_margin.csv", "replay_by_margin_r.csv", ["league", "margin"]),
    ("race_games.csv", "race_games_r.csv", ["gameId"]),
    ("race_summary.csv", "race_summary_r.csv", ["league", "season", "season_type"]),
    ("race_by_margin.csv", "race_by_margin_r.csv", ["league", "margin"]),
    ("race_calibration.csv", "race_calibration_r.csv", ["version", "bin"]),
    ("race_calibration_games.csv", "race_calibration_games_r.csv", ["gameId", "race_period"]),
    ("endgame_games.csv", "endgame_games_r.csv", ["gameId"]),
    ("endgame_summary.csv", "endgame_summary_r.csv", ["league", "season", "season_type"]),
    ("endgame_by_margin.csv", "endgame_by_margin_r.csv", ["league", "margin"]),
    ("sensitivity.csv", "sensitivity_r.csv", ["trigger_secs", "margin", "league", "season_type"]),
    ("intervals.csv", "intervals_r.csv", ["metric", "league", "season_type"]),
    ("final_point_games.csv", "final_point_games_r.csv", ["source", "gameId", "race_period"]),
    ("final_point_summary.csv", "final_point_summary_r.csv",
     ["source", "league", "season_type", "window"]),
    ("final_point_need.csv", "final_point_need_r.csv", ["source", "league", "need", "finish"]),
    ("final_point_by_clock.csv", "final_point_by_clock_r.csv", ["league", "clock_bin"]),
    ("tbt_catalogue.csv", "tbt_catalogue_r.csv", ["row"]),
    ("tbt_games.csv", "tbt_games_r.csv", ["game_id"]),
    ("tbt_final_point_summary.csv", "tbt_final_point_summary_r.csv", ["source", "scope"]),
    ("tbt_final_point_need.csv", "tbt_final_point_need_r.csv", ["need", "finish"]),
    ("tbt_rule_difference.csv", "tbt_rule_difference_r.csv", ["later", "earlier"]),
]
EVENT_COLS = ["actionNumber", "period", "secs_left", "teamId", "location", "actionType",
              "subType", "description", "score_h", "score_a", "dead_ball", "feed"]


def as_number(s: pl.Series) -> pl.Series:
    return s.cast(pl.Float64, strict=False)


def compare(py_name: str, r_name: str, keys: list[str]) -> list[str]:
    def read(p: str) -> pl.DataFrame:
        # Keys compare as text: R writes 240 where polars writes 240.0, and
        # an empty key (the league rows of ppp_distributions) reads as null.
        df = pl.read_csv(OUT / p, infer_schema_length=0)
        return df.with_columns(pl.col(k).fill_null("").str.replace(r"\.0$", "") for k in keys)
    py, r = read(py_name), read(r_name)
    cols = [c for c in r.columns if c not in keys]
    missing = [c for c in cols if c not in py.columns]
    if missing:
        return [f"{r_name}: columns not in {py_name}: {missing}"]
    if py.height != r.height:
        return [f"{py_name}: {py.height} rows in Python, {r.height} in R"]
    j = py.select(keys + cols).join(r, on=keys, how="full", suffix="_r", coalesce=True)
    if j.height != py.height:
        return [f"{py_name}: keys do not pair one to one ({j.height} rows after the join)"]
    tol = pl.Series([TOL] * j.height)
    problems = []
    for c in cols:
        a, b = j[c], j[f"{c}_r"]
        # R writes TRUE/FALSE, polars true/false; compare case-blind. Numbers
        # compare as floats so "215" and "215.0" agree.
        num_a, num_b = as_number(a), as_number(b)
        both_num = num_a.is_not_null() & num_b.is_not_null()
        col_tol = tol
        if py_name == "intervals.csv" and c in ("lo", "hi"):
            width = (as_number(j["hi"]) - as_number(j["lo"])).fill_null(0)
            boot = (j["method"] == "bootstrap").fill_null(False)
            col_tol = pl.select(pl.when(boot).then(BOOT_TOL * width)
                                .otherwise(pl.lit(TOL))).to_series()
        num_bad = both_num & ((num_a - num_b).abs() > col_tol)
        txt_bad = ~both_num & (a.fill_null("").str.to_lowercase()
                               != b.fill_null("").str.to_lowercase())
        n = int((num_bad | txt_bad).sum())
        if n:
            first = j.filter(num_bad | txt_bad).select(keys + [c, f"{c}_r"]).row(0)
            problems.append(f"{py_name}.{c}: {n} cells differ, first {first}")
    print(f"{py_name}: {py.height:,} rows x {len(cols)} columns compared, "
          f"{len(problems)} columns differ")
    return problems


def compare_events() -> list[str]:
    paths = [ROOT / "data" / "events.parquet", ROOT / "data" / "events_r.parquet"]
    if not all(p.exists() for p in paths):
        return ["data/events.parquet or data/events_r.parquet missing: run both imports"]
    py, r = (pl.read_parquet(p).select(["gameId", "seq"] + EVENT_COLS) for p in paths)
    if py.height != r.height:
        return [f"events: {py.height} rows in Python, {r.height} in R"]
    j = py.join(r.with_columns(pl.col("seq").cast(pl.Int64)), on=["gameId", "seq"],
                how="inner", suffix="_r")
    if j.height != py.height:
        return [f"events: only {j.height} of {py.height} (gameId, seq) pairs match"]
    problems = []
    for c in EVENT_COLS:
        a, b = j[c], j[f"{c}_r"]
        if a.dtype.is_numeric():
            bad = ((a.cast(pl.Float64) - b.cast(pl.Float64)).abs() > TOL).fill_null(True)
        else:
            bad = a.cast(pl.Utf8).fill_null("") != b.cast(pl.Utf8).fill_null("")
        if bad.any():
            problems.append(f"events.{c}: {int(bad.sum())} rows differ")
    print(f"events: {py.height:,} rows x {len(EVENT_COLS)} columns compared, "
          f"{len(problems)} columns differ")
    return problems


def main() -> int:
    problems = compare_events() + [p for t in TABLES for p in compare(*t)]
    for p in problems:
        print("MISMATCH", p)
    print("03_reconcile:", "FAILED" if problems else "PASSED")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
