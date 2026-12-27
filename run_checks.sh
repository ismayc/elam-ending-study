#!/bin/bash
# Every check in this repo: unit tests, then the study's validation gates.
# Non-zero exit on any failure. PY overrides the interpreter (the family
# orchestrator sets it to the shared venv).
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-../.venv/bin/python}

echo "=== unit tests: Python (pytest) ==="
$PY -m pytest tests/python -q

echo
echo "=== unit tests: R (testthat) ==="
Rscript -e 'r <- as.data.frame(testthat::test_dir("tests/R", reporter = "silent", stop_on_failure = TRUE)); cat(sum(r$nb), "R expectations passed\n")'

echo
echo "=== import: finals vs LeagueGameLog, endgame vs liveData ==="
$PY -I python/01_import.py --check | tail -1

echo
echo "=== replay: outputs reproduce ==="
$PY -I python/02_replay.py --check | tail -1


echo
echo "=== possessions: points coverage and distributions reproduce ==="
$PY -I python/04_possessions.py --check | tail -1

echo
echo "=== race model: outputs reproduce ==="
$PY -I python/05_race_model.py --check | tail -1

echo
echo "=== endgame audit: outputs reproduce ==="
$PY -I python/06_endgame_audit.py --check | tail -1

echo
echo "=== sensitivity and intervals: outputs reproduce ==="
$PY -I python/10_sensitivity.py --check | tail -1
$PY -I python/11_intervals.py --check | tail -1

echo
echo "=== final point: free-throw finishes reproduce ==="
$PY -I python/14_final_point.py --check | tail -1
$PY -I python/15_tbt_catalogue.py --check | tail -1
$PY -I python/13_tbt_import.py --check | tail -1
$PY -I python/16_tbt_final_point.py --check | tail -1

echo
echo "=== reconciliation: R from the raw inputs vs Python, every table ==="
# R builds its own event and game tables from the raw files, then every
# tier from those (about 5 minutes).
Rscript R/01_import.R | tail -1
Rscript R/04_possessions.R | tail -1
Rscript R/02_replay.R >/dev/null
Rscript R/05_race_model.R >/dev/null
Rscript R/06_endgame_audit.R >/dev/null
Rscript R/10_sensitivity.R >/dev/null
Rscript R/11_intervals.R >/dev/null
Rscript R/14_final_point.R >/dev/null
Rscript R/15_tbt_catalogue.R | tail -1
Rscript R/13_tbt_import.R | tail -1
Rscript R/16_tbt_final_point.R | tail -1
$PY -I python/03_reconcile.py | tail -1

echo
echo "=== diagrams: committed SVGs match a fresh build ==="
$PY -I python/09_diagrams.py --check | tail -1

echo
echo "=== report: README results match the outputs ==="
$PY -I python/07_report.py --check
