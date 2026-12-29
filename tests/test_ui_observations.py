"""An operation returning successfully cannot substitute for its recorded UI result."""

import pytest

from testence.assurance import evaluate_attempt, ui_steps
from testence.export import LoadedRun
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


def nested_action(events, position, step="s2"):
    op = dict(
        method="click",
        producer="testence.dsl.steps.Actions.click",
        engine_type="playwright",
        browser_context="ctx",
    )
    begin = dict(
        events[1], step=step, target="testid='private'", operation=dict(op, dispatch="not_called")
    )
    end = dict(
        events[-2], step=step, status="ok", operation=dict(op, dispatch="returned"), children=0
    )
    events[position:position] = [begin, end]
    for seq, event in enumerate(events, 1):
        event.update(seq=seq, event_id=f"controller:{seq}")


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("position", [2, 3])
@pytest.mark.parametrize("step", ["s1", "s2"])
def test_nested_click_cannot_supply_ui_proof_even_with_zero_children(case, position, step):
    events = observed(case)
    nested_action(events, position, step)
    assert events[-2]["children"] == 0
    assert "Dish: nested step inside UI check" in reject(events)


@pytest.mark.parametrize("count", [False, 0.0, "0", -1, 1, None])
def test_child_count_is_exact_when_present(count):
    events = observed(CASES[0])
    events[-2]["children"] = count
    assert "Dish: invalid child count for UI check" in reject(events)


def test_removing_the_schema_cannot_hide_a_missing_child_count():
    events = observed(CASES[0])
    del events[-2]["children"]
    assert "Dish: invalid child count for UI check" in reject(events)
    del events[0]["plan"]["schema"]
    assert "Dish: invalid child count for UI check" in reject(events)
    events[-2]["children"] = 0
    assert evaluate_attempt(events, events[-1])["assurance"] == "verified"
    nested_action(events, 2)
    assert "Dish: nested step inside UI check" in reject(events)


@pytest.mark.parametrize("outcome", ["failed", "inconclusive"])
def test_nested_action_cannot_turn_a_bad_observation_into_a_product_violation(outcome):
    events = observed(CASES[0])
    events[2].update(outcome=outcome, actual={"error": "private"})
    events[-2]["operation"]["dispatch"] = "raised"
    events[-2]["status"] = "fail"
    events[-1]["status"] = "failed"
    expected = "violated" if outcome == "failed" else "inconclusive"
    assert evaluate_attempt(events, events[-1])["assurance"] == expected
    nested_action(events, 2)
    assert "Dish: nested step inside UI check" in reject(events)


@pytest.mark.parametrize("position", [1, 4])
def test_an_adjacent_click_is_outside_the_bound_check(position):
    events = observed(CASES[0])
    nested_action(events, position)
    assert set(ui_steps(events)) == {"Dish"}
    assert evaluate_attempt(events, events[-1])["assurance"] == "verified"


def test_nested_action_does_not_hide_an_api_write_in_an_empty_child():
    events = observed(CASES[0])
    nested_action(events, 3)
    events.insert(4, dict(kind="api.request", method="POST"))
    reasons = reject(events)
    assert "unexpected test API request during UI check: Dish" in reasons
    assert "Dish: nested step inside UI check" in reasons


@pytest.mark.parametrize("position", [1, 2])
def test_interleaved_worker_action_is_not_a_child_of_this_attempt(position):
    main = _ui(False)
    other = _ui(False)
    nested_action(other, 1)
    other.insert(
        position,
        dict(
            other[-1],
            v="testence/2",
            run="r-proof",
            kind="api.request",
            method="POST",
            url="/api/other",
            status=201,
            duration_ms=1.0,
        ),
    )
    for seq, event in enumerate(other, 1):
        event.update(
            worker="gw1",
            proof_id="other",
            variant_id="other",
            attempt_id="attempt-gw1-2",
            test="test_other",
            project_id="shop",
            case_id="checkout",
            run_id="r-proof",
            event_id=f"gw1:{seq}",
            seq=seq,
        )
    run = LoadedRun.from_events(main[:2] + other + main[2:])
    assert sorted((test.variant_id, test.assurance) for test in run.tests) == [
        ("default", "verified"),
        ("other", "verified" if position == 1 else "unverified"),
    ]
    if position == 2:
        other_test = next(t for t in run.tests if t.variant_id == "other")
        assert "unexpected test API request during UI action: click" in other_test.assurance_reasons
