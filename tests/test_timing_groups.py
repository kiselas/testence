"""A failed atomic check contributes one leaf cost irrespective of field count."""

import json
from itertools import chain
from pathlib import Path
from unittest.mock import patch

import pytest

from testence import timing
from testence.together import expected_ui, observed_ui


def attempt(reason="mismatch", ms=30, seq=9, worker="controller"):
    common = dict(worker=worker, test="private", proof_id=f"proof-{seq}", attempt_id=str(seq))
    op = dict(
        method="expect_together",
        together="private-group",
        browser_context="private-context",
        producer="testence.dsl.steps.Actions.expect_together",
        engine_type="private-engine",
    )
    fields = []
    assertions = []
    for aid, target in (("count", ".row"), ("name", ".row h2"), ("heading", "main h1")):
        method = "expect_count" if aid == "count" else "expect_text"
        value = "1" if aid == "count" else "private-label"
        address = f"css='{target}'"
        expected = expected_ui("private-group", method, address, value)
        fields.append(
            dict(
                id=aid,
                claim_id="claim",
                oracle="ui",
                required=True,
                expected=value,
                simultaneous=dict(together="private-group", target=address, check=method),
            )
        )
        error = reason if aid != "heading" or reason == "unavailable" else None
        assertions.append(
            dict(
                kind="assertion",
                step="s2",
                oracle_kind="ui",
                claim_id="claim",
                assertion_id=aid,
                source="private-source",
                expected=expected,
                actual=observed_ui(expected, error),
                outcome="inconclusive"
                if error == "unavailable"
                else "failed"
                if error
                else "passed",
                **common,
            )
        )
    return [
        dict(kind="test.start", assertions=fields, **common),
        dict(
            kind="step.start",
            weakenings=[],
            step="s2",
            target="css='html'",
            operation=dict(**op, dispatch="not_called"),
            **common,
        ),
        *assertions,
        dict(
            kind="step.end",
            weakenings=[],
            step="s2",
            seq=seq,
            status="fail",
            children=0,
            error="private-error",
            operation=dict(**op, dispatch="raised" if reason == "unavailable" else "returned"),
            duration_ms=ms,
            **common,
        ),
        dict(kind="test.end", status="failed", **common),
    ]


def report(events, *, workers=("controller",), limit=5, damaged=False):
    begins = [dict(kind="run.start", worker=w, run_id="run") for w in workers]
    ends = [
        dict(kind="run.end", worker=w, duration_ms=400, integrity_errors=damaged) for w in workers
    ]
    return timing._from_reconciled(
        Path("run"), [*begins, *events, ends[0]], ends, profile_limit=limit
    )


def test_all_groups_contribute_once_even_outside_top_with_stable_ties():
    data = report(
        attempt(ms=10) + attempt("ambiguous", 30, 20) + attempt("unavailable", 30, 30), limit=1
    )
    groups = data["failed_groups"]
    assert groups["n"] == 3 and groups["self_ms"] == 70 and groups["omitted"] == 0
    assert groups["rows"] == [
        dict(step="s2", worker="controller", seq=20, fields=3, self_ms=30, reason="ambiguous")
    ]
    assert groups["by_reason"] == {
        "mismatch": {"n": 1, "self_ms": 10},
        "ambiguous": {"n": 1, "self_ms": 30},
        "unavailable": {"n": 1, "self_ms": 30},
    }
    assert "private" not in json.dumps(groups)
    assert "s2  step.end controller seq=20" in timing.render(data)
    assert "unavailable x1  30.0 ms" in timing.render(data, top=1)
    assert "unavailable x1  30.0 ms" in timing.render(data)


def test_interleaved_workers_are_separate_and_comparison_keeps_both():
    mixed = list(
        chain.from_iterable(
            zip(attempt(worker="gw0"), attempt("unavailable", 40, worker="gw1"), strict=True)
        )
    )
    before = report(mixed, workers=("controller", "gw0", "gw1"))
    after = report(attempt(ms=20))
    doc = timing.compare(before, after)
    assert [r["worker"] for r in doc["before"]["failed_groups"]["rows"]] == ["gw1", "gw0"]
    assert doc["after"]["failed_groups"]["self_ms"] == 20
    text = timing.render(doc, top=1)
    assert "before failed expect_together x2" in text and "after failed expect_together x1" in text
    assert "step.end gw1 seq=9" in text and "step.end gw0" not in text


@pytest.mark.parametrize(
    "damage",
    [
        "parent",
        "omit",
        "write",
        "extra",
        "overflow",
        "count",
        "attempt",
        "variant",
        "source",
        "context",
        "dispatch",
        "foreign",
        "id",
        "group",
    ],
)
def test_claims_with_missing_or_conflicting_evidence_are_omitted(damage):
    events = attempt()
    start, opening, count, name, heading, end, _ = events
    if damage == "parent":
        opening["target"] = "css='body'"
    if damage == "omit":
        events.remove(name)
    if damage == "write":
        events.insert(3, dict(kind="api.request", worker="controller", method="POST"))
    if damage == "extra":
        events.insert(3, name.copy())
    if damage == "overflow":
        events[3:3] = [name.copy() for _ in range(6)]
    if damage == "count":
        name.update(actual=observed_ui(name["expected"], None), outcome="passed")
    if damage == "attempt":
        start["proof_id"] = events[-1]["proof_id"] = "other"
    if damage == "variant":
        name["variant_id"] = "other"
    if damage == "source":
        heading.pop("source")
    if damage == "context":
        end["operation"]["browser_context"] = "another"
    if damage == "dispatch":
        end["operation"]["dispatch"] = "raised"
    if damage == "foreign":
        count["proof_id"] = "other"
    if damage == "id":
        for event in events[1:-1]:
            event["step"] = "private-step"
    if damage == "group":
        opening["operation"]["together"] = "another"
    groups = report(events)["failed_groups"]
    assert groups["n"] == 0 and groups["self_ms"] == 0 and groups["omitted"] == 1
    assert groups["rows"] == [] and "private" not in json.dumps(groups)


@pytest.mark.parametrize(
    "damage",
    [
        "duplicate",
        "missing",
        "bool",
        "reverse",
        "open",
        "different_end",
        "no_start",
        "nested",
        "incomplete",
        "shard",
        "worker",
        "late",
        "negative",
    ],
)
def test_damaged_boundaries_withhold_totals(damage):
    events = attempt()
    end = events[-2]
    if damage == "duplicate":
        events += attempt()
    if damage == "reverse":
        events += attempt(seq=8)
    if damage == "missing":
        end.pop("seq")
    if damage == "bool":
        end["seq"] = True
    if damage == "open":
        events.pop()
    if damage == "different_end":
        events[-1]["attempt_id"] = "different"
    if damage == "no_start":
        events.pop(0)
    if damage == "nested":
        end["children"] = 1
    if damage == "incomplete":
        events.append({"kind": "ledger.damage"})
    if damage == "worker":
        events = attempt(worker="gw0")
    if damage == "late":
        events.insert(1, events[0].copy())
    if damage == "negative":
        end["duration_ms"] = -1
    doc = report(events, damaged=damage == "shard")
    assert doc["failed_groups"] is None
    assert "timing unavailable" in timing.render(doc)


def test_ordinary_runs_do_not_start_another_pass():
    events = attempt()
    events[-2]["operation"]["method"] = "different"
    with patch.object(timing, "failed_groups", side_effect=AssertionError):
        doc = report(events)
    assert "failed_groups" not in doc
    assert "failed expect_together" not in timing.render(doc)
