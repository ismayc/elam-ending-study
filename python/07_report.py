"""Write the README's results section from the output tables, so no number in
it is typed by hand. Replaces the text between <!-- gen:results --> and
<!-- /gen:results -->. --check fails if the README is out of date.

Sentences that state a conclusion (an interval that includes zero, a bin
outside its interval) are chosen from the data, not fixed, so a rerun on
new games cannot leave a claim the numbers no longer support.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
README = ROOT / "README.md"
START, END = "<!-- gen:results -->", "<!-- /gen:results -->"
LEAGUE = {"nba": "NBA", "wnba": "WNBA"}
STYPE = {"regular": "regular season", "playoffs": "playoffs"}


def pct(x: float, digits: int = 1) -> str:
    return f"{100 * x:.{digits}f}%"


def pts(x: float, sign: bool = False) -> str:
    """A difference of shares in percentage points, one decimal."""
    return f"{100 * x:+.1f}" if sign else f"{100 * x:.1f}"


def results() -> str:
    rep = pl.read_csv(OUT / "replay_summary.csv").filter(pl.col("season") == "pooled",
                                                         pl.col("season_type") != "all")
    race = pl.read_csv(OUT / "race_summary.csv").filter(pl.col("season") == "pooled",
                                                        pl.col("season_type") != "all")
    marg = pl.read_csv(OUT / "race_by_margin.csv")
    cal = pl.read_csv(OUT / "race_calibration.csv").filter(pl.col("version") == "league")
    end = pl.read_csv(OUT / "endgame_summary.csv").filter(pl.col("season") == "pooled",
                                                          pl.col("season_type") != "all")
    games = pl.read_csv(OUT / "games.csv", schema_overrides={"gameId": pl.Utf8})
    ci = pl.read_csv(OUT / "intervals.csv")
    sens = pl.read_csv(OUT / "sensitivity.csv")

    def iv(metric: str, league: str, stype: str) -> dict:
        return ci.filter(pl.col("metric") == metric, pl.col("league") == league,
                         pl.col("season_type") == stype).row(0, named=True)

    def span(r: dict, sign: bool = False) -> str:
        return f"{pts(r['lo'], sign)} to {pts(r['hi'], sign)}"

    w26 = games.filter(pl.col("gameId").str.starts_with("10426")).height
    lines = [f"Coverage: {games.height:,} games, every regular-season game of NBA 2023-24 to "
             "2025-26 and WNBA 2024 to 2026 plus every playoff game played "
             f"({games.filter(pl.col('season_type') == 'playoffs').height} games, including "
             f"{w26} from the 2026 WNBA playoffs, complete since the fetch after the Finals). "
             "Each tier is computed in Python and again in R, each starting from the raw "
             "play-by-play, liveData, and game-log files, and the two agree on every cell "
             "(bootstrap interval endpoints, which use random draws, within 10% of the "
             "interval's width). Intervals are 95% and resample whole games: Wilson for "
             "rates of games, a game bootstrap for the rest (`output/intervals.csv`).", ""]

    lines += ["**Tier 1, literal replay.** Each game's real play-by-play, read under the "
              "Elam rule from the trigger on.", "",
              "| League | Games | Winner changes (95% interval) | Neither team reaches the "
              "target | Winner changes among decided games |",
              "|---|---|---|---|---|"]
    for r in rep.sort("league", "season_type", descending=[False, True]).iter_rows(named=True):
        f = iv("flip_rate", r["league"], r["season_type"])
        d = iv("flip_rate_decided", r["league"], r["season_type"])
        lines.append(f"| {LEAGUE[r['league']]} {STYPE[r['season_type']]} | {r['games']:,} | "
                     f"{r['flipped']} ({pct(r['flip_rate'])}; {span(f)}) | "
                     f"{r['unresolved']:,} ({pct(r['unresolved_rate'], 0)}) | "
                     f"{pct(r['flip_rate_decided'])} ({span(d)}) |")
    ef = iv("expected_flip_rate", "nba", "regular")
    s = sens.filter(pl.col("league") == "nba", pl.col("season_type") == "regular")
    s3 = s.filter(pl.col("trigger_secs") == 180, pl.col("margin") == 8).row(0, named=True)
    s5 = s.filter(pl.col("trigger_secs") == 300, pl.col("margin") == 8).row(0, named=True)
    lines += ["", "One reading of the rule, not a forecast and not a bound: the real teams "
              "played to the clock. Unresolved games are ones where the leader added fewer than "
              "8 points before the buzzer. The data identify how often the leader wins under "
              "each rule, not how the two results of one game pair up, so the number of "
              "winners Elam would change is not identified. If the Elam ending were "
              "independent of the real one given the trigger state, the race model's expected "
              f"rate is {pct(ef['estimate'])} of NBA regular-season games ({span(ef)}); if "
              "the Elam result followed the real one whenever it could, it would be near zero. "
              "The replay rate also moves with the rule: with the trigger under 3:00 it is "
              f"{pct(s3['flip_rate'])} of NBA regular-season games and under 5:00 "
              f"{pct(s5['flip_rate'])}, while the undecided share goes from "
              f"{pct(s3['unresolved_rate'], 0)} to {pct(s5['unresolved_rate'], 0)} "
              "(`output/sensitivity.csv`).", ""]

    allbin = cal.filter(pl.col("bin") == "all").row(0, named=True)
    brier = cal.filter(pl.col("bin") == "brier").row(0, named=True)
    worst = (cal.filter(~pl.col("bin").is_in(["all", "brier"]))
             .select((pl.col("mean_predicted") - pl.col("observed")).abs().max()).item())
    over = iv("calibration_bins_over", "all", "regular")
    sign_p = iv("calibration_sign_test_p", "all", "regular")
    gap = iv("calibration_gap", "all", "regular")
    lines += ["**Tier 2, race to the target.** An exact model of the race from each game's "
              "trigger, built from clock-neutral points per possession. On "
              f"{allbin['races']:,} real races to leader + 8 in the second and third quarters "
              f"it predicted {pct(allbin['mean_predicted'])} for the favorite against "
              f"{pct(allbin['observed'])} observed (no bin off by more than "
              f"{100 * worst:.1f} points; Brier {brier['mean_predicted']:.3f} against "
              f"{brier['observed']:.3f} for a constant rate). The prediction is above the "
              f"observed rate in {int(over['estimate'])} of {over['n']} bins (sign test "
              f"p = {sign_p['estimate']:.2f}); the overall gap is {pts(gap['estimate'])} points "
              f"({span(gap, True)}). The check is in-sample: the races come from the games "
              "whose possessions set the scoring rates.", "",
              "| League | Leader at the trigger wins, clock (real) | Leader wins, Elam (model) "
              "| Elam minus clock, points (95% interval) |",
              "|---|---|---|---|"]
    for r in race.sort("league", "season_type", descending=[False, True]).iter_rows(named=True):
        d = iv("leader_elam_minus_clock", r["league"], r["season_type"])
        lines.append(f"| {LEAGUE[r['league']]} {STYPE[r['season_type']]} | "
                     f"{pct(r['leader_win_rate_clock'])} | {pct(r['leader_win_rate_elam_league'])} | "
                     f"{pts(d['estimate'], True)} ({span(d, True)}) |")
    reg = [iv("leader_elam_minus_clock", lg, "regular") for lg in LEAGUE]
    zero_in = all(d["lo"] <= 0 <= d["hi"] for d in reg)
    po = race.filter(pl.col("season_type") == "playoffs")
    lines += ["", ("In the regular season the difference is not distinguishable from zero in "
                   "this data in either league." if zero_in else
                   "In the regular season at least one league's difference excludes zero.")
              + " The intervals hold the model's probabilities fixed. The near tie is specific "
              "to the TBT settings: with the trigger under 3:00 the model gives NBA "
              f"regular-season leaders {pct(s3['leader_win_rate_elam_league'])} against "
              f"{pct(s3['leader_win_rate_clock'])} under the clock, and under 5:00 "
              f"{pct(s5['leader_win_rate_elam_league'])} against "
              f"{pct(s5['leader_win_rate_clock'])}. The playoff rows rest on "
              f"{po['led_games'].sum()} games with a leader at the trigger, too few to read "
              "much into."]
    out = marg.filter((pl.col("elam_league") < pl.col("clock_lo"))
                      | (pl.col("elam_league") > pl.col("clock_hi")))
    out_adj = marg.filter((pl.col("elam_league") < pl.col("clock_lo_adj"))
                          | (pl.col("elam_league") > pl.col("clock_hi_adj")))
    big = iv("big_lead_elam_minus_clock", "nba", "all")
    by_margin = ("By margin (regular season and playoffs together), the model falls outside "
                 f"the real rate's 95% interval in {out.height} of {marg.height} bins and "
                 f"outside the interval adjusted for {marg.height} bins (Bonferroni) in "
                 f"{out_adj.height}.")
    if out.height:
        m = out.sort(pl.col("elam_minus_clock").abs(), descending=True).row(0, named=True)
        by_margin += (f" The widest such gap is {LEAGUE[m['league']]} leads of {m['margin']}: "
                      f"{pct(m['clock'])} under the clock ({pct(m['clock_lo'])} to "
                      f"{pct(m['clock_hi'])}) against {pct(m['elam_league'])} in the model.")
    by_margin += (" Over all NBA leads of 9 or more, a summary chosen after seeing the bins, "
                  f"the model minus the real rate is {pts(big['estimate'], True)} points "
                  f"({span(big, True)}). By margin: `output/race_by_margin.csv`.")
    lines += ["", by_margin, ""]

    lines += ["**Tier 3, the endgame audit.** What the clock does to real endings.", "",
              "| League | Overtime | Free-throw share of points, last 4:00 + OT (last 4:00 of "
              "Q1-Q3; all of Q1-Q3) | Games with a foul logged as a take foul by the trailing "
              "team, last 2:00 | Real minutes for the last 2:00, close games (others) |",
              "|---|---|---|---|---|"]
    for r in end.sort("league", "season_type", descending=[False, True]).iter_rows(named=True):
        lines.append(f"| {LEAGUE[r['league']]} {STYPE[r['season_type']]} | "
                     f"{pct(r['overtime_rate'])} | {pct(r['endgame_ft_share'], 0)} "
                     f"({pct(r['q1_q3_last4_ft_share'], 0)}; {pct(r['q1_q3_ft_share'], 0)}) | "
                     f"{pct(r['games_with_trailing_take'], 0)} | "
                     f"{r['median_real_min_q4_last2_close']:.1f} "
                     f"({r['median_real_min_q4_last2_not_close']:.1f}) |")
    ftg = iv("endgame_minus_last4_ft_share", "nba", "regular")
    mc = iv("median_min_close", "nba", "regular")
    lines += ["", "Close games are within 5 points at 2:00 of Q4; minutes are medians of "
              "liveData wall-clock stamps. The last 4:00 of Q1 to Q3 is the fairer baseline "
              "for free throws, since the team-foul bonus is usually on there too and Elam "
              "keeps it: in the NBA regular season the endgame share is "
              f"{pts(ftg['estimate'])} points above it ({span(ftg)}). The NBA regular-season "
              f"close-game median is {mc['estimate']:.1f} minutes ({mc['lo']:.1f} to "
              f"{mc['hi']:.1f}). \"Take foul\" is the play-by-play's own label, so the count "
              "is likely a floor for clock-stopping fouls. Elam would abolish overtime and the "
              "clock those fouls serve; this study does not estimate how long an Elam ending "
              "would take."]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    text = README.read_text()
    if START not in text or END not in text:
        print("README has no gen:results markers")
        return 1
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    new = f"{head}{START}\n{results()}\n{END}{tail}"
    if args.check:
        ok = new == text and "{" not in results() and "}" not in results()
        print("07_report check:", "PASSED" if ok else "FAILED (README results are stale)")
        return 0 if ok else 1
    # A brace left in the output means an f-string prefix went missing (it
    # happened once: "{pct(m['clock'])}" reached the README).
    if "{" in results() or "}" in results():
        print("generated results contain a raw brace: a missing f-string prefix")
        return 1
    README.write_text(new)
    print("wrote README.md results")
    return 0


if __name__ == "__main__":
    sys.exit(main())
