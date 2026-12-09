"""Import TBT's Elam Ending All-Time Catalogue: the shot that ended each game.

TBT consented to this study on December 8, 2026, and Freddy Stanley of TBT
sent the catalogue on December 9 as a PDF export of TBT's Google Sheet
(DATA_SOURCES.md). One row per Elam ending: date, event, matchup, final
score, the player who hit the final shot, and the type of shot.

Rows kept: TBT only (the 2017 Jamboree and TBT 2018 to 2026). The CEBL rows
are held out until TBT or CEBL says they may be used, and NBA All-Star rows
are excluded (Chester, December 8 and 9, 2026). Both are counted and
reported, never silently dropped.

The PDF is read with `pdftotext -layout` (poppler). Quirks found December 9,
2026, each handled and checked below:
- the sheet's own NO. column skips 427 to 473 and repeats 474, so rows are
  counted, not numbered; the gaps are listed in SHEET_NUMBERING;
- the first row of each page starts with a form feed;
- shot types come in many spellings; SHOT_MAP maps each to ft, two, or
  three, and an unknown spelling stops the import;
- in a few rows the scorer and the shot type are separated by one space
  ("Guillaume Payen-Boucard free throw"); the known shot type is split off
  the end;
- the PDF marks the winner in bold, which text extraction loses, so the
  winner's score is the larger score and team order is not used.

On December 9, 2026 Freddy also sent the sheet as CSV and Excel, TBT rows
only. The CSV agreed with this PDF parse on every row and field (number,
date, event, teams, score, scorer, shot type); the only difference is row
two dates the CSV shares with the PDF and DATE_FIXES corrects. The
PDF parse stays the import (R reads the same PDF with pdftools, so the two
implementations stay independent), and the CSV is a gate: any row or field
where it disagrees with the parse is a problem.

Writes output/tbt_catalogue.csv. --check rebuilds in memory and compares.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checks  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "data" / "raw" / "tbt" / "elam_catalogue_2026-12-09.pdf"
SHEET_CSV = ROOT / "data" / "raw" / "tbt" / "elam_catalogue_2026-12-09.csv"
OUT = ROOT / "output" / "tbt_catalogue.csv"

# Expected quirks of the sheet's NO. column (December 9, 2026). A different
# set means the source changed: stop and look.
SHEET_NUMBERING = {"missing": list(range(427, 474)), "repeated": [474]}

# Sheet typos corrected by an explicit, printed table, never silently. Row
# 402 reads 7/23/22 under TBT 2023, between rows dated 7/22/23 and 7/23/23.
# 543 (The Ville vs La Familia, 61-70) reads 7/24/24 between rows dated
# 7/29/24 and 7/30/24; TBT's play-by-play page for the game (20240729_0wlw)
# is dated July 29, 2024 (found December 9, 2026).
DATE_FIXES = {402: "2023-07-23", 543: "2024-07-29"}

EVENT = r"(TBT Jamboree|TBT \d{4}|CEBL \d{4}|NBA All-Star \d+)"
ROW = re.compile(r"^\f?\s*(\d{1,3})\s+(\S+)\s+" + EVENT + r"\s+(.*?)\s*$")
BODY = re.compile(r"^(.*?)\s+(\d+)\s*-\s*(\d+)\s+(.*)$")
# "vs" first: a team can hold " v " ("Boston v Cancer"); a bare " v " is
# the separator only when no "vs" is present ("Brothers Dat Ball v ATL").
VERSUS = re.compile(r"\s+vs\.?\s+|\s+vs\.(?=\S)", re.IGNORECASE)
BARE_V = re.compile(r"\s+v\s+")
SEED = re.compile(r"^\(\d+\)\s*")

# Every spelling seen in the catalogue, lowercased. A made two of any kind is
# "two"; goaltending counts as the made two it awards.
SHOT_MAP = {
    "free throw": "ft",
    "three": "three", "three-pointer": "three", "thee": "three",
    "lay-up": "two", "layup": "two", "two-point layup": "two",
    "two-point jumper": "two", "mid-range": "two", "mid-range jumper": "two",
    "mid-range fade": "two", "dunk": "two", "put-back dunk": "two",
    "follow-up dunk": "two", "floater": "two", "runner": "two",
    "alley-oop": "two", "tip-in": "two", "two-point tip-in": "two",
    "put-back tip": "two", "hook shot": "two", "goaltending": "two",
}


def pdf_lines(pdf: Path) -> list[str]:
    out = subprocess.run(["pdftotext", "-layout", str(pdf), "-"],
                         capture_output=True, text=True, check=True).stdout
    return out.splitlines()


def split_tail(tail: str) -> tuple[str, str]:
    """Scorer and shot type from the text after the score."""
    parts = re.split(r"\s{2,}", tail.strip())
    if len(parts) == 2:
        return parts[0], parts[1]
    # One space between them: split a known shot type off the end.
    low = tail.strip().lower()
    for shot in sorted(SHOT_MAP, key=len, reverse=True):
        if low.endswith(" " + shot):
            cut = len(tail.strip()) - len(shot)
            return tail.strip()[:cut].strip(), tail.strip()[cut:]
    raise ValueError(f"cannot split scorer and shot type: {tail!r}")


def parse_date(text: str, year: int) -> date:
    parts = text.split("/")
    m, d = int(parts[0]), int(parts[1])
    y = year if len(parts) < 3 else int(parts[2])
    return date(y + 2000 if y < 100 else y, m, d)


def event_year(event: str) -> int:
    return 2017 if event == "TBT Jamboree" else int(event.split()[-1][:4])


def parse(lines: list[str]) -> tuple[pl.DataFrame, dict]:
    rows, held, numbers, events = [], {"CEBL": 0, "NBA All-Star": 0}, [], {}
    numbered = [ln for ln in lines if re.match(r"^\f?\s*\d{1,3}\s", ln)]
    for order, ln in enumerate(numbered, start=1):
        m = ROW.match(ln)
        if not m:
            raise ValueError(f"unparsed catalogue row: {ln!r}")
        no, when, event, body = int(m[1]), m[2], m[3], m[4]
        numbers.append(no)
        events[event] = events.get(event, 0) + 1
        if event.startswith("CEBL"):
            held["CEBL"] += 1
            continue
        if event.startswith("NBA"):
            held["NBA All-Star"] += 1
            continue
        b = BODY.match(body)
        if not b:
            raise ValueError(f"no score in row {no}: {ln!r}")
        teams = VERSUS.split(b[1].strip())
        if len(teams) == 1:
            teams = BARE_V.split(b[1].strip())
        if len(teams) != 2:
            raise ValueError(f"matchup is not two teams in row {no}: {b[1]!r}")
        scorer, shot_raw = split_tail(b[4])
        key = shot_raw.strip().lower()
        if key not in SHOT_MAP:
            raise ValueError(f"unknown shot type in row {no}: {shot_raw!r}")
        year = event_year(event)
        sa, sb = int(b[2]), int(b[3])
        rows.append({
            "row": order, "no": no,
            "date": DATE_FIXES.get(no, parse_date(when, year).isoformat()),
            "year": year, "event": event,
            "team_a": SEED.sub("", teams[0].strip()),
            "team_b": SEED.sub("", teams[1].strip()),
            "score_a": sa, "score_b": sb,
            "winner_score": max(sa, sb), "loser_score": min(sa, sb),
            "scorer": scorer, "shot_raw": shot_raw.strip(),
            "finish": SHOT_MAP[key],
        })
    info = {"numbered_rows": len(numbered), "events": events, "held": held,
            "numbers": numbers}
    return pl.DataFrame(rows), info


def sheet_differences(cat: pl.DataFrame, path: Path = SHEET_CSV) -> list[str]:
    """Rows and fields where TBT's CSV export disagrees with the PDF parse,
    after the same date fixes, seed removal, and team split."""
    import csv
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = [r for r in csv.reader(fh)][2:]
    if len(rows) != cat.height:
        return [f"sheet CSV has {len(rows)} rows, the PDF parse {cat.height}"]
    out = []
    norm = lambda x: re.sub(r"\s+", " ", x).strip()  # noqa: E731
    for r, q in zip(rows, cat.sort("row").iter_rows(named=True)):
        no, when, event, matchup, score, scorer, shot = (norm(x) for x in r[:7])
        teams = VERSUS.split(matchup)
        if len(teams) == 1:
            teams = BARE_V.split(matchup)
        a, b = (int(x) for x in score.split("-"))
        sheet = {"no": int(no),
                 "date": DATE_FIXES.get(int(no), parse_date(when, event_year(event)).isoformat()),
                 "event": event, "team_a": norm(SEED.sub("", teams[0])),
                 "team_b": norm(SEED.sub("", teams[-1])), "score_a": a, "score_b": b,
                 "scorer": scorer, "shot_raw": shot.lower()}
        for k, v in sheet.items():
            mine = q[k].lower() if k == "shot_raw" else q[k]
            if v != mine:
                out.append(f"row {q['row']} {k}: sheet {v!r}, PDF {mine!r}")
    return out


def problems_in(cat: pl.DataFrame, info: dict) -> list[str]:
    out = []
    nums = info["numbers"]
    seen = set(nums)
    missing = [i for i in range(1, max(nums) + 1) if i not in seen]
    repeated = sorted({n for n in nums if nums.count(n) > 1})
    if missing != SHEET_NUMBERING["missing"] or repeated != SHEET_NUMBERING["repeated"]:
        out.append(f"sheet numbering changed: missing {missing[:5]}..., repeated {repeated}")
    kept = cat.height + sum(info["held"].values())
    if kept != info["numbered_rows"]:
        out.append(f"{info['numbered_rows']} rows read but {kept} accounted for")
    ties = cat.filter(pl.col("score_a") == pl.col("score_b")).height
    if ties:
        out.append(f"{ties} rows have a tied final score")
    off_year = cat.filter(pl.col("date").str.slice(0, 4).cast(pl.Int64) != pl.col("year"))
    if off_year.height:
        out.append(f"{off_year.height} rows dated outside their event year: "
                   f"{off_year['no'].to_list()[:10]}")
    if cat.filter(pl.col("finish").is_null()).height:
        out.append("rows with no finish")
    if SHEET_CSV.exists():
        diff = sheet_differences(cat)
        if diff:
            out.append(f"{len(diff)} differences from TBT's CSV export: {diff[:5]}")
    else:
        out.append(f"{SHEET_CSV.relative_to(ROOT)} missing (TBT's CSV export, the cross-check)")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    cat, info = parse(pdf_lines(PDF))
    probs = problems_in(cat, info)
    print(f"rows read {info['numbered_rows']}; TBT kept {cat.height}; "
          f"held out CEBL {info['held']['CEBL']}; "
          f"excluded All-Star {info['held']['NBA All-Star']}")
    print("by event:", ", ".join(f"{k} {v}" for k, v in sorted(info["events"].items())))
    for no, fixed in DATE_FIXES.items():
        print(f"date corrected: row {no} -> {fixed} (sheet typo, see DATE_FIXES)")
    print("finishes:", dict(cat.group_by("finish").len().iter_rows()))
    if args.check:
        why = checks.matches(OUT, cat)
        if why:
            probs.append(why)
        for p in probs:
            print("  -", p)
        status = "PASSED" if not probs else "FAILED"
        print(f"15_tbt_catalogue check: {status} ({cat.height} TBT rows, {len(probs)} problems)")
        return 0 if not probs else 1
    if probs:
        for p in probs:
            print("  -", p)
        return 1
    cat.write_csv(OUT)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
