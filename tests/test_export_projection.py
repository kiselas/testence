"""An export projection is local to one complete normalized attempt identity."""

from unittest.mock import Mock

import pytest

from testence.export import _model
from testence.export._model import LoadedRun

COORDS = ("project_id", "case_id", "variant_id", "attempt_id")


def row(**overrides):
    data = dict(
        project_id="shop",
        case_id="save",
        variant_id="desktop",
        attempt_id="gw0-1",
        worker="gw0",
        test="same",
        nodeid="ui::same",
    )
    return {**data, **overrides}


def project(events):
    return LoadedRun._from_reconciled(events, "").tests


@pytest.mark.parametrize("key", COORDS)
def test_one_changed_coordinate_is_a_different_projection(key):
    a = row()
    b = {**a, key: "elsewhere"}
    first, second = project(
        [
            dict(a, kind="step.start", step="s1", intent="one"),
            dict(b, kind="step.start", step="s1", intent="two"),
            dict(b, kind="step.end", step="s1", status="fail"),
            dict(a, kind="step.end", step="s1", status="ok"),
            dict(a, kind="pack", dir="first"),
            dict(b, kind="pack", dir="second"),
        ]
    )
    assert [(t.steps[0].intent, t.steps[0].status, t.pack_dir) for t in (first, second)] == [
        ("one", "ok", "first"),
        ("two", "fail", "second"),
    ]
    assert getattr(first, key) == a[key] and getattr(second, key) == b[key]


@pytest.mark.parametrize("key", COORDS)
@pytest.mark.parametrize("missing", [None, "", False])
def test_incomplete_coordinates_cannot_borrow_a_previous_attempt(key, missing):
    a = row(kind="pack", dir="bound")
    b = {**a, key: missing, "dir": "unbound"}
    first, second = project([a, b, dict(a, kind="note")])
    assert first.pack_dir == "bound" and second.pack_dir == "unbound"
    assert getattr(second, key) == ("default" if key == "variant_id" else "")


def test_partial_metadata_cannot_prime_a_full_attempt():
    a = row(kind="pack", dir="legacy")
    left = {k: v for k, v in a.items() if k != "case_id"}
    right = {k: v for k, v in a.items() if k != "variant_id"}
    legacy, full = project([left, right, dict(a, dir="bound")])
    assert legacy.pack_dir == "legacy" and full.pack_dir == "bound"
    assert legacy.case_id == full.case_id and legacy.variant_id == full.variant_id


def test_every_hit_still_updates_proof_and_parameters():
    a = row(kind="note", proof_id="before", parameters={"mode": "compact"})
    (test,) = project([a, dict(a, proof_id="after", parameters={})])
    assert test.proof_id == "after" and test.parameters == {}
    (fresh,) = project([a])
    assert fresh.proof_id == "before" and fresh.parameters == {"mode": "compact"}


@pytest.mark.parametrize("worker", [None, [], {}, 17, "gw0"])
def test_noncanonical_worker_or_separate_string_uses_normal_lookup(worker):
    a = row(worker=worker, kind="pack", dir="old")
    new = "".join(["desk", "top"])
    assert new == a["variant_id"] and new is not a["variant_id"]
    (test,) = project([a, dict(a, variant_id=new, dir="new")])
    assert test.pack_dir == "new"


def test_interleaving_reuses_four_strings_and_no_attempt_state_between_runs(monkeypatch):
    spy = Mock(wraps=_model.attempt_coordinates)
    monkeypatch.setattr(_model, "attempt_coordinates", spy)
    a = row(kind="note")
    b = row(kind="note", worker="gw1", attempt_id="gw1-1")
    for run in (1, 2):
        first, second = project(
            [a, b, dict(a, kind="pack", dir="one"), dict(b, kind="pack", dir="two")]
        )
        assert first.pack_dir == "one" and second.pack_dir == "two"
        assert spy.call_count == 2 * run


def test_eviction_does_not_create_new_attempts():
    rows = [row(kind="note", worker=f"gw{i}", attempt_id=f"gw{i}-1") for i in range(90)]
    tests = project(
        rows + [dict(event, kind="pack", dir=event["worker"]) for event in reversed(rows)]
    )
    assert [(t.attempt_id, t.pack_dir) for t in tests] == [
        (r["attempt_id"], r["worker"]) for r in rows
    ]
