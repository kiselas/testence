"""An approved action must be fully paired in the current attempt's UI sequence."""

import json
from copy import deepcopy
from typing import Any

import pytest

from testence import ui_policy as ui
from testence.assurance import StepTimeline, evaluate_attempt, index_ui_attempt
from testence.contracts import load_plan
from tests.test_negative_actions import approved as approved
from tests.test_negative_actions import record


def edge(run, sid, kind):
    return next(e for e in run.events if e["kind"] == kind and e.get("step") == sid)


def attempt(run):
    return [e for e in run.events if e.get("proof_id") == run.tests[0].proof_id]


@pytest.mark.parametrize("negative", [False, True])
@pytest.mark.parametrize(
    "sid,aid,method",
    [("s3", "selected", "click"), ("s4", "selected", "select"), ("s6", "later", "select")],
)
def test_unclosed_gesture_keeps_diagnostic_only(approved, negative, sid, aid, method):
    run = record(approved, "sequence", failed=negative)
    plan = load_plan(approved)
    assert bool(ui.reviewed_ui_failures(run, plan)) is negative
    end = edge(run, sid, "step.end")
    run.events.remove(end)
    rows = attempt(run)
    state = evaluate_attempt(rows, rows[-1])
    assert state["assurance"] == "unverified"
    assert state["observed_required_assertions"] == 0
    assert not ui.reviewed_ui_failures(run, plan)
    reports: list[dict[str, Any]] = []
    a, b = ui.ui_plan_errors_batch(run, [plan, plan], diagnostics=reports)
    assert a == b
    assert any(f"{aid}: unclosed UI step" in msg for msg in a)
    assert any(aid + ":" in msg and f"missing ordered UI action {method}" in msg for msg in a)
    assert all(not item["findings"] for item in reports)
    assert "private" not in json.dumps([a, reports])


@pytest.mark.parametrize("kind", ["step.start", "step.end"])
@pytest.mark.parametrize("bad", [["private-id"], {"private-id": 1}, [], {}, 0, None, ""])
def test_unhashable_or_invalid_action_id_fails_closed(approved, kind, bad):
    run = record(approved, "invalid")
    plan = load_plan(approved)
    edge(run, "s3", kind)["step"] = bad
    errors = ui.ui_plan_errors(run, plan)
    assert any("UI step" in msg for msg in errors)
    assert "private" not in json.dumps(errors)
    assert not ui.reviewed_ui_failures(run, plan)


@pytest.mark.parametrize("kind", ["step.start", "step.end"])
@pytest.mark.parametrize(
    "field",
    [
        "worker",
        "attempt_id",
        "variant_id",
        "test",
        "case_id",
        "test_digest",
        "plan_digest",
        "policy_digest",
        "parameters",
        "run_id",
        "project_id",
        "attempt",
    ],
)
def test_index_rebuilt_for_foreign_click_even_with_matching_target(approved, kind, field):
    run = record(approved, "original")
    plan = load_plan(approved)
    assert ui.reviewed_ui_failures(run, plan)
    damaged = edge(run, "s3", kind)
    before = deepcopy(damaged)
    damaged[field] = {"x": "foreign"} if field == "parameters" else "foreign"
    assert damaged != before
    errors = ui.ui_plan_errors(run, plan)
    assert any("different attempt" in msg for msg in errors)
    assert any("selected: missing ordered UI action click" in msg for msg in errors)
    assert not ui.reviewed_ui_failures(run, plan)
    damaged.clear()
    damaged.update(before)
    assert ui.reviewed_ui_failures(run, plan)


@pytest.mark.parametrize("method", ["POST", "PATCH", "DELETE", "UNKNOWN", None])
def test_request_number_and_chronology_survive_indexing(approved, method):
    run = record(approved, "write", "read")
    plan = load_plan(approved)
    read = next(e for e in run.events if e["kind"] == "api.request")
    write = dict(read, method=method)
    run.events.insert(run.events.index(edge(run, "s5", "step.start")), write)
    rows = attempt(run)
    timeline = StepTimeline()
    evidence, steps = index_ui_attempt(
        rows, rows[0], interrupted={}, rejected={}, timeline=timeline
    )
    assert not evidence.error and set(steps) == {"ready", "selected", "later"}
    assert timeline.writes == [(rows.index(write), 2)]
    assert [(rows[i]["step"], rows[j]["step"]) for i, j in timeline.pairs] == [
        (sid, sid) for sid in ("s1", "s3", "s4", "s5", "s6", "s8")
    ]
    assert any("api.request #2 in attempt" in e for e in ui.ui_plan_errors(run, plan))
    assert not ui.reviewed_ui_failures(run, plan)
    run.events.remove(write)
    assert ui.reviewed_ui_failures(run, plan)


def test_no_second_event_scan_for_action_pairing(approved, monkeypatch):
    run = record(approved, "strict", "read")
    plan = load_plan(approved)
    original = ui._action_index
    calls = []

    class DirectOffsets(list):
        def __iter__(self):
            raise AssertionError("action index must reuse paired offsets")

    def indexed(events, timeline, *, single_attempt):
        calls.append(timeline)
        assert single_attempt
        return original(DirectOffsets(events), timeline, single_attempt=single_attempt)

    monkeypatch.setattr(ui, "_action_index", indexed)
    assert ui.reviewed_ui_failures(run, plan)
    assert len(ui.ui_plan_errors(run, plan)) == 1
    assert len(calls) == 2 and calls[0] is not calls[1]
    assert calls[0].pairs == calls[1].pairs


@pytest.mark.parametrize(
    "damage", ["write", "early", "extra", "reverse", "context", "mode", "late write", "replace"]
)
def test_invalid_sequence_never_earns_a_negative(approved, damage):
    run = record(approved, "changed", damage)
    plan = load_plan(approved)
    assert not ui.reviewed_ui_failures(run, plan)
    errors = ui.ui_plan_errors(run, plan)
    assert any("missing ordered UI action" in msg or "unexpected" in msg for msg in errors)
