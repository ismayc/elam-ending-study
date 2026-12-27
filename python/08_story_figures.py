"""Build the interactive figures for the family page (docs/story.md).

Every value comes from committed, R-reconciled outputs (replay_by_margin.csv,
race_by_margin.csv, race_calibration.csv, endgame_by_margin.csv,
endgame_summary.csv). Figures are plotly originals written to figures/;
report_builder.py swaps in the family's famplot engine at publish time, so
only traces famplot draws are used (scatter lines and markers, error bars,
horizontal reference lines).

Figures:
  fig1_replay_margin_py   tier 1: share of games whose winner changes, by trigger margin
  fig2_leader_margin_py   tier 2: leader's win rate, clock (real) against Elam (model)
  fig3_calibration_py     tier 2: predicted against observed on mid-game races
  fig4_minutes_margin_py  tier 3: real minutes for the last 2:00, by margin at 2:00
  fig5_prior_check_py     final point: free-throw share by source and league,
                          against Chester's 25% guess (final_point_summary.csv)
  fig6_ft_by_clock_py     final point: replay free-throw share by time left when
                          the target is reached (final_point_by_clock.csv)
  fig7_tbt_by_year_py     final point: TBT's real Elam endings, free-throw share
                          by year (tbt_final_point_summary.csv)

Run:  python python/08_story_figures.py
"""
from __future__ import annotations

from pathlib import Path

import plotly.graph_objects as go
import polars as pl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
FIG = ROOT / "figures"
LEAGUES = {"nba": "NBA", "wnba": "WNBA"}
# famplot's first two family colors, so each league keeps its color.
COLORS = {"nba": "#2a78d6", "wnba": "#eb6834"}
LIGHT = {"nba": "#8db8ea", "wnba": "#f3a77f"}
GREY = "#898781"
# Interval bands, under half opaque so a band never hides a mark.
BAND = {"nba": "rgba(42,120,214,0.18)", "wnba": "rgba(235,104,52,0.18)"}
TBT_COLOR = "#2f8f5b"  # TBT's real games, apart from both leagues' colors


def base_layout(title: str, xtitle: str, ytitle: str, height: int = 420) -> dict:
    return dict(title=title, xaxis_title=xtitle, yaxis_title=ytitle, template="plotly_white",
                height=height, margin=dict(l=70, r=30, t=60, b=60),
                legend=dict(orientation="h", y=-0.2))


def fig_replay(m: pl.DataFrame) -> go.Figure:
    f = go.Figure()
    for lg, name in LEAGUES.items():
        rows = m.filter(pl.col("league") == lg)
        f.add_trace(go.Scatter(
            x=rows["margin"].to_list(), y=(rows["flip_rate"] * 100).to_list(),
            mode="lines+markers", name=name, line=dict(color=COLORS[lg]),
            marker=dict(size=8, color=COLORS[lg]),
            customdata=list(zip(rows["flipped"].to_list(), rows["games"].to_list())),
            hovertemplate=f"{name}, margin %{{x}}: %{{y:.1f}}% "
                          f"(%{{customdata[0]}} of %{{customdata[1]}} games)<extra></extra>"))
    f.update_layout(**base_layout("Literal replay: games whose winner changes under Elam",
                                  "Margin at the trigger (points; 0 is tied)",
                                  "Share of games (%)"))
    f.update_xaxes(type="category")
    return f


def fig_leader(m: pl.DataFrame) -> go.Figure:
    f = go.Figure()
    for lg, name in LEAGUES.items():
        rows = m.filter(pl.col("league") == lg)
        f.add_trace(go.Scatter(
            x=rows["margin"].to_list(), y=(rows["clock"] * 100).to_list(), mode="markers",
            name=f"{name}, real games (clock)",
            marker=dict(size=9, color=COLORS[lg]),
            error_y=dict(type="data", symmetric=False,
                         array=((rows["clock_hi"] - rows["clock"]) * 100).to_list(),
                         arrayminus=((rows["clock"] - rows["clock_lo"]) * 100).to_list()),
            customdata=[[g] for g in rows["games"].to_list()],
            hovertemplate=f"{name} real, margin %{{x}}: %{{y:.1f}}% "
                          f"(%{{customdata[0]}} games)<extra></extra>"))
        f.add_trace(go.Scatter(
            x=rows["margin"].to_list(), y=(rows["elam_league"] * 100).to_list(), mode="lines",
            name=f"{name}, Elam (model)", line=dict(color=LIGHT[lg], width=2),
            hovertemplate=f"{name} Elam model, margin %{{x}}: %{{y:.1f}}%<extra></extra>"))
    f.update_layout(**base_layout("How often the team ahead at the trigger wins",
                                  "Margin at the trigger (points)",
                                  "Leader wins (%, real games with 95% interval)", height=460))
    f.update_xaxes(type="category")
    return f


def fig_calibration(cal: pl.DataFrame) -> go.Figure:
    rows = cal.filter((pl.col("version") == "league")
                      & ~pl.col("bin").is_in(["all", "brier"])).sort("mean_predicted")
    f = go.Figure()
    f.add_trace(go.Scatter(x=[50, 100], y=[50, 100], mode="lines", name="Perfect calibration",
                           line=dict(color=GREY, dash="dash", width=1), hoverinfo="skip"))
    f.add_trace(go.Scatter(
        x=(rows["mean_predicted"] * 100).to_list(), y=(rows["observed"] * 100).to_list(),
        mode="lines+markers", name="Model, mid-game races", line=dict(color=COLORS["nba"]),
        marker=dict(size=9, color=COLORS["nba"]),
        customdata=[[r] for r in rows["races"].to_list()],
        hovertemplate="Predicted %{x:.1f}%, observed %{y:.1f}% "
                      "(%{customdata[0]} races)<extra></extra>"))
    f.update_layout(**base_layout("The race model on real races inside games",
                                  "Predicted chance the favorite reaches leader + 8 first (%)",
                                  "Observed (%)"))
    return f


def fig_minutes(m: pl.DataFrame, summ: pl.DataFrame) -> go.Figure:
    f = go.Figure()
    for lg, name in LEAGUES.items():
        rows = m.filter(pl.col("league") == lg)
        f.add_trace(go.Scatter(
            x=rows["margin"].to_list(), y=rows["median_real_min"].to_list(),
            mode="lines+markers", name=name, line=dict(color=COLORS[lg]),
            marker=dict(size=9, color=COLORS[lg]),
            customdata=[[g] for g in rows["games"].to_list()],
            hovertemplate=f"{name}, margin %{{x}}: %{{y:.1f}} real minutes "
                          f"(median of %{{customdata[0]}} games)<extra></extra>"))
    # Each league's own neutral two minutes, in its color (until November 28,
    # 2026 the NBA value was drawn under both leagues).
    for lg in LEAGUES:
        q3 = summ.filter((pl.col("league") == lg) & (pl.col("season") == "pooled")
                         & (pl.col("season_type") == "all"))["median_real_min_q3_mid2"].item()
        f.add_hline(y=q3, line_width=1, line_dash="dash", line_color=COLORS[lg])
    f.add_hline(y=2, line_width=1, line_color=GREY)
    f.update_layout(**base_layout("Real minutes for the last two minutes of the fourth quarter",
                                  "Margin with 2:00 left (points)", "Median real minutes"))
    f.update_xaxes(type="category")
    return f


PRIOR = 25.0  # Chester's guess (December 6, 2026): at least 25% end on a free throw
# Short labels (each bin named by its upper edge) so famplot prints all six
# at 390px: "<1:00" is the bin from 1:00 down to 0:30.
CLOCK_LABELS = {"4": "2:00+", "3": "<2:00", "2": "<1:30", "1": "<1:00",
                "0": "<0:30", "ot": "OT"}


def fig_prior(s: pl.DataFrame, tbt: pl.DataFrame) -> go.Figure:
    """Free-throw share of final points, one row per source and league, with
    95% Wilson intervals, against Chester's 25% guess. TBT's real endings
    are the top rows: 2020 to 2026 (the current bonus-foul rule, the main
    TBT figure), 2017 to 2019 (the earlier rule), and the play-by-play years
    alone (December 27, 2026)."""
    # Short row labels so the plot keeps its width at 390px; the caption
    # says early is 1:00 or more left in Q4 and late is the final minute.
    rows = [("mid_game", "all", "mid-game"),
            ("replay", "q4_before_last_minute", "replay, early"),
            ("replay", "q4_last_minute", "replay, late")]
    f = go.Figure()
    tbt_rows = [("tbt", "2020-2026", "TBT, 2020-26"), ("tbt", "2017-2019", "TBT, 2017-19"),
                ("tbt_pbp", "all", "TBT pbp, 2024-26")]
    cats = [label for _, _, label in tbt_rows]
    for src, window, label in rows:
        for lg, name in LEAGUES.items():
            cats.append(f"{name} {label}")
    t = [tbt.filter((pl.col("source") == src) & (pl.col("scope") == scope)).row(0, named=True)
         for src, scope, _ in tbt_rows]
    f.add_trace(go.Scatter(
        x=[r["ft_share"] * 100 for r in t], y=[label for _, _, label in tbt_rows], mode="markers",
        name="TBT, real games", marker=dict(size=11, color=TBT_COLOR, symbol="diamond"),
        error_x=dict(type="data", symmetric=False,
                     array=[(r["ft_hi"] - r["ft_share"]) * 100 for r in t],
                     arrayminus=[(r["ft_share"] - r["ft_lo"]) * 100 for r in t]),
        customdata=[[r["ft"], r["races"], r["ft_lo"] * 100, r["ft_hi"] * 100] for r in t],
        hovertemplate="%{y}: %{x:.1f}% (%{customdata[0]:,} of %{customdata[1]:,}; "
                      "95% interval %{customdata[2]:.1f} to %{customdata[3]:.1f})"
                      "<extra></extra>"))
    for lg, name in LEAGUES.items():
        xs, ys, lo, hi, cd = [], [], [], [], []
        for src, window, label in rows:
            r = s.filter((pl.col("source") == src) & (pl.col("league") == lg)
                         & (pl.col("season_type") == "all")
                         & (pl.col("window") == window)).row(0, named=True)
            xs.append(r["ft_share"] * 100)
            ys.append(f"{name} {label}")
            lo.append((r["ft_share"] - r["ft_lo"]) * 100)
            hi.append((r["ft_hi"] - r["ft_share"]) * 100)
            cd.append([r["ft"], r["races"], r["ft_lo"] * 100, r["ft_hi"] * 100])
        f.add_trace(go.Scatter(
            x=xs, y=ys, mode="markers", name=name, marker=dict(size=10, color=COLORS[lg]),
            error_x=dict(type="data", symmetric=False, array=hi, arrayminus=lo),
            customdata=cd,
            hovertemplate="%{y}: %{x:.1f}% (%{customdata[0]:,} of %{customdata[1]:,}; "
                          "95% interval %{customdata[2]:.1f} to %{customdata[3]:.1f})"
                          "<extra></extra>"))
    f.add_trace(go.Scatter(x=[PRIOR, PRIOR], y=[cats[0], cats[-1]], mode="lines",
                           name="The 25% guess",
                           line=dict(color=GREY, dash="dash", width=1.5), hoverinfo="skip"))
    f.update_layout(**base_layout("How often the winning point is a free throw",
                                  "Final point on a free throw (%, 95% interval)", "",
                                  height=530))
    f.update_layout(margin=dict(l=130, r=30, t=60, b=60))
    f.update_yaxes(type="category", categoryorder="array", categoryarray=cats[::-1])
    f.update_xaxes(range=[0, 65])
    return f


def fig_tbt_year(t: pl.DataFrame) -> go.Figure:
    """TBT's free-throw share of final points by year, 2017 to 2026, with 95%
    Wilson intervals, each rule period's share as a dashed line over its own
    years (2017 to 2019 and 2020 to 2026, December 27, 2026), and the 25%
    guess."""
    tbt = t.filter(pl.col("source") == "tbt")
    rows = tbt.filter(pl.col("scope").str.contains(r"^\d{4}$")).sort("scope")
    # Two-digit years ("'17") so all ten fit at 390px.
    x = [f"'{y[2:]}" for y in rows["scope"].to_list()]
    f = go.Figure()
    f.add_trace(go.Scatter(
        x=x, y=(rows["ft_share"] * 100).to_list(), mode="markers", name="TBT, one year",
        marker=dict(size=10, color=TBT_COLOR),
        error_y=dict(type="data", symmetric=False,
                     array=((rows["ft_hi"] - rows["ft_share"]) * 100).to_list(),
                     arrayminus=((rows["ft_share"] - rows["ft_lo"]) * 100).to_list()),
        customdata=list(zip(rows["scope"].to_list(), rows["ft"].to_list(), rows["races"].to_list())),
        hovertemplate="%{customdata[0]}: %{y:.1f}% (%{customdata[1]} of %{customdata[2]} games)"
                      "<extra></extra>"))
    for scope, dash in (("2017-2019", "dot"), ("2020-2026", "dash")):
        r = tbt.filter(pl.col("scope") == scope).row(0, named=True)
        a, b = scope.split("-")
        p = r["ft_share"] * 100
        f.add_trace(go.Scatter(x=[f"'{a[2:]}", f"'{b[2:]}"], y=[p, p], mode="lines",
                               name=f"{a}-{b[2:]}, {p:.1f}%",
                               line=dict(color=TBT_COLOR, dash=dash, width=1.5),
                               hovertemplate=f"{a} to {b}: {p:.1f}% ({r['ft']} of "
                                             f"{r['races']} games)<extra></extra>"))
    f.add_trace(go.Scatter(x=[x[0], x[-1]], y=[PRIOR, PRIOR], mode="lines",
                           name="The 25% guess",
                           line=dict(color=GREY, dash="dash", width=1.5), hoverinfo="skip"))
    f.update_layout(**base_layout("TBT: how often a free throw wins it, by year",
                                  "Year", "Final point on a free throw (%, 95% interval)"))
    f.update_xaxes(type="category", categoryorder="array", categoryarray=x)
    f.update_yaxes(range=[0, 55])
    return f


def fig_clock(c: pl.DataFrame, s: pl.DataFrame) -> go.Figure:
    """Replay free-throw share by when the target was reached, per league, with
    a 95% Wilson band; each league's mid-game share as a dashed reference."""
    order = ["4", "3", "2", "1", "0", "ot"]
    f = go.Figure()
    xcats = [CLOCK_LABELS[b] for b in order]
    for lg, name in LEAGUES.items():
        rows = c.filter(pl.col("league") == lg)
        by = {r["clock_bin"]: r for r in rows.iter_rows(named=True)}
        # Overtime does not follow the last 30 seconds in time, so it stands
        # apart as one point with its own interval, not joined to the line.
        keep = [b for b in order if b in by and b != "ot"]
        x = [CLOCK_LABELS[b] for b in keep]
        f.add_trace(go.Scatter(x=x, y=[by[b]["ft_lo"] * 100 for b in keep], mode="lines",
                               line=dict(width=0, color=LIGHT[lg]), showlegend=False,
                               hoverinfo="skip"))
        f.add_trace(go.Scatter(x=x, y=[by[b]["ft_hi"] * 100 for b in keep], mode="lines",
                               line=dict(width=0, color=LIGHT[lg]), fill="tonexty",
                               fillcolor=BAND[lg], showlegend=False,
                               hoverinfo="skip"))
        f.add_trace(go.Scatter(
            x=x, y=[by[b]["ft_share"] * 100 for b in keep], mode="lines+markers",
            name=f"{name}, replay", line=dict(color=COLORS[lg]),
            marker=dict(size=8, color=COLORS[lg]),
            customdata=[[by[b]["ft"], by[b]["races"]] for b in keep],
            hovertemplate=f"{name}, %{{x}} left: %{{y:.1f}}% "
                          f"(%{{customdata[0]}} of %{{customdata[1]}} games)<extra></extra>"))
        if "ot" in by:
            ot = by["ot"]
            f.add_trace(go.Scatter(
                x=[CLOCK_LABELS["ot"]], y=[ot["ft_share"] * 100], mode="markers",
                showlegend=False, marker=dict(size=8, color=COLORS[lg]),
                error_y=dict(type="data", symmetric=False,
                             array=[(ot["ft_hi"] - ot["ft_share"]) * 100],
                             arrayminus=[(ot["ft_share"] - ot["ft_lo"]) * 100]),
                customdata=[[ot["ft"], ot["races"]]],
                hovertemplate=f"{name}, overtime: %{{y:.1f}}% "
                              f"(%{{customdata[0]}} of %{{customdata[1]}} games)<extra></extra>"))
    for lg, name in LEAGUES.items():
        mg = s.filter((pl.col("source") == "mid_game") & (pl.col("league") == lg)
                      & (pl.col("season_type") == "all") & (pl.col("window") == "all")
                      )["ft_share"].item() * 100
        f.add_trace(go.Scatter(x=[xcats[0], xcats[-1]], y=[mg, mg], mode="lines",
                               name=f"{name}, mid-game races",
                               line=dict(color=COLORS[lg], dash="dash", width=1),
                               hovertemplate=f"{name} mid-game races: {mg:.1f}%<extra></extra>"))
    f.add_trace(go.Scatter(x=[xcats[0], xcats[-1]], y=[PRIOR, PRIOR], mode="lines",
                           name="The 25% guess",
                           line=dict(color=GREY, dash="dash", width=1.5), hoverinfo="skip"))
    f.update_layout(**base_layout("Free-throw finishes pile up only when the clock matters",
                                  "Time left in Q4 when the target is reached (30-second bins)",
                                  "Final point on a free throw (%)", height=460))
    f.update_xaxes(type="category", categoryorder="array", categoryarray=xcats)
    f.update_yaxes(range=[0, 75])
    return f


def main() -> None:
    FIG.mkdir(exist_ok=True)
    tbt = pl.read_csv(OUT / "tbt_final_point_summary.csv", schema_overrides={"scope": pl.Utf8})
    figs = {
        "fig1_replay_margin_py": fig_replay(pl.read_csv(OUT / "replay_by_margin.csv",
                                                        schema_overrides={"margin": pl.Utf8})),
        "fig2_leader_margin_py": fig_leader(pl.read_csv(OUT / "race_by_margin.csv",
                                                        schema_overrides={"margin": pl.Utf8})),
        "fig3_calibration_py": fig_calibration(pl.read_csv(OUT / "race_calibration.csv")),
        "fig4_minutes_margin_py": fig_minutes(pl.read_csv(OUT / "endgame_by_margin.csv",
                                                          schema_overrides={"margin": pl.Utf8}),
                                              pl.read_csv(OUT / "endgame_summary.csv")),
        "fig5_prior_check_py": fig_prior(pl.read_csv(OUT / "final_point_summary.csv"), tbt),
        "fig7_tbt_by_year_py": fig_tbt_year(tbt),
        "fig6_ft_by_clock_py": fig_clock(
            pl.read_csv(OUT / "final_point_by_clock.csv", schema_overrides={"clock_bin": pl.Utf8}),
            pl.read_csv(OUT / "final_point_summary.csv")),
    }
    for name, fig in figs.items():
        fig.write_html(FIG / f"{name}.html", include_plotlyjs="cdn")
        print("wrote", f"figures/{name}.html")


if __name__ == "__main__":
    main()
