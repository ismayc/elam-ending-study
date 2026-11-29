"""Intervals for every headline number (outside review, November 28, 2026).

Games are the resampling unit: each game contributes one trigger state, one
ending, and (for calibration) two races in the same game, so the bootstrap
draws whole games. Rates of games use a 95% Wilson interval (exact, so R
matches it to 1e-9). Everything else uses a percentile bootstrap over games
with B = 4,000 draws: the leader-rate difference (model minus clock, with
the model probabilities held fixed), the free-throw shares, the median real
minutes, and the calibration gap. Seasons are pooled within a league and a
season type, as on the page.

Random draws cannot match across languages, so R/11_intervals.R reconciles
point estimates exactly and bootstrap endpoints within 10% of the interval's
width (python/03_reconcile.py).

Reads output/replay_games.csv, race_games.csv, race_calibration.csv,
race_calibration_games.csv, endgame_games.csv, and games.csv. Writes
output/intervals.csv: metric, league, season_type, estimate, lo, hi, n,
method. --check rebuilds and compares (the seed is fixed).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checks  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "output"
OUT = OUT_DIR / "intervals.csv"
B = 4000
SEED = 20261128
Z = 1.96
BIG_LEAD = 9  # margins of 9 or more at the trigger: the bins 9-10, 11-15, and 16+


def wilson(k: int, n: int, z: float = Z) -> tuple[float, float]:
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


def boot(rng: np.random.Generator, n: int, stat) -> tuple[float, float]:
    """Percentile 95% interval of stat(idx) over B resamples of n games."""
    vals = np.array([stat(rng.integers(0, n, n)) for _ in range(B)])
    return float(np.quantile(vals, 0.025)), float(np.quantile(vals, 0.975))


def row(metric, league, stype, est, lo, hi, n, method) -> dict:
    return {"metric": metric, "league": league, "season_type": stype, "estimate": float(est),
            "lo": None if lo is None else float(lo), "hi": None if hi is None else float(hi),
            "n": int(n), "method": method}


def build() -> pl.DataFrame:
    rng = np.random.default_rng(SEED)
    rep = pl.read_csv(OUT_DIR / "replay_games.csv", schema_overrides={"gameId": pl.Utf8})
    race = pl.read_csv(OUT_DIR / "race_games.csv", schema_overrides={"gameId": pl.Utf8})
    end = pl.read_csv(OUT_DIR / "endgame_games.csv", schema_overrides={"gameId": pl.Utf8})
    cal = pl.read_csv(OUT_DIR / "race_calibration.csv").filter(pl.col("version") == "league")
    cg = pl.read_csv(OUT_DIR / "race_calibration_games.csv", schema_overrides={"gameId": pl.Utf8})
    rows = []
    for league in ["nba", "wnba"]:
        for stype in ["regular", "playoffs"]:
            sel = (pl.col("league") == league) & (pl.col("season_type") == stype)
            # Tier 1: rates of games (Wilson).
            r = rep.filter(sel)
            n = r.height
            unres = int((r["elam_winner"] == "unresolved").sum())
            flips = int(r["flipped"].sum())
            rows.append(row("flip_rate", league, stype, flips / n, *wilson(flips, n), n, "wilson"))
            rows.append(row("flip_rate_decided", league, stype, flips / (n - unres),
                            *wilson(flips, n - unres), n - unres, "wilson"))
            rows.append(row("unresolved_rate", league, stype, unres / n, *wilson(unres, n), n,
                            "wilson"))
            # Tier 2: the leader's real rate (Wilson), the model's rate and
            # the difference (bootstrap over games, model probabilities fixed),
            # and the independence reference for flips.
            g = race.filter(sel & (pl.col("trigger_leader") != "tied")).sort("gameId")
            won = (g["trigger_leader"] == g["actual_winner"]).to_numpy().astype(float)
            pm = g["p_leader_league"].to_numpy()
            k = int(won.sum())
            rows.append(row("leader_clock", league, stype, won.mean(), *wilson(k, len(won)),
                            len(won), "wilson"))
            rows.append(row("leader_elam_model", league, stype, pm.mean(),
                            *boot(rng, len(pm), lambda i: pm[i].mean()), len(pm), "bootstrap"))
            d = pm - won
            rows.append(row("leader_elam_minus_clock", league, stype, d.mean(),
                            *boot(rng, len(d), lambda i: d[i].mean()), len(d), "bootstrap"))
            a = race.filter(sel).sort("gameId")
            ef = (1 - a["p_actual_league"]).to_numpy()
            rows.append(row("expected_flip_rate", league, stype, ef.mean(),
                            *boot(rng, len(ef), lambda i: ef[i].mean()), len(ef), "bootstrap"))
            # Tier 3.
            e = end.filter(sel).sort("gameId")
            n = e.height
            ot = int(e["overtime"].sum())
            rows.append(row("overtime_rate", league, stype, ot / n, *wilson(ot, n), n, "wilson"))
            tk = int((e["take_fouls_trailing_last2"] > 0).sum())
            rows.append(row("trailing_take_rate", league, stype, tk / n, *wilson(tk, n), n,
                            "wilson"))
            cols = {c: e[c].to_numpy().astype(float) for c in
                    ["endgame_ft_pts", "endgame_pts", "q1_q3_ft_pts", "q1_q3_pts",
                     "q1_q3_last4_ft_pts", "q1_q3_last4_pts"]}

            def share(num: str, den: str):
                return lambda i: cols[num][i].sum() / cols[den][i].sum()
            for metric, num, den in [("endgame_ft_share", "endgame_ft_pts", "endgame_pts"),
                                     ("q1_q3_ft_share", "q1_q3_ft_pts", "q1_q3_pts"),
                                     ("q1_q3_last4_ft_share", "q1_q3_last4_ft_pts",
                                      "q1_q3_last4_pts")]:
                f = share(num, den)
                rows.append(row(metric, league, stype, f(np.arange(n)),
                                *boot(rng, n, f), n, "bootstrap"))
            gap = lambda i: share("endgame_ft_pts", "endgame_pts")(i) - share(  # noqa: E731
                "q1_q3_last4_ft_pts", "q1_q3_last4_pts")(i)
            rows.append(row("endgame_minus_last4_ft_share", league, stype, gap(np.arange(n)),
                            *boot(rng, n, gap), n, "bootstrap"))
            secs = e["real_secs_q4_last2"].to_numpy().astype(float)
            m2 = e["margin_at_2min"].to_numpy().astype(float)
            for metric, mask in [("median_min_close", m2 <= 5), ("median_min_not_close", m2 > 5)]:
                v = secs[mask & ~np.isnan(secs)] / 60
                rows.append(row(metric, league, stype, np.median(v),
                                *boot(rng, len(v), lambda i: np.median(v[i])), len(v),
                                "bootstrap"))
        # Big leads (margin 9 or more), regular season and playoffs pooled as
        # in race_by_margin.csv. Chosen after the 11-15 bin was seen, so it is
        # a summary of the big-lead bins, not a pre-specified test.
        g = race.filter((pl.col("league") == league) & (pl.col("trigger_leader") != "tied")
                        & (pl.col("trigger_margin") >= BIG_LEAD)).sort("gameId")
        d = g["p_leader_league"].to_numpy() - (g["trigger_leader"] == g["actual_winner"]).to_numpy()
        rows.append(row("big_lead_elam_minus_clock", league, "all", d.mean(),
                        *boot(rng, len(d), lambda i: d[i].mean()), len(d), "bootstrap"))

    # Calibration (league version, both leagues, regular season): the gap
    # between the predicted and observed favorite rates, resampling games
    # (each game has up to two races), and how many bins sit on one side.
    c = cg.sort("gameId", "race_period")
    p = c["p_home_league"].to_numpy()
    fav = np.where(p >= 0.5, p, 1 - p)
    first = np.where(p >= 0.5, c["home_first"].to_numpy(), 1 - c["home_first"].to_numpy())
    gid, inv = np.unique(c["gameId"].to_numpy(), return_inverse=True)
    by_game = [np.flatnonzero(inv == j) for j in range(len(gid))]

    def cal_gap(i):
        idx = np.concatenate([by_game[j] for j in i])
        return fav[idx].mean() - first[idx].mean()
    rows.append(row("calibration_gap", "all", "regular", fav.mean() - first.mean(),
                    *boot(rng, len(gid), cal_gap), len(gid), "bootstrap"))
    bins = cal.filter(~pl.col("bin").is_in(["all", "brier"]))
    over = int((bins["mean_predicted"] > bins["observed"]).sum())
    rows.append(row("calibration_bins_over", "all", "regular", over, None, None, bins.height,
                    "count"))
    # Two-sided sign test of that count against even odds.
    from math import comb
    m = bins.height
    tail = sum(comb(m, j) for j in range(max(over, m - over), m + 1)) / 2 ** m
    rows.append(row("calibration_sign_test_p", "all", "regular", min(1.0, 2 * tail), None, None,
                    m, "exact"))
    return pl.DataFrame(rows, schema={"metric": pl.Utf8, "league": pl.Utf8,
                                      "season_type": pl.Utf8, "estimate": pl.Float64,
                                      "lo": pl.Float64, "hi": pl.Float64, "n": pl.Int64,
                                      "method": pl.Utf8})


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    out = build()
    with pl.Config(tbl_rows=80, tbl_width_chars=160):
        print(out)
    if args.check:
        why = checks.matches(OUT, out)
        print("11_intervals check:", "FAILED: " + why if why else "PASSED",
              f"({out.height} intervals)")
        return 1 if why else 0
    out.write_csv(OUT)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
