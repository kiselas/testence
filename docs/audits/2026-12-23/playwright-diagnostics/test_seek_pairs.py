"""Synthetic clock relationships and matched-case controls, no browser."""

from copy import deepcopy

import pytest
from seek_pairs import compare, link_intervals, navigation_cost
from test_seek_report import example
from test_transition_report import sample
from transition_report import spans


def test_observer_install_and_dispose_are_measured_separately():
    ops = {"goto": [1, 11_000_000, 0]}
    assert navigation_cost(ops, False) == (11, 0)
    ops["other"] = [2, 3_000_000, 0]
    assert navigation_cost(ops, True) == (11, 3)


@pytest.mark.parametrize(
    "kind,bad",
    [
        ("goto", [True, 1, 0]),
        ("goto", [2, 1, 0]),
        ("other", [1, 1, 0]),
        ("other", [2, 0, 0]),
        ("other", [2, 1, 1]),
        ("other", [2, 1, False]),
        ("click", [1, 1, 0]),
    ],
)
def test_extra_or_invalid_navigation_work_blocks_comparison(kind, bad):
    ops = {"goto": [1, 11, 0], "other": [2, 1, 0]}
    ops[kind] = bad
    with pytest.raises(AssertionError):
        navigation_cost(ops, True)


def test_strict_lookup_and_geometry_have_distinct_clipped_intervals():
    row, wire = example()
    data = link_intervals(row, wire, dict(link_to_input=37, match_to_input=46))
    assert data == dict(
        polls=2,
        cpu=1.3,
        lookup_work=4,
        match_before_lookup_min=12,
        match_before_lookup_max=20,
        gap_after_match_min=9,
        gap_after_match_max=17,
        gap_after_geometry_min=0,
        gap_after_geometry_max=8,
        lookup_finished_before_match=0,
    )


@pytest.mark.parametrize("lag,earlier", [(0, 1), (23, 1), (24, 0), (26, 0), (80, 0)])
def test_observation_can_be_later_than_a_successful_query(lag, earlier):
    data = link_intervals(*example(), dict(link_to_input=lag, match_to_input=lag))
    assert data["lookup_finished_before_match"] == earlier
    assert 0 <= data["match_before_lookup_min"] <= data["match_before_lookup_max"] <= 31
    assert data["gap_after_match_min"] == data["gap_after_geometry_min"]


@pytest.mark.parametrize(
    "ready,present",
    [(43, 42), (0, True), (-1, 4), (0, float("inf")), (0, 30000), (float("nan"), 40)],
)
def test_reject_reversed_or_invalid_marker(ready, present):
    with pytest.raises(AssertionError):
        link_intervals(*example(), dict(link_to_input=ready, match_to_input=present))


@pytest.mark.parametrize(
    "index,value",
    [
        (0, 11.0),
        (1, 442.0),
        (4, 1),
        (5, 7),
        (5, 41),
        (5, True),
        (6, True),
        (7, 130.0 + 1),
        (8, True),
        (8, 2),
    ],
)
def test_menu_clock_cannot_change_independently(index, value):
    data, clock, run, pairs = sample()
    clock["rows"][0][index] = value
    with pytest.raises(AssertionError):
        spans(data, clock, run, pairs)


@pytest.mark.parametrize("damage", ["duplicate", "absent", "legacy"])
def test_missing_or_ambiguous_marker_fails_closed(damage):
    data, clock, run, pairs = sample()
    if damage == "duplicate":
        clock["rows"] *= 2
    elif damage == "legacy":
        data["rows"][0].pop()
    else:
        clock["rows"].clear()
    with pytest.raises((AssertionError, ValueError)):
        spans(data, clock, run, pairs)


def cases():
    ids = [460] + [i for i in range(442, 466) if i != 460]
    return {i: dict(navigation=10, seek=30, action=50, button=40, three=100) for i in ids}


@pytest.mark.parametrize("low,high,expected", [(0, 1, [-4, -1]), (1, 3, [-3, 1]), (5, 9, [1, 7])])
def test_interval_changes_use_opposite_endpoints(low, high, expected):
    a, b = cases(), cases()
    for side in (a, b):
        for row in side.values():
            row.update(gap_after_match_min=0, gap_after_match_max=0)
    a[460].update(gap_after_match_min=1, gap_after_match_max=2)
    a[442].update(gap_after_match_min=2, gap_after_match_max=4)
    b[442].update(gap_after_match_min=low, gap_after_match_max=high)
    result = compare(a, b)
    assert result["bounds"]["gap_after_match"] == dict(first_delta=[-2, -1], delta=expected)
    assert "gap_after_match_min" not in result["fields"]


@pytest.mark.parametrize("damage", ["missing", "reversed"])
def test_bad_intervals_reject_the_pair(damage):
    a, b = cases(), cases()
    for side in (a, b):
        for row in side.values():
            row.update(gap_after_geometry_min=1, gap_after_geometry_max=3)
            if side is b and damage == "missing":
                del row["gap_after_geometry_max"]
    if damage == "reversed":
        b[445]["gap_after_geometry_max"] = 0
    with pytest.raises(AssertionError):
        compare(a, b)


def test_compare_pairs_by_case_and_exclude_first_from_steady_state():
    a = cases()
    b = deepcopy(a)
    b[460].update(navigation=510, three=600)
    b[442].update(seek=15, action=35, button=70, three=115)
    b[443].update(seek=31, action=51, button=30, three=91)
    b[444].update(seek=5, action=25, three=75)
    b[445].update(button=52, three=112)
    result = compare(a, b)
    assert result["shorter_seek_only"] == result["shorter_path_only"] == 1
    assert result["fields"]["three"] == dict(
        first_delta=500, totals=[2300, 2293], p95=[100, 112], delta=-7, median_abs_delta=0, lower=2
    )


@pytest.mark.parametrize(
    "damage",
    [
        "missing",
        "foreign",
        "reverse",
        "different",
        "bool",
        "negative",
        "nan",
        "too_long",
        "wrong_sum",
        "missing_button",
    ],
)
def test_reject_incomplete_or_impossible_path(damage):
    a = cases()
    b = deepcopy(a)
    if damage == "missing":
        del b[462]
    elif damage == "foreign":
        a[555] = a.pop(465)
        b[555] = b.pop(465)
    elif damage == "reverse":
        b = dict(reversed(b.items()))
    elif damage == "different":
        b[448]["polls"] = 2
    elif damage == "missing_button":
        del b[455]["button"]
    else:
        key, number = {
            "bool": ("seek", True),
            "negative": ("seek", -1),
            "nan": ("action", float("nan")),
            "too_long": ("seek", 51),
            "wrong_sum": ("three", 99),
        }[damage]
        b[442][key] = number
    with pytest.raises(AssertionError):
        compare(a, b)
