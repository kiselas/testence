"""An observed ID is not sufficient to satisfy a required assertion."""

import pytest

from testence.assurance import evaluate_attempt
from tests.test_assurance import _assertion, _events


def _spec(name, **changes):
    return {"id": name, "oracle": "api", "claim_id": "checkout.persisted", **changes}


def _row(name, outcome="passed", **changes):
    return {**_assertion(outcome), "assertion_id": name, **changes}


@pytest.mark.parametrize(
    ("required", "optional", "decision", "count"),
    [
        ("passed", "passed", "verified", 1),
        ("passed", "inconclusive", "inconclusive", 1),
        ("passed", "failed", "violated", 1),
        ("failed", "inconclusive", "violated", 0),
        ("inconclusive", "failed", "violated", 0),
    ],
)
def test_optional_result_affects_verdict_but_never_the_denominator(
    required, optional, decision, count
):
    events = _events(
        _row("a", required),
        _row("b", optional),
        inventory=[_spec("a"), _spec("b", required=False)],
    )
    result = evaluate_attempt([{"kind": "log"}, *events], events[-1])
    assert result["assurance"] == decision
    assert result["observed_required_assertions"] == count
    assert result["required_assertions"] == 1


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("field", ["claim_id", "oracle_kind"])
def test_any_mismatching_duplicate_is_reported_in_order(reverse, field):
    other = {field: "custom"}
    rows = [
        _row("z"),
        _row("z", "failed", **other),
        _row("a", **other),
        _row("a"),
        _row("ok"),
        _row("extra-z"),
        _row("extra-a"),
        _row("extra-z"),
    ]
    if reverse:
        rows.reverse()
    events = _events(*rows, inventory=[_spec(x) for x in ("z", "y", "ok", "b", "a")])
    result = evaluate_attempt(events, events[-1])
    assert result == {
        "assurance": "unverified",
        "assurance_reasons": [
            "missing required assertions: b, y",
            "duplicate assertions: a, extra-z, z",
            "unknown assertions: extra-a, extra-z",
            "assertion binding mismatch: a, z",
            "duplicate or missing assertion ID",
        ],
        "observed_required_assertions": 1,
        "required_assertions": 5,
        "weakenings": [],
    }


def test_optional_ui_still_needs_its_own_step_and_api_cannot_satisfy_ui():
    events = _events(
        _row("total"),
        _row("summary", oracle_kind="ui"),
        _row("receipt"),
        inventory=[
            _spec("total", oracle="ui"),
            _spec("summary", oracle="ui", required=False),
            _spec("receipt"),
        ],
    )
    for event in events[1:]:
        for key in ("test_digest", "plan_digest", "policy_digest"):
            event[key] = events[0][key]
    result = evaluate_attempt(events, events[-1])
    assert result["assurance"] == "unverified"
    assert result["assurance_reasons"] == [
        "assertion binding mismatch: total",
        "missing bound UI check step: summary, total",
    ]
    assert result["observed_required_assertions"] == 1
    assert result["required_assertions"] == 2


def test_large_rejected_inventory_keeps_only_the_independent_match():
    names = [f"check-{i:04d}" for i in range(1000)]
    rows = [_row(key, claim_id="another") for key in reversed(names)]
    events = _events(*rows, _row("ok"), inventory=[_spec(key) for key in [*names, "ok"]])
    result = evaluate_attempt(events, events[-1])
    assert result["assurance"] == "unverified"
    assert result["assurance_reasons"] == ["assertion binding mismatch: " + ", ".join(names)]
    assert result["observed_required_assertions"] == 1
    assert result["required_assertions"] == 1001
