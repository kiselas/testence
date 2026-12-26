"""Attempt-wide membership must not weaken the local UI check boundary."""

import pytest

from testence import assurance
from tests.test_assurance import _assertion, _events


@pytest.mark.parametrize("outcome", ["passed", "failed"])
@pytest.mark.parametrize("parameters", [None, [], {"n": 1}, {"n": True}, {"n": {}}, {1: "x"}])
def test_malformed_parameters_cannot_establish_a_verdict(parameters, outcome):
    events = _events(_assertion(outcome))
    for event in events:
        event["parameters"] = parameters
    result = assurance.evaluate_attempt(events, events[-1])
    assert result["assurance"] == "unverified"
    assert result["observed_required_assertions"] == 0
    assert "invalid attempt parameters" in result["assurance_reasons"]


@pytest.mark.parametrize("field", ["parameters", "worker", "attempt"])
def test_legacy_omission_is_distinct_from_an_explicit_null(field):
    events = _events(_assertion())
    for event in events:
        event.pop(field, None)
    assert assurance.evaluate_attempt(events, events[-1])["assurance"] == "verified"
    events[1][field] = None
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "unverified"
    assert state["observed_required_assertions"] == 0


def _ui(group):
    target = "css=':root'" if group else "testid='dish'"
    method = "expect_together" if group else "expect_visible"
    op = dict(
        method=method,
        producer=f"testence.dsl.steps.Actions.{method}",
        engine_type="playwright",
        browser_context="ctx",
    )
    specs, checks = [], []
    for name in ("Shop", "Dish") if group else ("Dish",):
        spec = dict(id=name, claim_id="menu", oracle="ui", required=True)
        expected = {"target": target}
        actual = {"target": target, "visible": True}
        if group:
            op["together"] = "page"
            heading = f"role='heading' name={name!r}"
            rule = dict(together="page", target=heading, check="expect_text")
            spec.update(expected=name, simultaneous=rule)
            expected = dict(rule, text=name, exact=True, unique=True)
            actual = dict(target=heading, matched=True, unique=True)
        specs.append(spec)
        checks.append(
            dict(
                _assertion(),
                assertion_id=name,
                claim_id="menu",
                oracle_kind="ui",
                step="s1",
                expected=expected,
                actual=actual,
            )
        )
    start, *observations, end = _events(*checks, inventory=specs)
    begin = dict(
        end, kind="step.start", step="s1", target=target, operation=dict(op, dispatch="not_called")
    )
    finish = dict(
        end,
        kind="step.end",
        step="s1",
        children=0,
        status="ok",
        operation=dict(op, dispatch="returned"),
    )
    events = [start, begin, *observations, finish, end]
    for seq, event in enumerate(events, 1):
        event.update(seq=seq, event_id=f"controller:{seq}", parameters={"dish": "c" * 64})
        for key in ("test_digest", "plan_digest", "policy_digest"):
            event[key] = start[key]
    return events


@pytest.mark.parametrize("group", [False, True])
def test_index_compares_each_event_once_but_still_checks_step(group, monkeypatch):
    events = _ui(group)
    calls = []
    original = assurance.attempt_scope

    def counted(event):
        calls.append(event["seq"])
        return original(event)

    monkeypatch.setattr(assurance, "attempt_scope", counted)
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "verified"
    assert state["observed_required_assertions"] == (2 if group else 1)
    assert calls == list(range(1, len(events) + 1))
    assert set(assurance.ui_steps(events)) == ({"Shop", "Dish"} if group else {"Dish"})
    events[-3]["step"] = "s2"
    assert not assurance.ui_steps(events)
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "unverified"
    assert state["observed_required_assertions"] == 0


@pytest.mark.parametrize("group", [False, True])
@pytest.mark.parametrize("index", [1, -3, -2])
@pytest.mark.parametrize(
    "field", ["variant_id", "worker", "proof_id", "policy_digest", "parameters"]
)
def test_foreign_check_edge_forces_local_comparison(group, index, field):
    events = _ui(group)
    events[index][field] = {"dish": "f" * 64} if field == "parameters" else "other"
    assert not assurance.ui_steps(events)
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "unverified"
    assert "evidence belongs to a different attempt" in state["assurance_reasons"]
    assert state["observed_required_assertions"] == 0


@pytest.mark.parametrize("group", [False, True])
def test_json_number_cannot_impersonate_boolean(group):
    events = _ui(group)
    for event in events:
        event["parameters"] = {"dish": 1}
    events[-3]["parameters"] = {"dish": True}
    assert not assurance.ui_steps(events[1:] if not group else events)
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "unverified"
    assert state["observed_required_assertions"] == 0


@pytest.mark.parametrize("group", [False, True])
@pytest.mark.parametrize("field", ["worker", "run_id", "variant_id", "attempt"])
@pytest.mark.parametrize("alias", [True, 1.0])
def test_numeric_identity_aliases_cannot_bind_ui_proof(group, field, alias):
    events = _ui(group)
    for event in events:
        event[field] = 1
    events[-3][field] = alias
    assert not assurance.ui_steps(events)
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "unverified"
    assert state["observed_required_assertions"] == 0


@pytest.mark.parametrize("value", [1, "attempt-1"])
def test_legacy_attempt_labels_remain_usable(value):
    events = _ui(False)
    for event in events:
        event["attempt"] = value
    assert assurance.evaluate_attempt(events, dict(events[-1]))["assurance"] == "verified"
    assert set(assurance.ui_steps(events)) == {"Dish"}
    other = dict(events[-1], attempt=True)
    state = assurance.evaluate_attempt(events, other)
    assert state["assurance"] == "unverified"
    assert "different terminal event" in state["assurance_reasons"]


@pytest.mark.parametrize("group", [False, True])
def test_step_number_and_flag_cannot_bind_ui_proof(group):
    events = _ui(group)
    for event in events[1:-1]:
        event["step"] = 1
    events[-3]["step"] = True
    assert not assurance.ui_steps(events)
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "unverified"
    assert state["observed_required_assertions"] == 0


@pytest.mark.parametrize("group", [False, True])
def test_in_window_write_after_observation_is_still_disqualifying(group):
    events = _ui(group)
    events.insert(-2, dict(kind="api.request", method="GET"))
    assert assurance.evaluate_attempt(events, events[-1])["assurance"] == "verified"
    events[-3]["method"] = "POST"
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "unverified"
    assert state["observed_required_assertions"] == 0
    assert any("unexpected test API request" in reason for reason in state["assurance_reasons"])
