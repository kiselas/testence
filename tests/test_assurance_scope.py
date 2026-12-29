"""Attempt-wide membership must not weaken the local UI check boundary."""

import pytest

from testence import assurance
from testence.evidence.events import Event
from testence.evidence.reader import _event_issues
from testence.export import LoadedRun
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
        spec: dict[str, object] = dict(id=name, claim_id="menu", oracle="ui", required=True)
        expected: dict[str, object] = {"target": target, "visible": True}
        actual = {"target": target, "visible": True}
        if group:
            op["together"] = "page"
            heading = f"role='heading' name={name!r}"
            rule = dict(together="page", target=heading, check="expect_text")
            spec.update(expected=name, simultaneous=rule)
            expected = {**rule, "text": name, "exact": True, "unique": True}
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
        end,
        kind="step.start",
        step="s1",
        target=target,
        weakenings=[],
        operation=dict(op, dispatch="not_called"),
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
    events.insert(-2, dict(events[-1], kind="api.request", method="GET"))
    for seq, event in enumerate(events, 1):
        event.update(seq=seq, event_id=f"controller:{seq}")
    assert assurance.evaluate_attempt(events, events[-1])["assurance"] == "verified"
    events[-3]["method"] = "POST"
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "unverified"
    assert state["observed_required_assertions"] == 0
    assert any("unexpected test API request" in reason for reason in state["assurance_reasons"])


@pytest.mark.parametrize("outcome", ["passed", "failed", "inconclusive"])
@pytest.mark.parametrize(
    "field", ["assertion_id", "claim_id", "oracle_kind", "outcome", "expected", "actual", "source"]
)
def test_missing_field_cannot_support_a_decisive_api_verdict(field, outcome):
    events = _events(_assertion(outcome))
    del events[1][field]
    assert assurance.assertion_errors(events[1]) == [field]
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "unverified"
    assert state["required_assertions"] == 1
    assert state["observed_required_assertions"] == 0
    (test,) = LoadedRun.from_events(events).tests
    assert test.status == "passed" and test.assurance == "unverified"


@pytest.mark.parametrize(
    "field,value",
    [
        ("outcome", ["private"]),
        ("outcome", {"private": True}),
        ("oracle_kind", ["private"]),
        ("oracle_kind", {"private": True}),
        ("assertion_id", ["private"]),
        ("source", {"private": True}),
        ("assertion_id", "  "),
        ("claim_id", "\t"),
        ("source", "\n"),
    ],
)
def test_malformed_assertion_is_rejected_at_each_boundary_without_echoing_values(field, value):
    check = _assertion()
    check[field] = value
    with pytest.raises(ValueError) as error:
        Event(kind="assertion", run="r-proof", payload=check)
    assert str(error.value) == f"invalid assertion event field(s): {field}"
    events = _events(check)
    issues, _ = _event_issues(events)
    assert [(issue.code, issue.detail) for issue in issues] == [
        ("invalid_assertion", f"assertion has invalid field(s): {field}")
    ]
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "unverified" and state["observed_required_assertions"] == 0
    assert "private" not in repr(state)
    if field == "assertion_id":
        events[0]["assertions"] = []
        unbound = assurance.evaluate_attempt(events, events[-1])
        assert unbound["assurance"] == "unverified" and "private" not in repr(unbound)


def test_explicit_null_oracle_values_are_present_and_missing_fields_are_reported_once():
    check = dict(_assertion(), expected=None, actual=None)
    events = _events(check)
    assert not assurance.assertion_errors(check)
    assert assurance.evaluate_attempt(events, events[-1])["assurance"] == "verified"
    assert assurance.assertion_errors({}) == [
        "actual",
        "assertion_id",
        "claim_id",
        "expected",
        "oracle_kind",
        "outcome",
        "source",
    ]


@pytest.mark.parametrize("group,index", [(False, 2), (True, 2), (True, 3)])
@pytest.mark.parametrize("source", ["", " ", None, False])
def test_missing_ui_source_invalidates_all_members_of_the_same_read(group, index, source):
    events = _ui(group)
    events[index]["source"] = source
    assert not assurance.ui_steps(events)
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "unverified"
    assert state["required_assertions"] == (2 if group else 1)
    assert state["observed_required_assertions"] == 0
    assert "invalid assertion event field(s): source" in state["assurance_reasons"]


@pytest.mark.parametrize("count", [False, 0.0, "0", None, 1])
def test_group_requires_a_literal_zero_child_count(count):
    events = _ui(True)
    events[-2]["children"] = count
    assert not assurance.ui_steps(events)
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "unverified" and state["observed_required_assertions"] == 0
    assert "Dish: invalid child count for simultaneous UI check" in state["assurance_reasons"]


@pytest.mark.parametrize("position", [2, 3, 4])
def test_zero_child_count_cannot_hide_a_nested_step_inside_a_group(position):
    events = _ui(True)
    begin = dict(events[1], step="s2")
    finish = dict(events[-2], step="s2")
    for edge in (begin, finish):
        edge.pop("operation")
    events[position:position] = [begin, finish]
    assert events[-2]["children"] == 0
    assert not assurance.ui_steps(events)
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "unverified" and state["observed_required_assertions"] == 0
    assert "Shop: nested step inside simultaneous UI check" in state["assurance_reasons"]

    # A wrapper around a real leaf read is allowed.
    del events[position : position + 2]
    finish["children"] = 1
    events.insert(1, begin)
    events.insert(-1, finish)
    assert set(assurance.ui_steps(events)) == {"Shop", "Dish"}
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "verified" and state["observed_required_assertions"] == 2


@pytest.mark.parametrize("group", [False, True])
@pytest.mark.parametrize(
    "fault,reason",
    [
        ("open", "unclosed UI step"),
        ("orphan", "unexpected UI step end"),
        ("wrong", "mismatched UI step end"),
        ("crossed", "mismatched UI step end"),
        ("duplicate", "invalid or overlapping UI step ID"),
        ("invalid", "invalid or overlapping UI step ID"),
    ],
)
def test_bad_wrapper_cannot_approve_a_completed_leaf_or_discard_independent_api(
    group, fault, reason
):
    events = _ui(group)
    first = dict(events[-1], kind="step.start", step="wrapper")
    last = dict(events[-1], kind="step.end", step="wrapper", children=1, status="ok")
    events.insert(1, first)
    events.insert(-1, last)
    events[0]["assertions"].extend(_events()[0]["assertions"])
    events.insert(-1, dict(events[-1], kind="assertion", **_assertion()))
    assert assurance.evaluate_attempt(events, events[-1])["assurance"] == "verified"
    if fault == "open":
        events.remove(last)
    elif fault == "orphan":
        events.remove(first)
    elif fault == "wrong":
        last["step"] = "private-other"
    elif fault == "crossed":
        events.insert(2, dict(first, step="second"))
        events.insert(-2, dict(last, step="second"))
    elif fault == "duplicate":
        first["step"] = last["step"] = "s1"
    else:
        first["step"] = last["step"] = {"private": True}
    for seq, event in enumerate(events, 1):
        event.update(seq=seq, event_id=f"controller:{seq}")
    assert not assurance.ui_steps(events)
    state = assurance.evaluate_attempt(events, events[-1])
    assert state["assurance"] == "unverified"
    assert state["observed_required_assertions"] == 1
    assert state["required_assertions"] == (3 if group else 2)
    assert f"Dish: {reason}" in state["assurance_reasons"]
    assert "private" not in repr(state)
