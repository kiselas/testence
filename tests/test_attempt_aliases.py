"""An interleaved short name must not transfer a step or an outcome between workers."""

import pytest

from testence.export import LoadedRun
from testence.identity import adapt_event
from tests.test_reconcile_variants import attempt, case, collection, project

NAME = "test_form"
A = case("a", "alpha.py::test_form[a]")
B = case("b", "beta.py::test_form[b]")


def pair(row, worker):
    first, last = attempt(row, worker, 1)
    first["test"] = last["test"] = NAME
    last.pop("nodeid")
    return first, last


def test_short_names_resolve_from_attempt_across_workers():
    start_a, end_a = pair(A, "gw0")
    start_b, end_b = pair(B, "gw1")
    step = {**end_a, "step": "s1"}
    events = project(
        collection(A, B),
        start_a,
        start_b,
        dict(step, kind="step.start", intent="save"),
        dict(step, kind="step.end", status="ok"),
        end_a,
        end_b,
    )
    assert [(e["variant_id"], e["nodeid"]) for e in events if e.get("test") == NAME] == [
        ("a", A["nodeid"]),
        ("b", B["nodeid"]),
        ("a", A["nodeid"]),
        ("a", A["nodeid"]),
        ("a", A["nodeid"]),
        ("b", B["nodeid"]),
    ]
    assert not events[-1].get("integrity_errors") and events[-1]["passed"] == 2
    run = LoadedRun.from_events(events)
    assert [(t.variant_id, t.nodeid, len(t.steps)) for t in run.tests] == [
        ("a", A["nodeid"], 1),
        ("b", B["nodeid"], 0),
    ]


def test_explicit_mismatched_terminal_still_fails_inventory():
    first, last = pair(A, "gw0")
    events = project(collection(A), first, dict(last, nodeid=B["nodeid"]))
    assert any(e.get("status") == "not_run" and e["nodeid"] == A["nodeid"] for e in events)
    assert "unpaired_attempt" in {e["code"] for e in events[-1]["integrity_errors"]}


def test_unknown_coordinates_cannot_borrow_a_matching_name():
    first, last = pair(A, "gw0")
    foreign = dict(last, kind="note", attempt_id="other", proof_id="unrelated")
    events = project(collection(A), first, foreign, last)
    (note,) = [e for e in events if e["kind"] == "note"]
    assert "nodeid" not in note


def test_export_does_not_restore_rejected_alias_for_an_unbound_step():
    first, last = pair(A, "gw0")
    extra = dict(test=NAME, worker="gw9", step="other")
    events = project(
        collection(A),
        first,
        dict(extra, kind="step.start"),
        dict(extra, kind="step.end", status="ok"),
        last,
    )
    run = LoadedRun.from_events(events)
    assert [(t.nodeid, [s.step for s in t.steps]) for t in run.tests] == [
        (A["nodeid"], []),
        (NAME, ["other"]),
    ]


@pytest.mark.parametrize("imported", [True, False])
def test_legacy_marker_does_not_replace_complete_nonlegacy_identity(imported):
    start_a, end_a = pair(A, "gw0")
    start_b, end_b = pair(B, "gw1")
    note = dict(end_a, kind="note")
    if imported:
        note["source_schema"] = "testence/1"
    events = project(collection(A, B), start_a, start_b, note, end_a, end_b)
    (found,) = [e for e in events if e["kind"] == "note"]
    assert (found["nodeid"], found["variant_id"], found["proof_id"]) == (
        A["nodeid"],
        "a",
        start_a["proof_id"],
    )


@pytest.mark.parametrize("worker", ["gw0", "gw1", None, "gw9"])
def test_imported_name_must_have_one_owner(worker):
    start_a, end_a = pair(A, "gw0")
    start_b, end_b = pair(B, "gw1")
    raw = dict(v="testence/1", run="trial", test=NAME, step="old")
    if worker:
        raw["worker"] = worker
    events = project(
        collection(A, B),
        start_a,
        start_b,
        adapt_event(dict(raw, kind="step.start", seq=4)),
        adapt_event(dict(raw, kind="step.end", seq=5, status="ok")),
        end_a,
        end_b,
    )
    steps = [e for e in events if e.get("step") == "old"]
    assert len(steps) == 2
    if worker in ("gw0", "gw1"):
        expected = start_a if worker == "gw0" else start_b
        assert not events[-1].get("integrity_errors")
        for field in ("nodeid", "variant_id", "attempt_id", "proof_id"):
            assert all(e[field] == expected[field] for e in steps)
    else:
        assert all(e["project_id"] == "legacy" and e["proof_id"] == "unknown" for e in steps)
        assert events[-1]["run_status"] == "incomplete"
        assert {e["code"] for e in events[-1]["integrity_errors"]} == {"ambiguous_alias"}
    run = LoadedRun.from_events(events)
    assert {t.variant_id: len(t.steps) for t in run.tests if t.project_id == "shop"} == {
        "a": int(worker == "gw0"),
        "b": int(worker == "gw1"),
    }
