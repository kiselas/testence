"""An empty list and an omitted weakening field permit strict steps. No other JSON does."""

import json
from copy import deepcopy

import pytest

from testence.assurance import evaluate_attempt, index_ui_attempt, ui_steps
from testence.evidence.reconcile import reconcile_events
from testence.metrics import read_raw_run
from testence.timing_workload import comparison, describe
from tests.test_assurance import _assertion, _events
from tests.test_assurance_scope import _ui
from tests.test_timing_workload import write_run


def action_rows(outcome="passed"):
    start, check, end = _events(_assertion(outcome), status=outcome)
    edges = [dict(end, kind=kind, step="s1") for kind in ("step.start", "step.end")]
    rows = [start, *edges, check, end]
    for seq, row in enumerate(rows, 1):
        row.update(seq=seq, event_id=f"controller:{seq}")
    return rows


@pytest.mark.parametrize("index", [1, 2])
@pytest.mark.parametrize("outcome", ["passed", "failed"])
@pytest.mark.parametrize(
    "bad",
    [
        None,
        False,
        True,
        0,
        1,
        "",
        "private-flag",
        {},
        {"private-flag": 1},
        [None],
        [False],
        [" "],
        ["private-flag", {}],
    ],
)
def test_invalid_flag_data_is_not_a_pass_or_a_product_violation(index, outcome, bad):
    rows = action_rows(outcome)
    base = evaluate_attempt(rows, rows[-1])
    assert base["assurance"] == ("verified" if outcome == "passed" else "violated")
    rows[index]["weakenings"] = bad
    before = deepcopy(rows)
    state = evaluate_attempt(rows, rows[-1])
    assert state["assurance"] == "unverified"
    assert state["assurance_reasons"] == ["invalid step weakenings"]
    assert state["weakenings"] == [] and "private-flag" not in json.dumps(state)
    assert rows == before
    assert state["observed_required_assertions"] == int(outcome == "passed")


@pytest.mark.parametrize("index", [1, 2])
@pytest.mark.parametrize("outcome", ["passed", "failed"])
def test_well_formed_markers_do_not_hide_independent_failures(index, outcome):
    rows = action_rows(outcome)
    rows[index]["weakenings"] = ["fast-actionability"]
    rows[3 - index]["weakenings"] = []
    state = evaluate_attempt(rows, rows[-1])
    assert state["assurance"] == ("unverified" if outcome == "passed" else "violated")
    assert state["weakenings"] == ["fast-actionability"]
    assert state["observed_required_assertions"] == int(outcome == "passed")
    if outcome == "passed":
        assert state["assurance_reasons"] == ["actionability weakened: fast-actionability"]


def test_collect_each_label_once_and_ignore_stale_terminal_projection():
    rows = action_rows()
    rows[-1]["weakenings"] = ["stale"]
    rows[1]["weakenings"] = ["z", "a"]
    rows[2]["weakenings"] = ["a", "b"]
    state = evaluate_attempt(rows, rows[-1])
    assert state["weakenings"] == ["a", "b", "z"]
    assert state["assurance"] == "unverified"
    for edge in rows[1:3]:
        edge["weakenings"] = []
    assert evaluate_attempt(rows, rows[-1])["assurance"] == "verified"


@pytest.mark.parametrize("state", ["skipped", "aborted", "not_run"])
def test_interrupted_attempt_remains_inconclusive(state):
    rows = action_rows()
    rows[2]["weakenings"] = True
    rows[-1]["status"] = state
    result = evaluate_attempt(rows, rows[-1])
    assert result["assurance"] == "inconclusive"
    assert "invalid step weakenings" in result["assurance_reasons"]


@pytest.mark.parametrize("bad", [False, 1, {}, ["fast-actionability"]])
def test_unbound_recording_still_diagnoses_both_edges(bad):
    rows = action_rows()
    rows[0]["assertions"] = []
    rows[1]["weakenings"] = bad
    rows[2]["weakenings"] = ["fast-actionability"]
    state = evaluate_attempt(rows, rows[-1])
    assert state["assurance"] == "unverified"
    assert state["weakenings"] == ["fast-actionability"]
    assert ("invalid step weakenings" in state["assurance_reasons"]) == (not isinstance(bad, list))


@pytest.mark.parametrize("group", [False, True])
@pytest.mark.parametrize("index", [1, -2])
@pytest.mark.parametrize("value", [["fast-actionability"], None, {}, False, ""])
def test_non_strict_check_loses_all_of_its_ui_observations(group, index, value):
    rows = _ui(group)
    rows[index]["weakenings"] = []
    assert evaluate_attempt(rows, rows[-1])["assurance"] == "verified"
    rows[index]["weakenings"] = value
    assert ui_steps(rows) == {}
    rejected: dict[str, str] = {}
    _, steps = index_ui_attempt(rows, rows[0], interrupted={}, rejected=rejected)
    assert not steps
    assert set(rejected) == ({"Shop", "Dish"} if group else {"Dish"})
    state = evaluate_attempt(rows, rows[-1])
    assert state["assurance"] == "unverified"
    assert state["required_assertions"] == (2 if group else 1)
    assert state["observed_required_assertions"] == 0
    assert "Dish: non-strict UI check" in state["assurance_reasons"]
    if group:
        assert "Shop: non-strict UI check" in state["assurance_reasons"]


@pytest.mark.parametrize("group", [False, True])
@pytest.mark.parametrize("value", [["fast-actionability"], False])
def test_unrelated_edge_preserves_strict_ui_observations(group, value):
    rows = _ui(group)
    extra = [dict(rows[-1], kind=kind, step="s2") for kind in ("step.start", "step.end")]
    extra[-1].update(weakenings=value, status="ok")
    rows[1:1] = extra
    for seq, row in enumerate(rows, 1):
        row.update(seq=seq, event_id=f"controller:{seq}")
    state = evaluate_attempt(rows, rows[-1])
    assert state["assurance"] == "unverified"
    assert state["observed_required_assertions"] == (2 if group else 1)
    assert not any("non-strict UI check" in error for error in state["assurance_reasons"])


@pytest.mark.parametrize("kind", ["step.start", "step.end"])
@pytest.mark.parametrize("value", [False, 1, ["fast-actionability"]])
def test_speed_percentage_requires_strict_edges_even_with_stale_verdict(tmp_path, kind, value):
    raw = read_raw_run(write_run(tmp_path, "strict"))
    events = reconcile_events(raw)
    baseline = describe(raw, events)
    assert baseline["verified"] == 2 and not baseline["issues"]
    next(e for e in events if e["kind"] == kind)["weakenings"] = value
    changed = describe(raw, events)
    assert changed["verified"] == 2
    assert "non_strict_step" in changed["issues"]
    report = comparison(dict(workload=baseline, wall_ms=1000), dict(workload=changed, wall_ms=500))
    assert report["wall_change_pct"] is None
    next(e for e in raw if e["kind"] == kind)["weakenings"] = value
    recovered = reconcile_events(raw)
    ends = [e for e in recovered if e["kind"] == "test.end"]
    assert [e["status"] for e in ends] == ["passed", "passed"]
    assert [e["assurance"] for e in ends] == ["unverified", "verified"]
    assert "assurance_gap" in describe(raw, recovered)["issues"]
