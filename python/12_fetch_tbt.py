"""Harvest TBT play-by-play pages for 2024 to 2026, under TBT's consent.

TBT's terms forbid automated access without written consent; TBT gave it on
December 8, 2026 (DATA_SOURCES.md). Each page is read once, one page per
PAUSE seconds (20), and stored as downloaded under data/raw/tbt/pbp/<year>/
(gitignored); its sha256 is appended to data/raw_checksums.txt.

A plain HTTP client gets a Cloudflare check, so pages are fetched from
inside a tab of the automation Chrome that is open on
tbt.prestosports.com, through its DevTools port, with Tally's helper
(~/repos/tally/scripts/cdp-eval.mjs). Open that tab first (any page on the
site). A page already on disk is skipped, so a stopped run resumes.

Run from the repo root:  python3 -u python/12_fetch_tbt.py
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "tbt" / "pbp"
CHECKSUMS = ROOT / "data" / "raw_checksums.txt"
CDP = Path.home() / "repos" / "tally" / "scripts" / "cdp-eval.mjs"
SITE = "https://tbt.prestosports.com"
YEARS = [2024, 2025, 2026]
# The site answered HTTP 429 after 11 pages at a 4-second pause (December 9,
# 2026), so pages are 20 seconds apart, and a 429 waits BACKOFF seconds and
# retries, at most RETRIES times, before the run stops.
PAUSE = 20.0
BACKOFF = 300.0
RETRIES = 3


class TooMany(RuntimeError):
    pass


def fetch(path: str) -> str:
    for attempt in range(RETRIES + 1):
        try:
            return fetch_once(path)
        except TooMany:
            if attempt == RETRIES:
                raise
            print(f"  HTTP 429 on {path}; waiting {BACKOFF:.0f} s "
                  f"(retry {attempt + 1} of {RETRIES})", flush=True)
            time.sleep(BACKOFF)
    raise AssertionError("unreachable")


def fetch_once(path: str) -> str:
    expr = f"fetch({json.dumps(path)}).then(r => r.ok ? r.text() : 'HTTP ' + r.status)"
    out = subprocess.run(["node", str(CDP), SITE, expr], capture_output=True,
                         text=True, timeout=120)
    if out.returncode != 0:
        raise RuntimeError(f"cdp-eval exit {out.returncode}: {out.stderr.strip()[:200]}")
    text = json.loads(out.stdout)["value"]
    if text.startswith("HTTP 429"):
        raise TooMany(path)
    if text.startswith("HTTP ") or re.search(r"just a moment", text[:5000], re.I):
        raise RuntimeError(f"{path}: {text[:80]!r}")
    return text


def box_ids(year: int) -> list[str]:
    html = fetch(f"/sports/mbkb/{year}/schedule")
    ids = re.findall(rf"/sports/mbkb/{year}/boxscores/([0-9]{{8}}_[a-z0-9]+)\.xml", html)
    return list(dict.fromkeys(ids))


def main() -> int:
    todo = []
    for year in YEARS:
        ids = box_ids(year)
        print(f"{year}: {len(ids)} box scores on the schedule", flush=True)
        todo += [(year, i) for i in ids]
        time.sleep(PAUSE)
    start = time.time()
    got = 0
    for n, (year, gid) in enumerate(todo, start=1):
        dest = RAW / str(year) / f"{gid}.html"
        if dest.exists():
            print(f"[{n}/{len(todo)}] {year} {gid}: on disk, skipped", flush=True)
            continue
        html = fetch(f"/sports/mbkb/{year}/boxscores/{gid}.xml?view=plays")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(html, encoding="utf-8")
        digest = hashlib.sha256(dest.read_bytes()).hexdigest()
        with CHECKSUMS.open("a") as fh:
            fh.write(f"{digest}  {dest.relative_to(ROOT)}\n")
        got += 1
        mins = (time.time() - start) / 60
        print(f"[{n}/{len(todo)}] {year} {gid}: {len(html):,} bytes, "
              f"elapsed {mins:.1f} min", flush=True)
        time.sleep(PAUSE)
    print(f"done: {got} fetched, {len(todo) - got} already on disk, {len(todo)} listed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
