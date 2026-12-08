"""How often is the winning point of an Elam ending a free throw?

Chester's prior (December 6, 2026): at least 25%. Two NBA and WNBA sources,
each a race to a target score read on real play-by-play:

- replay: the tier 1 literal replay (02_replay.py), every game the replay
  decides. Real teams played these minutes to the clock, so fouling to stop
  it is in the data; the reach-time split shows how much.
- mid_game: the tier 2 calibration races (05_race_model.py): from the first
  dead ball under 6:00 of Q2 and of Q3 in every regular-season game, the
  first team to reach the leading score + 8. Nobody fouls to stop the clock
  there, so these are the cleanest real races the data holds.

Real Elam games (TBT, CEBL) are not in the study: both need the owner's
written consent, requested December 8, 2026 (docs/design.md).

Definitions (docs/design.md, December 8, 2026):
- final instant: the clock instant (period and clock reading) of the first
  event after the race starts that puts a team at or past the target. The
  winner is that team.
- need: the target minus the winner's score at the last event before the
  final instant: "1", "2", or "3+". A trip to the line counts as one step.
- finish: read from the winner's scoring at the final instant, not from one
  row, because the feed can log an and-one's free throw before its basket
  and stamp two free throws on one row. If the winner made a field goal at
  that instant and need minus its value (3 when the description says "3PT",
  else 2) is 0 or less, the basket ended the game: "two" or "three". An
  and-one's free throw is then never taken. Otherwise free throws scored the
  final point: "ft".
- overshoot: points past the target, the basket's value minus need for a
  field-goal finish, 0 for a free throw.
- window (replay): the target reached in Q4 with 1:00 or more left
  ("q4_before_last_minute"), in Q4's last minute ("q4_last_minute"), or in
  overtime ("overtime").

Writes output/final_point_games.csv (one row per race),
output/final_point_summary.csv (free-throw share with a 95% Wilson interval),
output/final_point_need.csv (need by finish), and
output/final_point_by_clock.csv (replay share by 30-second bin of Q4's
last two minutes, one bin for 2:00 to 4:00, and overtime). --check rebuilds in memory and compares.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checks  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EVENTS = ROOT / "data" / "events.parquet"
GAMES = ROOT / "output" / "games.csv"
REPLAY = ROOT / "output" / "replay_games.csv"
CALIB_GAMES = ROOT / "output" / "race_calibration_games.csv"
OUT_GAMES = ROOT / "output" / "final_point_games.csv"
OUT_SUMMARY = ROOT / "output" / "final_point_summary.csv"
OUT_NEED = ROOT / "output" / "final_point_need.csv"
OUT_CLOCK = ROOT / "output" / "final_point_by_clock.csv"

CALIB_SECS = 360.0     # 05_race_model.py: first dead ball under 6:00 of Q2, Q3
TARGET_MARGIN = 8
PRIOR = 0.25           # Chester's prior, for the report only
Z = 1.96
KEYS = ["source", "gameId", "race_period"]
CLOCK_BIN_SECS = 30
CLOCK_BIN_LAST = 4    # bin 4 holds every reach with 2:00 or more left (few)


def replay_races(replay: pl.DataFrame) -> pl.DataFrame:
    """The replay's decided games as races: start at the trigger."""
    return (replay.filter(pl.col("elam_winner") != "unresolved")
            .select("gameId", "league", "season", "season_type",
                    start_seq="trigger_seq", target="target")
            .with_columns(source=pl.lit("replay"), race_period=pl.lit(4, pl.Int32)))


def mid_game_races(events: pl.DataFrame, games: pl.DataFrame,
                   calib: pl.DataFrame) -> pl.DataFrame:
    """The calibration races: the same start rule as 05_race_model.py, kept
    to the races that file scored (calib holds their keys)."""
    reg = games.filter(pl.col("season_type") == "regular").select(
        "gameId", "league", "season", "season_type")
    start = (events.filter(pl.col("gameId").is_in(reg["gameId"].implode())
                           & pl.col("period").is_in([2, 3]) & pl.col("dead_ball")
                           & (pl.col("secs_left") < CALIB_SECS))
             .group_by("gameId", "period").agg(pl.all().sort_by("seq").first())
             .select("gameId", race_period=pl.col("period").cast(pl.Int32),
                     start_seq="seq",
                     target=pl.max_horizontal("score_h", "score_a") + TARGET_MARGIN))
    keep = calib.select("gameId", pl.col("race_period").cast(pl.Int32))
    return (start.join(keep, on=["gameId", "race_period"], how="inner", validate="1:1")
            .join(reg, on="gameId", how="inner", validate="m:1")
            .with_columns(source=pl.lit("mid_game")))


def final_points(events: pl.DataFrame, races: pl.DataFrame) -> pl.DataFrame:
    """One row per race: the final instant, its finish type, need, overshoot."""
    ev = events.select("gameId", "seq", "period", "secs_left", "location", "actionType",
                       "description", "score_h", "score_a")
    window = races.select(*KEYS, "start_seq", "target").join(
        ev, on="gameId", how="inner").filter(pl.col("seq") >= pl.col("start_seq"))
    reach = (window.filter((pl.col("seq") > pl.col("start_seq"))
                           & ((pl.col("score_h") >= pl.col("target"))
                              | (pl.col("score_a") >= pl.col("target"))))
             .group_by(KEYS).agg(pl.all().sort_by("seq").first())
             .select(*KEYS, reach_seq="seq", reach_period="period",
                     reach_secs_left="secs_left", reach_action="actionType",
                     winner=pl.when(pl.col("score_h") >= pl.col("target"))
                              .then(pl.lit("home")).otherwise(pl.lit("away"))))
    joined = window.join(reach, on=KEYS, how="inner")
    same_instant = ((pl.col("period") == pl.col("reach_period"))
                    & (pl.col("secs_left") == pl.col("reach_secs_left")))
    win_score = pl.when(pl.col("winner") == "home").then(pl.col("score_h")) \
                  .otherwise(pl.col("score_a"))
    whistle = (joined.filter((pl.col("seq") < pl.col("reach_seq")) & ~same_instant)
               .group_by(KEYS).agg(win_score.sort_by("seq").last().alias("whistle_score")))
    side = pl.when(pl.col("winner") == "home").then(pl.lit("h")).otherwise(pl.lit("v"))
    # The winner's first made field goal at the final instant, if any.
    shot = (joined.filter(same_instant & (pl.col("location") == side)
                          & (pl.col("actionType") == "Made Shot"))
            .group_by(KEYS).agg(pl.col("description").sort_by("seq").first())
            .select(*KEYS, shot_value=pl.when(pl.col("description").str.contains("3PT"))
                    .then(pl.lit(3, pl.Int64)).otherwise(pl.lit(2, pl.Int64))))
    out = (races.join(reach, on=KEYS, how="left", validate="1:1")
           .join(whistle, on=KEYS, how="left", validate="1:1")
           .join(shot, on=KEYS, how="left", validate="1:1")
           .with_columns(need_raw=pl.col("target") - pl.col("whistle_score"))
           .with_columns(basket=pl.col("shot_value").is_not_null()
                         & (pl.col("shot_value") >= pl.col("need_raw"))))
    finish = (pl.when(pl.col("need_raw").is_null()).then(pl.lit(None, pl.Utf8))
              .when(pl.col("basket") & (pl.col("shot_value") == 3)).then(pl.lit("three"))
              .when(pl.col("basket")).then(pl.lit("two"))
              .otherwise(pl.lit("ft")))
    overshoot = (pl.when(pl.col("basket")).then(pl.col("shot_value") - pl.col("need_raw"))
                 .otherwise(pl.lit(0, pl.Int64)))
    window_expr = (pl.when(pl.col("source") == "mid_game").then(pl.lit("mid_game"))
                   .when(pl.col("reach_period") > 4).then(pl.lit("overtime"))
                   .when(pl.col("reach_secs_left") < 60).then(pl.lit("q4_last_minute"))
                   .otherwise(pl.lit("q4_before_last_minute")))
    clock_bin = (pl.when(pl.col("source") != "replay").then(pl.lit(None, pl.Utf8))
                 .when(pl.col("reach_period") > 4).then(pl.lit("ot"))
                 .otherwise(pl.min_horizontal(pl.col("reach_secs_left") // CLOCK_BIN_SECS,
                                              pl.lit(CLOCK_BIN_LAST))
                            .cast(pl.Int32).cast(pl.Utf8)))
    return (out.with_columns(
                finish=finish, overshoot=overshoot,
                need=pl.when(pl.col("need_raw") >= 3).then(pl.lit("3+"))
                       .otherwise(pl.col("need_raw").cast(pl.Utf8)),
                window=window_expr, clock_bin=clock_bin)
            .select("source", "gameId", "race_period", "league", "season", "season_type",
                    "start_seq", "target", "reach_seq", "reach_period", "reach_secs_left",
                    "winner", "reach_action", "need_raw", "shot_value", "finish", "need",
                    "overshoot", "window", "clock_bin")
            .sort("source", "gameId", "race_period"))


def wilson(k: pl.Expr, n: pl.Expr) -> tuple[pl.Expr, pl.Expr]:
    p = k / n
    centre = (p + Z * Z / (2 * n)) / (1 + Z * Z / n)
    half = Z * (p * (1 - p) / n + Z * Z / (4 * n * n)).sqrt() / (1 + Z * Z / n)
    return centre - half, centre + half


def counts(frame: pl.DataFrame, keys: list[str]) -> pl.DataFrame:
    lo, hi = wilson(pl.col("ft").cast(pl.Float64), pl.col("races").cast(pl.Float64))
    return (frame.group_by(keys).agg(
                races=pl.len(),
                ft=(pl.col("finish") == "ft").sum(),
                two=(pl.col("finish") == "two").sum(),
                three=(pl.col("finish") == "three").sum())
            .with_columns(ft_share=pl.col("ft") / pl.col("races"), ft_lo=lo, ft_hi=hi))


def levels(fp: pl.DataFrame, keys: list[str], fn) -> pl.DataFrame:
    """fn over every combination of league in (each, "both"), season_type in
    (each, "all") and, where present, window in (each, "all")."""
    frames = []
    d = fp
    for lg in (False, True):
        for st in (False, True):
            for wd in ((False, True) if "window" in keys else (False,)):
                x = d
                if lg:
                    x = x.with_columns(league=pl.lit("both"))
                if st:
                    x = x.with_columns(season_type=pl.lit("all"))
                if wd:
                    x = x.with_columns(window=pl.lit("all"))
                frames.append(fn(x, keys))
    out = pl.concat([f.select(frames[0].columns) for f in frames])
    return out.unique(subset=keys, keep="first", maintain_order=True)


def summary(fp: pl.DataFrame) -> pl.DataFrame:
    keys = ["source", "league", "season_type", "window"]
    # Mid-game races have one window; keep only its "all" row.
    return (levels(fp, keys, counts)
            .filter(~((pl.col("source") == "mid_game") & (pl.col("window") == "mid_game")))
            .sort(keys))


def need_table(fp: pl.DataFrame) -> pl.DataFrame:
    def fn(x, keys):
        return x.group_by(keys).agg(races=pl.len())
    keys = ["source", "league", "need", "finish"]
    d = fp.with_columns(season_type=pl.lit("all"))
    frames = [fn(d, keys), fn(d.with_columns(league=pl.lit("both")), keys)]
    return pl.concat(frames).sort(keys)


def clock_table(fp: pl.DataFrame) -> pl.DataFrame:
    d = fp.filter(pl.col("source") == "replay")
    keys = ["league", "clock_bin"]
    t = pl.concat([counts(d, keys),
                   counts(d.with_columns(league=pl.lit("both")), keys)])
    return t.drop("two", "three").sort(keys)


def problems_in(fp: pl.DataFrame, races_in: int, calib: pl.DataFrame) -> list[str]:
    probs = []
    if fp.height != races_in:
        probs.append(f"{fp.height} rows out, {races_in} races in")
    for col in ("reach_seq", "finish", "need"):
        if fp[col].null_count():
            probs.append(f"{fp[col].null_count()} races with no {col}")
    bad = fp.filter(~pl.col("overshoot").is_between(0, 2))
    if bad.height:
        probs.append(f"{bad.height} races overshoot the target by more than 2 or not at all")
    if fp.filter(pl.col("need_raw") < 1).height:
        probs.append("a race whose winner already had the target before the final instant")
    # A made shot on the reaching row must be the finish.
    odd = fp.filter((pl.col("reach_action") == "Made Shot") & (pl.col("finish") == "ft"))
    if odd.height:
        probs.append(f"{odd.height} races reached on a made shot but classed as free throws")
    odd = fp.filter(~pl.col("reach_action").is_in(["Made Shot", "Free Throw"]))
    if odd.height:
        probs.append(f"{odd.height} races reached on a row that is not a score")
    # The mid-game winners must be the ones 05_race_model.py scored.
    mg = fp.filter(pl.col("source") == "mid_game").join(
        calib.with_columns(pl.col("race_period").cast(pl.Int32)),
        on=["gameId", "race_period"], how="inner")
    differ = mg.filter((pl.col("winner") == "home").cast(pl.Int8) != pl.col("home_first"))
    if mg.height != calib.height or differ.height:
        probs.append(f"mid-game races: {mg.height} matched of {calib.height}, "
                     f"{differ.height} winners differ from race_calibration_games.csv")
    return probs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    events = pl.read_parquet(EVENTS)
    games = pl.read_csv(GAMES, schema_overrides={"gameId": pl.Utf8})
    replay = pl.read_csv(REPLAY, schema_overrides={"gameId": pl.Utf8})
    calib = pl.read_csv(CALIB_GAMES, schema_overrides={"gameId": pl.Utf8})

    rr = replay_races(replay)
    mr = mid_game_races(events, games, calib)
    cols = ["source", "gameId", "race_period", "league", "season", "season_type",
            "start_seq", "target"]
    ints = [pl.col("start_seq").cast(pl.Int64), pl.col("target").cast(pl.Int64)]
    races = pl.concat([rr.select(cols).with_columns(ints), mr.select(cols).with_columns(ints)])
    print(f"replay: {replay.height:,} games, {rr.height:,} decided; "
          f"mid-game: {calib.height:,} calibration races, {mr.height:,} rebuilt")
    fp = final_points(events, races)
    summ = summary(fp)
    need = need_table(fp)
    clk = clock_table(fp)
    problems = problems_in(fp, races.height, calib)

    with pl.Config(tbl_rows=60, tbl_cols=20, tbl_width_chars=200):
        print(summ.filter(pl.col("season_type") == "all"))
    for p in problems:
        print("PROBLEM", p)

    outs = [(OUT_GAMES, fp, {"gameId": pl.Utf8, "need": pl.Utf8, "clock_bin": pl.Utf8}),
            (OUT_SUMMARY, summ, None), (OUT_NEED, need, {"need": pl.Utf8}),
            (OUT_CLOCK, clk, {"clock_bin": pl.Utf8})]
    if args.check:
        problems += [why for path, fresh, so in outs
                     if (why := checks.matches(path, fresh, so))]
        print("14_final_point check:", "FAILED" if problems else "PASSED",
              f"({fp.height:,} races, {len(problems)} problems)")
        return 1 if problems else 0
    for path, fresh, _ in outs:
        fresh.write_csv(path)
    print("wrote", ", ".join(p.name for p, _, _ in outs))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
