"""An operation returning successfully cannot substitute for its recorded UI result."""

import pytest

from testence.assurance import evaluate_attempt, ui_steps
from tests.test_assurance_scope import _ui

# Method, expected properties, observed properties and the decisive boolean.
CASES = (
    ("expect_text", {"text": "Saved", "exact": True}, {"matched": True}, "matched"),
    (
        "expect_text",
        {"text": "Saved", "exact": True, "unique": True},
        {"matched": True, "unique": True},
        "unique",
    ),
    ("expect_visible", {"visible": True}, {"visible": True}, "visible"),
    ("expect_enabled", {"enabled": True}, {"enabled": True}, "enabled"),
    ("expect_disabled", {"enabled": False}, {"enabled": False}, "enabled"),
    (
        "expect_value",
        {"exact": True, "visible": True, "value_from_plan": True},
        {"matched": True, "visible": True},
        "matched",
    ),
)


def observed(case):
    method, expected, actual, _ = case
    events = _ui(False)
    start, begin, check, finish, _ = events
    start["plan"]["schema"] = "testence/planspec/2"
    for edge in (begin, finish):
        edge["operation"].update(method=method, producer=f"testence.dsl.steps.Actions.{method}")
    check.update(
        expected=dict(expected, target=begin["target"]), actual=dict(actual, target=begin["target"])
    )
    assert ui_steps(events) == {"Dish": begin}
    assert evaluate_attempt(events, events[-1])["assurance"] == "verified"
    return events


def reject(events):
    result = evaluate_attempt(events, events[-1])
    assert not ui_steps(events)
    assert result["assurance"] == "unverified"
    assert result["required_assertions"] == 1
    assert result["observed_required_assertions"] == 0
    assert "private" not in str(result["assurance_reasons"])
    return result["assurance_reasons"]


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("fault", ["missing", "opposite", "number", "target", "error", "opaque"])
def test_passed_dispatch_with_incompatible_actual_is_not_proof(case, fault):
    events = observed(case)
    check = events[2]
    actual, flag = check["actual"], case[-1]
    if fault == "missing":
        del actual[flag]
    elif fault == "opposite":
        actual[flag] = not actual[flag]
    elif fault == "number":
        actual[flag] = int(actual[flag])
    elif fault == "target":
        actual["target"] = "private-other"
    elif fault == "error":
        actual["error"] = "private-failure"
    else:
        check["actual"] = "private-body"
    reject(events)


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("outcome", ["failed", "inconclusive"])
def test_error_and_success_observations_are_not_interchangeable(case, outcome):
    events = observed(case)
    check, finish, end = events[-3:]
    check["outcome"] = outcome
    finish["status"] = "fail"
    finish["operation"]["dispatch"] = "raised"
    end["status"] = "failed"
    assert "Dish: missing UI error observation" in reject(events)
    check["actual"] = {"error": "private-error"}
    expected = "violated" if outcome == "failed" else "inconclusive"
    assert evaluate_attempt(events, end)["assurance"] == expected
    check["actual"]["matched"] = True
    reject(events)


@pytest.mark.parametrize("case", CASES)
def test_current_plan_cannot_drop_the_expected_property(case):
    events = observed(case)
    events[2]["expected"] = {"target": events[1]["target"]}
    reject(events)


@pytest.mark.parametrize("case,flag", [(CASES[0], "visible"), (CASES[2], "matched")])
def test_extra_negative_flag_cannot_coexist_with_a_success(case, flag):
    events = observed(case)
    events[2]["actual"][flag] = False
    reject(events)


def test_interrupted_inconsistent_check_reports_both_causes():
    events = observed(CASES[0])
    events[2]["actual"]["matched"] = False
    events.insert(-2, dict(kind="api.request", method="POST"))
    reasons = reject(events)
    assert "unexpected test API request during UI check: Dish" in reasons
    assert "Dish: conflicting UI observation" in reasons
