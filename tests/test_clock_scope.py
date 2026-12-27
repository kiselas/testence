"""Clock dispatches must retain the exact attempt across calls and engines."""

import pytest

from testence.assurance import clock_steps


def _pair(step, context, **scope):
    operation = {
        "producer": "testence.dsl.steps.Clock.resume",
        "method": "clock_resume",
        "engine_type": "ClockEngine",
        "browser_context": context,
    }
    return [
        dict(scope, kind="step.start", step=step, operation=dict(operation, dispatch="not_called")),
        dict(
            scope,
            kind="step.end",
            step=step,
            operation=dict(operation, dispatch="returned"),
            status="ok",
        ),
    ]


@pytest.mark.parametrize("scope", [{}, {"attempt": 1}, {"attempt": "1", "parameters": {"x": "1"}}])
def test_same_attempt_can_use_two_clock_contexts(scope):
    events = _pair("s1", "staff", **scope) + _pair("s2", "guest", **scope)
    assert clock_steps(events) == [events[0], events[2]]


@pytest.mark.parametrize("boundary", ["completion", "next-call"])
@pytest.mark.parametrize(
    ("initial", "replacement"),
    [
        ({"attempt": 1}, {"attempt": True}),
        ({"attempt": 1}, {"attempt": 1.0}),
        ({"attempt": 1}, {"attempt": "1"}),
        ({}, {"attempt": None}),
        ({}, {"worker": None}),
        ({}, {"parameters": None}),
        ({}, {"proof_id": None}),
        ({"parameters": {"n": "1"}}, {"parameters": {"n": "2"}}),
    ],
)
def test_clock_scope_must_match_at_every_boundary(boundary, initial, replacement):
    events = _pair("s1", "staff", **initial)
    if boundary == "completion":
        events[-1].update(replacement)
        reason = "matching identity"
    else:
        events.extend(_pair("s2", "guest", **replacement))
        reason = "Mixed clock attempts"
    with pytest.raises(ValueError, match=reason):
        clock_steps(events)


@pytest.mark.parametrize(
    "scope",
    [
        {"attempt": True},
        {"attempt": 1.0},
        {"attempt": None},
        {"worker": 1},
        {"variant_id": False},
        {"parameters": None},
        {"parameters": {"n": 1}},
        {"parameters": {"n": True}},
        {"parameters": {1: "x"}},
    ],
)
def test_identical_malformed_clock_anchors_are_rejected(scope):
    with pytest.raises(ValueError, match="invalid attempt"):
        clock_steps(_pair("s1", "guest", **scope))


def test_clock_step_id_is_still_checked_separately():
    events = _pair("s1", "guest", attempt=1)
    events[-1]["step"] = "s2"
    with pytest.raises(ValueError, match="matching identity"):
        clock_steps(events)
