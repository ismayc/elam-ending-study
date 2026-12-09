"""Read TBT's 2024 to 2026 play-by-play: target, Elam start, and the final point.

Raw pages come from 12_fetch_tbt.py (data/raw/tbt/pbp/<year>/<id>.html,
gitignored). Each page holds one table per period; a play row has four cells:
clock, the visitor's play, the running score "visitor - home", and the home
team's play.

Where the Elam period is (found December 9, 2026):
- a period table after the 4th quarter, captioned "OT" (2024) or naming the
  Elam Ending (later years): the Elam period is that table, and its start
  score is the running score on the last row before it;
- no such table: the Elam period is logged inside the 4th quarter, with the
  clock stopped at 4:00 (20240719_9rk1) or still running (20240719_ccv7).
  Its start is TBT's trigger, the first dead-ball row with 4:00 or less on
  the clock (DEAD_BALL: a foul, timeout, dead-ball rebound, turnover,
  substitution, jump ball, or violation), and the start score is that row's.
The target is the page header's "Target Score: N" when it has one (TBT's own
number; the start leader + 8 is compared with it and any difference is
listed). Without one (2024), the target is the start leader's score + 8 and
must pass three checks: the winner's final reaches it and the loser's does
not, the winner scores nothing after reaching it, and the winner passes it
by at most 2. A game that fails gets status "target_unclear": it is listed,
keeps the catalogue's finish, and gets no play-by-play need or finish.
Example: 20240720_mv5k's clock column stays at 03:46 for many rows, so the
first dead ball under 4:00 lands at 51-70 (target 78), while the home team
played on to 86, which the catalogue confirms as the final (86-71).
Loser rows after the crossing row are logging order, not play: the feed
logs some Elam-period rows late (mv5k's last two visitor baskets).

The final point, written for this feed (docs/design.md, December 9, 2026):
- crossing row: the first row in page order where the winner's running score
  reaches the target;
- finish: "ft" when the crossing row is a made free throw, else the made
  shot's value: "three" for "3-pt.", otherwise "two";
- need: the target minus the winner's score before its final trip, where the
  trip walks back from the crossing row over the winner's made free throws
  and at most one made field goal just before them (an and-one), across
  rows that score nothing; a miss, a turnover, or any other score ends it.
  A free-throw pair is one trip, as in 14_final_point.py.

Join to TBT's catalogue (output/tbt_catalogue.csv): on the date and the two
final scores, which needs no team-name matching (the two sources spell
names differently). Each game gets the catalogue's row, scorer, and finish,
and `agree` says whether the two finishes match; a game matching more than
one catalogue row stops the import.

Writes output/tbt_games.csv. --check rebuilds in memory and compares.
"""
from __future__ import annotations

import argparse
import html as htmllib
import re
import sys
from datetime import datetime
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checks  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "tbt" / "pbp"
OUT = ROOT / "output" / "tbt_games.csv"
CATALOGUE = ROOT / "output" / "tbt_catalogue.csv"
ELAM_MARGIN = 8

DEAD_BALL = re.compile(r"foul by|timeout|deadball rebound|turnover|enters the game|"
                       r"goes to the bench|jump ball|violation", re.I)
CAPTION = re.compile(r"<caption[^>]*>(.*?)</caption>(.*?)</table>", re.S)
ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
CELL = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.S)
HEAD = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S)
# "A at B" for a home game, "A vs. B" at a neutral site; the first team is
# the visitor column either way.
TITLE = re.compile(r"^(.*?) (?:at|vs\.) (.*) ((?:January|February|March|April|May|June|July|"
                   r"August|September|October|November|December) \d{1,2}, \d{4})$")
TARGET = re.compile(r"Target Score:\s*(\d+)")
SCORE = re.compile(r"^(\d+)\s*-\s*(\d+)$")


def text(fragment: str) -> str:
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def parse_page(page: str) -> dict:
    title = next((text(h) for h in HEAD.findall(page) if TITLE.match(text(h))), None)
    if title is None:
        raise ValueError("no 'team at/vs. team date' heading")
    visitor, home, when = TITLE.match(title).groups()
    periods = []
    for cap, body in CAPTION.findall(page):
        label = text(cap)
        rows = []
        for r in ROW.findall(body):
            cells = [text(c) for c in CELL.findall(r)]
            if len(cells) != 4 or not SCORE.match(cells[2]):
                continue
            v, h = map(int, SCORE.match(cells[2]).groups())
            side = "visitor" if cells[1] else ("home" if cells[3] else "")
            rows.append({"clock": cells[0], "side": side,
                         "play": cells[1] or cells[3], "v": v, "h": h})
        if rows:
            periods.append((label, rows))
    hdr = TARGET.search(text(page))
    return {"visitor": visitor, "home": home,
            "date": datetime.strptime(when, "%B %d, %Y").date().isoformat(),
            "periods": periods, "header_target": int(hdr[1]) if hdr else None}


def dead_ball(rows: list, i: int) -> bool:
    """A dead-ball row; a turnover followed by a steal is a live ball
    (20260722_hv76: "Turnover by MAYO" then "Steal by STOKES" at 3:49)."""
    if not DEAD_BALL.search(rows[i]["play"]):
        return False
    if "turnover" in rows[i]["play"].lower() and i + 1 < len(rows):
        return not rows[i + 1]["play"].lower().startswith("steal")
    return True


def elam_segment(periods: list) -> tuple[str, list, list]:
    """(layout, rows before the Elam period, Elam rows)."""
    labels = [p[0] for p in periods]
    flat = [r for _, rows in periods for r in rows]
    if "4th Quarter" not in labels:
        raise ValueError(f"no 4th quarter table: {labels}")
    q4 = labels.index("4th Quarter")
    if len(periods) > q4 + 1:
        before = [r for _, rows in periods[: q4 + 1] for r in rows]
        elam = [r for _, rows in periods[q4 + 1:] for r in rows]
        return "period_table", before, elam
    q4_rows = periods[q4][1]
    layout = "in_q4"
    k = next((i for i, r in enumerate(q4_rows)
              if secs(r["clock"]) <= 240 and dead_ball(q4_rows, i)), None)
    if k is None:
        # The clock never logs under 4:00 (20240724_f7xt stops at 04:01):
        # fall back to the first dead ball on the final, frozen clock. The
        # target checks in game_row decide whether that start holds up.
        last = q4_rows[-1]["clock"]
        k = next((i for i, r in enumerate(q4_rows)
                  if r["clock"] == last and dead_ball(q4_rows, i)), None)
        layout = "in_q4_frozen"
    if k is None:
        raise ValueError("no dead ball at or under 4:00 of the 4th quarter")
    before = [r for _, rows in periods[:q4] for r in rows] + q4_rows[: k + 1]
    return layout, before, q4_rows[k + 1:]


def secs(clock: str) -> int:
    m, s = clock.split(":")
    return int(m) * 60 + int(float(s))


def made(play: str) -> bool:
    return " made " in f" {play.lower()} "


def final_point(rows: list, target: int, winner: str) -> dict:
    w = "v" if winner == "visitor" else "h"
    cross = next(i for i, r in enumerate(rows) if r[w] >= target)
    play = rows[cross]["play"].lower()
    if rows[cross]["side"] != winner or not made(play):
        raise ValueError(f"crossing row is not the winner's made shot: {rows[cross]}")
    finish = "ft" if "free throw" in play else ("three" if "3-pt" in play else "two")
    # Walk back over the winner's trip: made free throws, then at most one
    # made field goal just before them, across rows that score nothing.
    start, fg_seen = cross, finish != "ft"
    i = cross - 1
    while i >= 0:
        r = rows[i]
        scored = (r["v"], r["h"]) != ((rows[i - 1]["v"], rows[i - 1]["h"]) if i > 0 else (None, None))
        p = r["play"].lower()
        if r["side"] == winner and made(p) and "free throw" in p and not fg_seen:
            start = i
        elif r["side"] == winner and made(p) and "free throw" not in p and not fg_seen:
            start, fg_seen = i, True
        elif scored or "missed" in p or "turnover" in p or "rebound" in p:
            break
        i -= 1
    before = rows[start - 1][w] if start > 0 else None
    after = {r[w] for r in rows[cross:]}
    return {"cross_play": rows[cross]["play"], "finish": finish,
            "winner_before_trip": before, "scored_after": len(after) > 1}


def game_row(year: int, gid: str, page: str) -> dict:
    g = parse_page(page)
    layout, before, elam = elam_segment(g["periods"])
    if not before or not elam:
        raise ValueError("empty segment")
    sv, sh = before[-1]["v"], before[-1]["h"]
    start_target = max(sv, sh) + ELAM_MARGIN
    target = g["header_target"] if g["header_target"] is not None else start_target
    fv, fh = elam[-1]["v"], elam[-1]["h"]
    winner = "visitor" if fv > fh else "home"
    wf, lf = max(fv, fh), min(fv, fh)
    row = {
        "year": year, "game_id": gid, "date": g["date"],
        "visitor": g["visitor"], "home": g["home"], "layout": layout,
        "start_visitor": sv, "start_home": sh, "start_target": start_target,
        "header_target": g["header_target"], "target": target,
        "final_visitor": fv, "final_home": fh, "winner": winner,
        "winner_final": wf, "loser_final": lf,
        "status": "ok", "need": None, "finish": None, "overshoot": wf - target,
        "final_play": None,
    }
    reasons = []
    if not (wf >= target > lf):
        reasons.append("target not between the finals")
    elif not 0 <= wf - target <= 2:
        reasons.append("winner past the target by more than 2")
    else:
        fp = final_point(before + elam, target, winner)
        if fp["scored_after"]:
            reasons.append("winner scored after reaching the target")
        else:
            need = target - fp["winner_before_trip"]
            row.update(need="3+" if need >= 3 else str(need), finish=fp["finish"],
                       final_play=fp["cross_play"])
    if reasons:
        row["status"] = "target_unclear: " + "; ".join(reasons)
    return row


def build() -> pl.DataFrame:
    rows = []
    for f in sorted(RAW.glob("*/*.html")):
        try:
            rows.append(game_row(int(f.parent.name), f.stem, f.read_text(encoding="utf-8")))
        except (ValueError, StopIteration) as e:
            raise ValueError(f"{f.name}: {e}") from e
    games = pl.DataFrame(rows, schema_overrides={"header_target": pl.Int64, "need": pl.Utf8,
                                                 "finish": pl.Utf8, "final_play": pl.Utf8})
    return join_catalogue(games, pl.read_csv(CATALOGUE))


def words(*names: str) -> set[str]:
    return {w for n in names for w in re.findall(r"[a-z0-9]+", n.lower()) if len(w) >= 3}


def join_catalogue(games: pl.DataFrame, cat: pl.DataFrame) -> pl.DataFrame:
    """Match on date and the two finals; when two catalogue games on one day
    share a score (2025-07-22, 68-62), keep the one whose team names share
    the most words with the page's, and stop if that is still a tie."""
    keys = ["date", "winner_final", "loser_final"]
    c = cat.select(pl.col("date"), pl.col("winner_score").alias("winner_final"),
                   pl.col("loser_score").alias("loser_final"),
                   pl.col("row").alias("cat_row"), pl.col("team_a").alias("cat_a"),
                   pl.col("team_b").alias("cat_b"), pl.col("scorer").alias("cat_scorer"),
                   pl.col("finish").alias("cat_finish"))
    cand = games.select("game_id", "visitor", "home", *keys).join(c, on=keys, how="inner")
    picks = []
    for gid, grp in cand.group_by("game_id"):
        rows = grp.to_dicts()
        if len(rows) > 1:
            score = [len(words(r["visitor"], r["home"]) & words(r["cat_a"], r["cat_b"])) for r in rows]
            best = max(score)
            if best == 0 or score.count(best) > 1:
                raise ValueError(f"{gid[0]}: cannot choose among catalogue rows "
                                 f"{[r['cat_row'] for r in rows]}")
            rows = [rows[score.index(best)]]
        picks.append(rows[0])
    p = (pl.DataFrame(picks).select("game_id", "cat_row", "cat_scorer", "cat_finish")
         if picks else pl.DataFrame(schema={"game_id": pl.Utf8, "cat_row": pl.Int64,
                                            "cat_scorer": pl.Utf8, "cat_finish": pl.Utf8}))
    if p["cat_row"].is_duplicated().any():
        raise ValueError("one catalogue row matched two games")
    out = games.join(p, on="game_id", how="left", validate="1:1").sort("game_id")
    return out.with_columns(agree=pl.when(pl.col("cat_finish").is_null()).then(None)
                            .otherwise(pl.col("cat_finish") == pl.col("finish")))


def problems_in(g: pl.DataFrame) -> list[str]:
    """Structural failures stop the build; target_unclear games are listed by
    main() and kept out of the play-by-play tables."""
    out = []
    ok = g.filter(pl.col("status") == "ok")
    if ok.filter(pl.col("finish").is_null()).height:
        out.append("ok games with no finish")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    g = build()
    probs = problems_in(g)
    m = g.filter(pl.col("cat_row").is_not_null())
    print(f"catalogue join: {m.height} of {g.height} games matched; finishes agree in "
          f"{int(m['agree'].sum())} of {m.filter(pl.col('agree').is_not_null()).height} with a play-by-play finish")
    for r in g.filter(pl.col("cat_row").is_null()).iter_rows(named=True):
        print(f"  unmatched game: {r['game_id']} {r['date']} {r['visitor']} vs {r['home']} "
              f"{r['final_visitor']}-{r['final_home']}")
    for r in g.filter(pl.col("header_target").is_not_null() &
                      (pl.col("header_target") != pl.col("start_target"))).iter_rows(named=True):
        print(f"  header target differs from start + 8 (header used): {r['game_id']} "
              f"header {r['header_target']}, start {r['start_visitor']}-{r['start_home']} + 8 = "
              f"{r['start_target']}")
    for r in g.filter(pl.col("status") != "ok").iter_rows(named=True):
        print(f"  listed, not used: {r['game_id']} {r['status']} (start target {r['start_target']}, "
              f"final {r['final_visitor']}-{r['final_home']}, catalogue finish {r['cat_finish']})")
    for r in m.filter(pl.col("agree").not_()).iter_rows(named=True):
        print(f"  finish differs: {r['game_id']} play-by-play {r['finish']} ({r['final_play']}), "
              f"catalogue {r['cat_finish']} (row {r['cat_row']}, {r['cat_scorer']})")
    print(f"{g.height} games; by year {dict(g.group_by('year').len().sort('year').iter_rows())}; "
          f"layouts {dict(g.group_by('layout').len().iter_rows())}; "
          f"finishes {dict(g.group_by('finish').len().iter_rows())}")
    if args.check and (why := checks.matches(OUT, g)):
        probs.append(why)
    for p in probs:
        print("  -", p)
    if args.check:
        print(f"13_tbt_import check: {'PASSED' if not probs else 'FAILED'} "
              f"({g.height} games, {len(probs)} problems)")
    if probs:
        return 1
    if not args.check:
        g.write_csv(OUT)
        print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
