"""16_tbt_final_point: rule-period rows and the Newcombe difference interval,
on hand-built frames with known answers."""
from __future__ import annotations

import polars as pl
import pytest

from conftest import load_script


@pytest.fixture(scope="module")
def tfp():
    return load_script("python/16_tbt_final_point.py", "elam_tbt_final_point")


def frame(rows):
    """rows: (year, finish)."""
    return pl.DataFrame([{"year": y, "finish": f} for y, f in rows])


def test_period_rows_split_at_2020(tfp):
    f = frame([(2019, "ft"), (2019, "two"), (2020, "ft"), (2020, "three"),
               (2026, "two"), (2017, "ft")])
    out = tfp.counts(f, "tbt", tfp.PERIODS)
    got = {r["scope"]: (r["races"], r["ft"]) for r in out.iter_rows(named=True)}
    assert got["2017-2019"] == (3, 2)
    assert got["2020-2026"] == (3, 1)
    assert got["all"] == (6, 3)
    assert got["2020"] == (2, 1)


def test_period_bounds_are_inclusive(tfp):
    f = frame([(2016, "ft"), (2017, "ft"), (2026, "two"), (2027, "ft")])
    got = {r["scope"]: r["races"] for r in tfp.counts(f, "tbt", tfp.PERIODS).iter_rows(named=True)}
    assert got["2017-2019"] == 1
    assert got["2020-2026"] == 1


def test_no_period_rows_without_periods(tfp):
    out = tfp.counts(frame([(2024, "ft"), (2025, "two")]), "tbt_pbp")
    assert sorted(out["scope"].to_list()) == ["2024", "2025", "all"]


def test_newcombe_matches_published_example(tfp):
    # Newcombe (1998), Statistics in Medicine 17:873-890, Table II example:
    # 56/70 vs 48/80, method 10 (hybrid score) gives 0.0524 to 0.3339.
    f = frame([(2021, "ft")] * 56 + [(2021, "two")] * 14 +
              [(2018, "ft")] * 48 + [(2018, "two")] * 32)
    d = tfp.rule_difference(tfp.counts(f, "tbt", tfp.PERIODS)).row(0, named=True)
    assert d["diff"] == pytest.approx(0.2, abs=1e-12)
    assert d["diff_lo"] == pytest.approx(0.0524, abs=5e-5)
    assert d["diff_hi"] == pytest.approx(0.3339, abs=5e-5)
    assert (d["later_ft"], d["later_races"], d["earlier_ft"], d["earlier_races"]) == (56, 70, 48, 80)


def test_difference_sign_is_later_minus_earlier(tfp):
    f = frame([(2022, "two")] * 9 + [(2022, "ft")] + [(2019, "ft")] * 5 + [(2019, "two")] * 5)
    d = tfp.rule_difference(tfp.counts(f, "tbt", tfp.PERIODS)).row(0, named=True)
    assert d["diff"] == pytest.approx(-0.4)
    assert d["diff_lo"] < d["diff"] < d["diff_hi"]


def test_build_gives_period_rows_for_catalogue_only(tfp):
    cat = pl.DataFrame({"row": [1, 2, 3], "year": [2019, 2020, 2024],
                        "finish": ["ft", "two", "two"]})
    games = pl.DataFrame({"cat_row": [3], "status": ["ok"], "finish": ["ft"],
                          "need": ["1"], "year": [2024]})
    summary, _, differ = tfp.build(cat, games)
    got = {(r["source"], r["scope"]): (r["races"], r["ft"]) for r in summary.iter_rows(named=True)}
    assert got[("tbt", "2017-2019")] == (1, 1)
    assert got[("tbt", "2020-2026")] == (2, 1)  # play-by-play finish replaces the catalogue's
    assert ("tbt_pbp", "2020-2026") not in got
    assert differ.height == 1
