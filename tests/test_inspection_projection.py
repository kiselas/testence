"""Inspection consumes the complete evidence without a second export tree."""

from copy import deepcopy
from unittest.mock import patch

import pytest

from testence import application
from testence.controls import evaluate_negative_proof
from testence.export import _model
from testence.export._model import LoadedRun
from tests.test_combined_comparison import bound
from tests.test_comparison import replay
from tests.test_export_projection import row


def compact(events):
    return LoadedRun._from_reconciled(events, "", for_inspection=True)


@pytest.mark.parametrize("timed", [False, True])
@pytest.mark.parametrize("mode", [None, "load", "each"])
def test_profile_and_violations_survive_without_an_export_tree(tmp_path, timed, mode):
    root = bound(
        tmp_path,
        "cases",
        [
            ("red", dict(mutation="earlier", failed=("screen",))),
            ("green", dict(failed=())),
        ],
        mode=mode,
    )
    original = LoadedRun._from_reconciled
    with patch.object(
        LoadedRun, "_from_reconciled", side_effect=lambda events, root, **kw: original(events, root)
    ):
        expected, events = application._inspect_snapshot(root, include_timing=timed)
    with patch.object(_model, "Step", side_effect=AssertionError("allocated export step")):
        actual, retained = application._inspect_snapshot(root, include_timing=timed)
    assert actual == expected and retained == events
    assert any(e["kind"] == "step.end" and e["status"] == "fail" for e in events)
    assert any(test.steps for test in LoadedRun.from_directory(root).tests)


@pytest.mark.parametrize("workers", [True, False])
@pytest.mark.parametrize("failed", [(), ("record",), ("screen",)])
def test_negative_proof_is_still_derived_from_bound_assertions(tmp_path, workers, failed):
    root = replay(
        tmp_path,
        "negative",
        [("blue", dict(failed=failed)), ("red", dict(failed=()))],
        workers=workers,
        control=dict(name="drop", description="Lose saved item", claims=["save", "missing"]),
    )
    full = LoadedRun.from_directory(root)
    claims = evaluate_negative_proof(full, [full])["claims"]
    report = application.inspect_run(root, include_timing=True)
    assert report["negative_proof"] == {"save": claims["save"]["outcome"], "missing": "not_run"}
    assert report["tests"] == len(full.tests) == 2


def test_export_retains_all_details_and_inspection_retains_all_events():
    events = [
        row(kind="test.start"),
        row(kind="test.phase", phase="setup", status="passed", duration_ms=1),
        row(kind="step.start", step="s1", intent="save"),
        row(kind="api.request", url="https://service.test/item", method="GET", status=200),
        row(kind="step.end", step="s1", status="fail", duration_ms=2),
        row(kind="attachment", path="proof.txt"),
        row(kind="oracle", name="stored", proof_id="before", parameters={"revision": 1}),
        row(kind="pack", dir="first"),
        row(kind="test.end", status="failed", rerun=True),
        row(kind="test.start", attempt_id="gw0-2"),
        row(kind="pack", attempt_id="gw0-2", dir="final"),
        row(kind="test.end", attempt_id="gw0-2", flaky=True, status="passed", assurance="verified"),
    ]
    baseline = deepcopy(events)
    with (
        patch.object(_model, "Step", side_effect=AssertionError("step")),
        patch.object(_model, "FixturePhase", side_effect=AssertionError("fixture")),
    ):
        result = compact(events)
    (test,) = result.tests
    (prior,) = test.reruns
    assert result.events is events and events == baseline
    assert test.flaky and test.assurance == "verified" and test.pack_dir == "final"
    assert prior.proof_id == "before" and prior.parameters == {"revision": "1"}
    assert prior.status == "failed" and prior.pack_dir == "first"
    assert not (prior.steps or prior.oracles or prior.fixtures or prior.attachments)
    (exported,) = LoadedRun._from_reconciled(events, "").tests
    (first,) = exported.reruns
    http = first.steps[0].substeps[0].http
    assert first.steps[0].failed and http is not None and http["status"] == 200
    assert first.oracles[0]["name"] == "stored" and first.fixtures[0].name == "pytest setup"
    assert first.attachments == [{"path": "proof.txt"}]


@pytest.mark.parametrize(
    "kind", ["step.start", "step.end", "api.request", "attachment", "oracle", "test.phase"]
)
def test_incomplete_attempts_only_seen_in_a_detail_are_retained(kind):
    events = [row(kind=kind, proof_id="one"), row(kind=kind, proof_id="two", variant_id="other")]
    assert [(t.variant_id, t.proof_id, t.status) for t in compact(events).tests] == [
        ("desktop", "one", "not_run"),
        ("other", "two", "not_run"),
    ]


@pytest.mark.parametrize(
    "fields",
    [
        dict(kind="step.end", duration_ms="unknown"),
        dict(kind="step.end", ts=123),
        dict(kind="step.start", ts=123),
        dict(kind="test.phase", phase="setup", duration_ms="unknown"),
        dict(kind="api.request", url="http://["),
        dict(kind="api.request", duration_ms="broken"),
        dict(kind="api.request", ts="2026-01-01T10:00:00Z", duration_ms="nan"),
    ],
)
def test_bad_conversions_cannot_disappear_in_inspection(fields):
    events = [row(**fields)]
    with pytest.raises((ValueError, TypeError, AttributeError)) as prior:
        LoadedRun._from_reconciled(events, "")
    with pytest.raises(type(prior.value)):
        compact(events)
