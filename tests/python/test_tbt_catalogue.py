"""15_tbt_catalogue parsing rules on hand-built catalogue lines."""
from __future__ import annotations

import pytest

from conftest import load_script


@pytest.fixture(scope="module")
def mod():
    return load_script("python/15_tbt_catalogue.py", "elam_tbt_catalogue")


def one(mod, line):
    cat, info = mod.parse([line])
    return cat.row(0, named=True), info


def test_basic_row(mod):
    r, _ = one(mod, "  12  6/29/2018 TBT 2018   Gael Force vs Air Force Bomb Squad   82-54   Omar Samhan   Lay-up")
    assert (r["date"], r["year"], r["team_a"], r["team_b"]) == ("2018-06-29", 2018, "Gael Force", "Air Force Bomb Squad")
    assert (r["winner_score"], r["loser_score"], r["scorer"], r["finish"]) == (82, 54, "Omar Samhan", "two")


def test_form_feed_two_digit_year_and_seeds(mod):
    r, _ = one(mod, "\f578     7/20/25 TBT 2025   (2) Eberlein Drive vs (6) Tampa Pickup   86-68   Pedro Bradshaw   Two-point jumper")
    assert (r["date"], r["team_a"], r["team_b"]) == ("2025-07-20", "Eberlein Drive", "Tampa Pickup")


def test_team_name_holding_v(mod):
    r, _ = one(mod, "563   7/19/25 TBT 2025   (1) The Ville vs (8) Boston v Cancer   91-71   Chris Jones   Three")
    assert (r["team_b"], r["finish"]) == ("Boston v Cancer", "three")


def test_bare_v_separator_and_jamboree_year(mod):
    r, _ = one(mod, "  5  6/17/2017 TBT Jamboree   Brothers Dat Ball v ATL Hoops4Hunger   77-74   Josh Selby   Mid-range")
    assert (r["year"], r["team_a"], r["team_b"]) == (2017, "Brothers Dat Ball", "ATL Hoops4Hunger")


def test_loser_listed_first_and_free_throw(mod):
    r, _ = one(mod, "609   7/18/2026 TBT 2026   The Ville vs La Familia   68-72   Darryl Morsell   Free Throw")
    assert (r["winner_score"], r["loser_score"], r["finish"]) == (72, 68, "ft")


def test_misspelled_three(mod):
    r, _ = one(mod, " 72   7/28/2018 TBT 2018   Golden Eagles vs. Talladega Knights   73-66   Jamil Wilson   Thee")
    assert r["finish"] == "three"


def test_scorer_and_type_run_together(mod):
    assert mod.split_tail("Guillaume Payen-Boucard free throw") == ("Guillaume Payen-Boucard", "free throw")


def test_year_missing_from_date(mod):
    r, _ = one(mod, "162   7/10 TBT 2020   Red Scare vs. House of 'Paign   83-76   Trey Landers   Dunk")
    assert r["date"] == "2020-07-10"


def test_unknown_shot_type_stops(mod):
    with pytest.raises(ValueError, match="unknown shot type"):
        mod.parse(["  9  6/18/2017 TBT Jamboree   A vs B   77-68   X Y   Bank shot"])


def test_cebl_and_all_star_held_out(mod):
    cat, info = mod.parse([
        "168   7/25/20 CEBL 2020   Niagara River Lions vs. Hamilton   97-85   Daniel Mullings   Layup",
        "313   3/20/22 NBA All-Star 2022   Team LeBron vs Team Durant   163-160   LeBron James   Mid-range fade",
    ])
    assert cat.height == 0 and info["held"] == {"CEBL": 1, "NBA All-Star": 1}
