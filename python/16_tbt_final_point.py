"""How often a free throw ends a real Elam ending: TBT, 2017 to 2026.

Two TBT sources (docs/design.md, December 9, 2026):
- the catalogue (15_tbt_catalogue.py): every TBT Elam ending 2017 to 2026
  with the type of the final shot. Where the 2024-2026 play-by-play has a
  finish for the same game (13_tbt_import.py, status "ok"), that finish is
  used; the two are compared and every difference is listed.
- the play-by-play alone (2024 to 2026): the same share, plus what the
  winner still needed before its final trip.

The interval is the 95% Wilson interval used in 14_final_point.py, so R can
match it to 1e-9.

Rule periods (December 27, 2026): TBT wrote to Chester that from 2020 a
foul on the floor in the bonus during the Elam Ending gives one free throw
and the ball, and that the data should only go back to 2020 (DATA_SOURCES.md).
So the catalogue rows also get two period scopes, "2017-2019" (the earlier
rule) and "2020-2026" (the current rule, the main TBT figure), and
output/tbt_rule_difference.csv gives the current minus the earlier share
with a Newcombe hybrid score interval (closed form, built from the two
Wilson intervals; Newcombe 1998, method 10).

Writes output/tbt_final_point_summary.csv (source, scope = "all", a year,
or a rule period; races, ft, two, three, ft_share, ft_lo, ft_hi),
output/tbt_rule_difference.csv, and output/tbt_final_point_need.csv (need
by finish, play-by-play games).
--check rebuilds in memory and compares.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checks  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "output" / "tbt_catalogue.csv"
GAMES = ROOT / "output" / "tbt_games.csv"
OUT_SUMMARY = ROOT / "output" / "tbt_final_point_summary.csv"
OUT_NEED = ROOT / "output" / "tbt_final_point_need.csv"
OUT_DIFF = ROOT / "output" / "tbt_rule_difference.csv"
Z = 1.96
# TBT's rule periods: scope label -> first and last catalogue year. The
# bonus-foul change took effect in 2020 (TBT, December 27, 2026).
PERIODS = {"2017-2019": (2017, 2019), "2020-2026": (2020, 2026)}
CURRENT, EARLIER = "2020-2026", "2017-2019"


def wilson(k: pl.Expr, n: pl.Expr) -> tuple[pl.Expr, pl.Expr]:
    p = k / n
    centre = (p + Z * Z / (2 * n)) / (1 + Z * Z / n)
    half = Z * (p * (1 - p) / n + Z * Z / (4 * n * n)).sqrt() / (1 + Z * Z / n)
    return centre - half, centre + half


def counts(frame: pl.DataFrame, source: str, periods: dict | None = None) -> pl.DataFrame:
    lo, hi = wilson(pl.col("ft").cast(pl.Float64), pl.col("races").cast(pl.Float64))
    by_year = frame.with_columns(scope=pl.col("year").cast(pl.Utf8))
    pooled = frame.with_columns(scope=pl.lit("all"))
    by_period = [frame.filter(pl.col("year").is_between(a, b)).with_columns(scope=pl.lit(k))
                 for k, (a, b) in (periods or {}).items()]
    return (pl.concat([pooled, by_year, *by_period])
            .group_by("scope").agg(
                races=pl.len(),
                ft=(pl.col("finish") == "ft").sum().cast(pl.Int64),
                two=(pl.col("finish") == "two").sum().cast(pl.Int64),
                three=(pl.col("finish") == "three").sum().cast(pl.Int64))
            .with_columns(source=pl.lit(source), races=pl.col("races").cast(pl.Int64))
            .with_columns(ft_share=pl.col("ft") / pl.col("races"), ft_lo=lo, ft_hi=hi)
            .select("source", "scope", "races", "ft", "two", "three", "ft_share", "ft_lo", "ft_hi"))


def rule_difference(summary: pl.DataFrame, later: str = CURRENT,
                    earlier: str = EARLIER) -> pl.DataFrame:
    """Free-throw share of the later period minus the earlier one, with the
    Newcombe hybrid score interval from the two Wilson intervals."""
    tbt = summary.filter(pl.col("source") == "tbt")
    a = tbt.filter(pl.col("scope") == later).row(0, named=True)
    b = tbt.filter(pl.col("scope") == earlier).row(0, named=True)
    d = a["ft_share"] - b["ft_share"]
    lo = d - ((a["ft_share"] - a["ft_lo"]) ** 2 + (b["ft_hi"] - b["ft_share"]) ** 2) ** 0.5
    hi = d + ((a["ft_hi"] - a["ft_share"]) ** 2 + (b["ft_share"] - b["ft_lo"]) ** 2) ** 0.5
    return pl.DataFrame([{"later": later, "earlier": earlier,
                          "later_ft": a["ft"], "later_races": a["races"],
                          "earlier_ft": b["ft"], "earlier_races": b["races"],
                          "diff": d, "diff_lo": lo, "diff_hi": hi}])


def build(cat: pl.DataFrame, games: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    ok = games.filter(pl.col("status") == "ok")
    pbp = ok.select(pl.col("cat_row").alias("row"), pl.col("finish").alias("pbp_finish"))
    merged = (cat.join(pbp, on="row", how="left", validate="1:1")
              .with_columns(finish=pl.coalesce("pbp_finish", "finish"),
                            catalogue_finish=pl.col("finish")))
    differ = merged.filter(pl.col("pbp_finish").is_not_null() &
                           (pl.col("pbp_finish") != pl.col("catalogue_finish")))
    summary = pl.concat([counts(merged, "tbt", PERIODS), counts(ok, "tbt_pbp")]).sort("source", "scope")
    need = (ok.group_by("need", "finish").agg(races=pl.len().cast(pl.Int64))
            .sort("need", "finish"))
    return summary, need, differ


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    cat = pl.read_csv(CATALOGUE)
    games = pl.read_csv(GAMES, schema_overrides={"need": pl.Utf8, "game_id": pl.Utf8})
    summary, need, differ = build(cat, games)
    with pl.Config(tbl_rows=30, tbl_width_chars=160):
        print(summary)
    diff = rule_difference(summary)
    print(diff)
    print(f"play-by-play finishes that differ from the catalogue: {differ.height}")
    for r in differ.iter_rows(named=True):
        print(f"  row {r['row']} {r['date']}: catalogue {r['catalogue_finish']} "
              f"({r['shot_raw']}), play-by-play {r['pbp_finish']}")
    outs = [(OUT_SUMMARY, summary, None), (OUT_DIFF, diff, None),
            (OUT_NEED, need, {"need": pl.Utf8})]
    if args.check:
        probs = [why for path, fresh, so in outs if (why := checks.matches(path, fresh, so))]
        print("16_tbt_final_point check:", "FAILED" if probs else "PASSED",
              f"({len(probs)} problems)")
        for p in probs:
            print("  -", p)
        return 1 if probs else 0
    for path, fresh, _ in outs:
        fresh.write_csv(path)
    print("wrote", ", ".join(p.name for p, _, _ in outs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
