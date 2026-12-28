"""Regression checks outside the frozen dropped-oracle corpus source."""

import pytest

from testence.assurance import evaluate_attempt
from testence.export import LoadedRun
from tests.test_assurance import _assertion, _events


def test_different_terminal_cannot_replace_the_actual_failure():
    events = _events(_assertion(), status="failed")
    other = {**events[-1], "status": "passed"}
    state = evaluate_attempt(events, other)
    assert state["assurance"] == "unverified"
    assert "different terminal event" in state["assurance_reasons"]


def test_api_inventory_cannot_hide_a_missing_assertion_behind_an_optional_alias():
    events = _events(_assertion())
    items = events[0]["assertions"]
    second = {**items[0], "id": "second"}
    items.extend([second, {**second, "required": False}])
    result = LoadedRun.from_events(events).tests[0]
    assert result.assurance == "unverified"
    assert "duplicate or missing assertion declaration ID" in result.assurance_reasons
    counts = evaluate_attempt(events, events[-1])
    assert counts["required_assertions"] == 2
    assert counts["observed_required_assertions"] == 1


@pytest.mark.parametrize("damage", ["early", "late", "restart", "extra-end", "missing-end"])
def test_closed_attempt_required_for_a_decisive_observation(damage):
    events = _events(_assertion())
    end = events[-1]
    if damage == "early":
        events.insert(0, events.pop(1))
    elif damage == "late":
        events.append(events.pop(1))
    elif damage == "restart":
        events.insert(1, dict(events[0]))
    elif damage == "extra-end":
        events.append(dict(end))
    else:
        events.pop()
    result = evaluate_attempt(events, end)
    assert result["assurance"] == "unverified"
    if damage in {"early", "late"}:
        assert result["observed_required_assertions"] == 0


@pytest.mark.parametrize("outcome", ["passed", "failed"])
@pytest.mark.parametrize(
    "field", ["variant_id", "parameters", "worker", "proof_id", "attempt_id", "test_digest"]
)
def test_foreign_read_cannot_confirm_or_violate_the_current_attempt(outcome, field):
    events = _events(_assertion(outcome))
    events[1][field] = {"item": "different"} if field == "parameters" else "different"
    result = evaluate_attempt(events, events[-1])
    assert result["assurance"] == "unverified"
    assert result["observed_required_assertions"] == 0


@pytest.mark.parametrize("damage", ["flag", "inventory", "id", "outcome", "sparse", "partial"])
def test_malformed_proof_does_not_confirm_a_success(damage):
    events = _events(_assertion())
    start = events[0]
    if damage == "flag":
        start["assertions"][0]["required"] = 1
    elif damage == "inventory":
        start["assertions"] = 1
    elif damage == "id":
        start["assertions"].append({"id": [], "required": False})
    elif damage == "outcome":
        events[1]["outcome"] = "success"
    elif damage == "sparse":
        start["plan"]["schema"] = "testence/planspec/2"
    else:
        events[1]["plan_digest"] = start["plan_digest"]
    assert evaluate_attempt(events, events[-1])["assurance"] == "unverified"
