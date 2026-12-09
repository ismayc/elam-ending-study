"""13_tbt_import rules on hand-built play rows with known answers."""
from __future__ import annotations

import pytest

from conftest import load_script


@pytest.fixture(scope="module")
def mod():
    return load_script("python/13_tbt_import.py", "elam_tbt_import")


def R(clock, side, v, h, play):
    return {"clock": clock, "side": side, "v": v, "h": h, "play": play}


def test_free_throw_pair_is_one_trip(mod):
    rows = [R("01:00", "home", 70, 75, "Foul by A"),
            R("01:00", "visitor", 71, 75, "X made free throw"),
            R("01:00", "visitor", 72, 75, "X made free throw")]
    fp = mod.final_point(rows, 72, "visitor")
    assert (fp["finish"], fp["winner_before_trip"]) == ("ft", 70)


def test_and_one_short_of_target_ends_on_the_free_throw(mod):
    rows = [R("01:00", "home", 69, 70, "Y missed jump shot"),
            R("01:00", "visitor", 71, 70, "X made layup"),
            R("01:00", "home", 71, 70, "Foul by B"),
            R("01:00", "visitor", 72, 70, "X made free throw")]
    fp = mod.final_point(rows, 72, "visitor")
    assert (fp["finish"], fp["winner_before_trip"]) == ("ft", 69)


def test_three_past_the_target(mod):
    rows = [R("09:00", "home", 60, 71, "Z made 3-pt. jump shot")]
    fp = mod.final_point([R("09:00", "home", 60, 68, "Foul by C")] + rows, 70, "home")
    assert (fp["finish"], fp["winner_before_trip"]) == ("three", 68)


def test_late_logged_loser_row_is_not_winner_scoring(mod):
    rows = [R("00:00", "home", 60, 78, "W made layup"),
            R("00:00", "visitor", 62, 78, "V made jump shot")]
    assert mod.final_point([R("00:00", "home", 60, 76, "Foul")] + rows, 78, "home")["scored_after"] is False


def test_winner_scoring_after_the_target_is_flagged(mod):
    rows = [R("00:00", "home", 60, 76, "Foul by D"),
            R("00:00", "home", 60, 78, "W made layup"),
            R("00:00", "home", 60, 80, "W made layup")]
    assert mod.final_point(rows, 78, "home")["scored_after"] is True


def test_period_table_layout(mod):
    periods = [("4th Quarter", [R("00:10", "home", 70, 71, "Foul by E")]),
               ("OT", [R("09:00", "home", 70, 73, "made layup")])]
    layout, before, elam = mod.elam_segment(periods)
    assert layout == "period_table" and before[-1]["h"] == 71 and len(elam) == 1


def test_in_q4_trigger_is_first_dead_ball_at_or_under_four_minutes(mod):
    q4 = [R("04:05", "home", 60, 60, "Foul by F"),
          R("03:59", "visitor", 62, 60, "made layup"),
          R("03:57", "visitor", 62, 60, "Foul by G"),
          R("00:00", "visitor", 70, 60, "made layup")]
    layout, before, elam = mod.elam_segment([("4th Quarter", q4)])
    assert layout == "in_q4" and (before[-1]["v"], before[-1]["h"]) == (62, 60) and len(elam) == 1


def test_crossing_row_must_be_the_winners_made_shot(mod):
    rows = [R("01:00", "home", 70, 70, "Foul"), R("01:00", "visitor", 72, 70, "Foul by H")]
    with pytest.raises(ValueError, match="crossing row"):
        mod.final_point(rows, 72, "visitor")
