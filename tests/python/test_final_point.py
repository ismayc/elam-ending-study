"""14_final_point rules on hand-built races with known answers."""
from __future__ import annotations

import polars as pl
import pytest

from conftest import load_script


@pytest.fixture(scope="module")
def fp_mod():
    return load_script("python/14_final_point.py", "elam_final_point")


def run(mod, rows, target, start_seq=0, source="replay", race_period=4):
    """rows: (period, secs_left, location, actionType, description, score_h, score_a)."""
    ev = pl.DataFrame(
        [{"gameId": "g", "seq": i, "period": p, "secs_left": s, "location": loc,
          "actionType": t, "description": d, "score_h": h, "score_a": a}
         for i, (p, s, loc, t, d, h, a) in enumerate(rows)],
        schema_overrides={"period": pl.Int32, "score_h": pl.Int32, "score_a": pl.Int32,
                          "seq": pl.Int64})
    races = pl.DataFrame([{"source": source, "gameId": "g", "race_period": race_period,
                           "league": "nba", "season": "2025-26", "season_type": "regular",
                           "start_seq": start_seq, "target": target}],
                         schema_overrides={"race_period": pl.Int32})
    return mod.final_points(ev, races).row(0, named=True)


START = (4, 230.0, "h", "Timeout", "TIMEOUT", 100, 95)  # trigger; target 108


def test_free_throw_pair_ends_on_the_second(fp_mod):
    r = run(fp_mod, [START,
                     (4, 100.0, "h", "Made Shot", "Lee 2' Layup", 106, 95),
                     (4, 80.0, "v", "Foul", "S.FOUL", 106, 95),
                     (4, 80.0, "h", "Free Throw", "Lee Free Throw 1 of 2", 107, 95),
                     (4, 80.0, "h", "Free Throw", "Lee Free Throw 2 of 2", 108, 95)], 108)
    assert (r["finish"], r["need"], r["overshoot"], r["winner"]) == ("ft", "2", 0, "home")


def test_and_one_logged_free_throw_first_is_the_basket(fp_mod):
    # The feed puts the and-one's free throw before the basket and stamps it
    # with both scores (seen in 0022301112). Need 2: the basket ends it.
    r = run(fp_mod, [START,
                     (4, 60.0, "h", "Made Shot", "Lee 2' Layup", 106, 95),
                     (4, 50.0, "v", "Foul", "S.FOUL", 106, 95),
                     (4, 50.0, "h", "Free Throw", "Lee Free Throw 1 of 1", 109, 95),
                     (4, 50.0, "h", "Made Shot", "Lee 8' Driving Layup", 109, 95)], 108)
    assert (r["finish"], r["overshoot"], r["need"]) == ("two", 0, "2")


def test_and_one_that_falls_short_ends_on_the_free_throw(fp_mod):
    # Need 3: a two leaves 1, and the and-one free throw scores it.
    r = run(fp_mod, [START,
                     (4, 70.0, "h", "Made Shot", "Lee 2' Layup", 105, 95),
                     (4, 40.0, "h", "Made Shot", "Lee 8' Driving Layup", 107, 95),
                     (4, 40.0, "h", "Free Throw", "Lee Free Throw 1 of 1", 108, 95)], 108)
    assert (r["finish"], r["need"], r["overshoot"]) == ("ft", "3+", 0)


def test_three_past_the_target(fp_mod):
    r = run(fp_mod, [START,
                     (4, 90.0, "v", "Made Shot", "Kim 3PT Jump Shot", 100, 107),
                     (4, 20.0, "v", "Made Shot", "Kim 26' 3PT Jump Shot", 100, 110)], 108)
    assert (r["finish"], r["need"], r["overshoot"], r["winner"]) == ("three", "1", 2, "away")


def test_two_technical_free_throws_on_one_row(fp_mod):
    # Two free throws stamped on one row (seen in 0022400439): still a free
    # throw finish, overshoot 0.
    r = run(fp_mod, [START,
                     (4, 90.0, "v", "Made Shot", "Kim 2' Layup", 100, 107),
                     (4, 35.7, "v", "Free Throw", "Kim Free Throw Technical", 100, 109)], 108)
    assert (r["finish"], r["need"], r["overshoot"]) == ("ft", "1", 0)


def test_window_and_clock_bin(fp_mod):
    rows = [START, (4, 61.0, "h", "Made Shot", "Lee 3PT Jump Shot", 108, 95)]
    r = run(fp_mod, rows, 108)
    assert (r["window"], r["clock_bin"]) == ("q4_before_last_minute", "2")
    rows = [START, (4, 59.0, "h", "Made Shot", "Lee 3PT Jump Shot", 108, 95)]
    r = run(fp_mod, rows, 108)
    assert (r["window"], r["clock_bin"]) == ("q4_last_minute", "1")
    rows = [START, (4, 200.0, "h", "Made Shot", "Lee 3PT Jump Shot", 108, 95)]
    assert run(fp_mod, rows, 108)["clock_bin"] == "4"     # 2:00 or more left
    rows = [START, (5, 100.0, "h", "Made Shot", "Lee 3PT Jump Shot", 108, 95)]
    r = run(fp_mod, rows, 108)
    assert (r["window"], r["clock_bin"]) == ("overtime", "ot")


def test_mid_game_race_has_no_clock_bin(fp_mod):
    rows = [(2, 300.0, "h", "Timeout", "TIMEOUT", 40, 38),
            (2, 200.0, "v", "Made Shot", "Kim 3PT Jump Shot", 40, 46),
            (2, 100.0, "v", "Made Shot", "Kim 2' Layup", 40, 48)]
    r = run(fp_mod, rows, 48, source="mid_game", race_period=2)
    assert (r["window"], r["clock_bin"], r["finish"]) == ("mid_game", None, "two")


def test_wilson_interval_matches_a_known_value(fp_mod):
    lo, hi = fp_mod.wilson(pl.lit(18.0), pl.lit(100.0))
    out = pl.select(lo=lo, hi=hi).row(0)
    assert out == pytest.approx((0.117001, 0.266675), abs=1e-5)  # by hand, z = 1.96
