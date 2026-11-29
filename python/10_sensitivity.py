"""Sensitivity: tiers 1 and 2 under nearby versions of the Elam rule.

The published rule (TBT) triggers at the first dead ball under 4:00 of Q4
and sets the target at the leading score plus 8. This reruns the literal
replay and the race model with a target of plus 7 and plus 9, and with the
trigger under 3:00 and under 5:00, so the page can say which conclusions
depend on the exact setting (outside review, November 28, 2026, findings
EE-1 and EE-2). The scoring distributions do not change.

Reads data/events.parquet, output/games.csv, and output/ppp_distributions.csv.
Writes output/sensitivity.csv: one row per rule, league, and season type
(seasons pooled). --check rebuilds in memory and compares.
"""
from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checks  # noqa: E402

replay_mod = importlib.import_module("02_replay")
race_mod = importlib.import_module("05_race_model")

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "sensitivity.csv"
# (trigger: seconds left in Q4, strictly under; target margin). The first
# row is the published rule.
SPECS = [(240.0, 8), (240.0, 7), (240.0, 9), (180.0, 8), (300.0, 8)]


def one_rule(events: pl.DataFrame, games: pl.DataFrame, dist: pl.DataFrame,
             trigger_secs: float, margin: int) -> pl.DataFrame:
    rep = replay_mod.replay(events, games, trigger_secs, margin)
    rg = race_mod.game_races(events, games, rep, dist, margin)
    led = pl.col("trigger_leader") != "tied"
    return (rg.group_by("league", "season_type").agg(
                games=pl.len(),
                unresolved=(pl.col("elam_winner") == "unresolved").sum(),
                flipped=pl.col("flipped").sum(),
                led_games=led.sum(),
                leader_won_clock=(led & (pl.col("trigger_leader") == pl.col("actual_winner"))).sum(),
                leader_wins_elam_league=pl.col("p_leader_league").sum(),
                expected_flips_league=(1 - pl.col("p_actual_league")).sum())
            .with_columns(
                trigger_secs=pl.lit(trigger_secs), margin=pl.lit(margin),
                decided=pl.col("games") - pl.col("unresolved"))
            .with_columns(
                flip_rate=pl.col("flipped") / pl.col("games"),
                flip_rate_decided=pl.col("flipped") / pl.col("decided"),
                unresolved_rate=pl.col("unresolved") / pl.col("games"),
                leader_win_rate_clock=pl.col("leader_won_clock") / pl.col("led_games"),
                leader_win_rate_elam_league=pl.col("leader_wins_elam_league") / pl.col("led_games"),
                expected_flip_rate_league=pl.col("expected_flips_league") / pl.col("games"))
            .with_columns(elam_minus_clock=pl.col("leader_win_rate_elam_league")
                          - pl.col("leader_win_rate_clock")))


def build(events: pl.DataFrame, games: pl.DataFrame, dist: pl.DataFrame) -> pl.DataFrame:
    out = pl.concat([one_rule(events, games, dist, t, m) for t, m in SPECS])
    cols = ["trigger_secs", "margin", "league", "season_type", "games", "unresolved",
            "decided", "flipped", "flip_rate", "flip_rate_decided", "unresolved_rate",
            "led_games", "leader_win_rate_clock", "leader_win_rate_elam_league",
            "elam_minus_clock", "expected_flip_rate_league"]
    return out.select(cols).sort("trigger_secs", "margin", "league", "season_type")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    events = pl.read_parquet(ROOT / "data" / "events.parquet")
    games = pl.read_csv(ROOT / "output" / "games.csv",
                        schema_overrides={"gameId": pl.Utf8, "home_team_id": pl.Utf8,
                                          "away_team_id": pl.Utf8})
    dist = pl.read_csv(ROOT / "output" / "ppp_distributions.csv",
                       schema_overrides={"team_id": pl.Utf8})
    out = build(events, games, dist)
    with pl.Config(tbl_rows=30, tbl_cols=16, tbl_width_chars=240):
        print(out.filter(pl.col("season_type") == "regular"))
    if args.check:
        why = checks.matches(OUT, out)
        print("10_sensitivity check:", "FAILED: " + why if why else "PASSED",
              f"({len(SPECS)} rules)")
        return 1 if why else 0
    out.write_csv(OUT)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
