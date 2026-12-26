"""An xdist controller reports crashes on behalf of individual workers."""

import pytest

from testence.evidence.reconcile import reconcile_events
from testence.export import LoadedRun
from tests.test_each_evidence import each
from tests.test_reconcile_variants import attempt, case, collection, project


def crash(worker, error):
    return dict(kind="worker.crash", worker="controller", crashed_worker=worker, error=error)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("mode", ["load", "each"])
def test_crash_reasons_stay_with_their_own_open_attempt(mode, reverse, tmp_path):
    row = case("masked")
    workers = ["gw0", "gw1", "gw2", "gw3"]
    inventories = (
        [each(w, row, workers=4) for w in workers]
        if mode == "each"
        else [collection(row, row, row, row)]
    )
    shards = [
        [*attempt(row, "gw0", 1, repeat=True), attempt(row, "gw0", 2)[0]],
        attempt(row, "gw1", 1),
        [attempt(row, "gw2", 1)[0]],
        [attempt(row, "gw3", 1)[0]],
        [crash("gw2", "second crash"), crash("gw0", "first crash"), crash(None, "unknown")],
    ]
    if reverse:
        shards.reverse()
    result = project(*inventories, *(e for shard in shards for e in shard))
    assert reconcile_events(result) == result
    for events in (result, LoadedRun.from_events(result, tmp_path).events):
        final = events[-1]
        assert final["run_status"] == "incomplete"
        assert [e["code"] for e in final["integrity_errors"]] == ["incomplete_retry"]
        assert (final["passed"], final["reruns"], final["aborted"], final["not_run"]) == (
            1,
            1,
            3,
            0,
        )
        assert [e["error"] for e in events if e["kind"] == "worker.crash"] == [
            "second crash",
            "first crash",
            "unknown",
        ]
        assert {
            (e["worker"], e["attempt_id"]): e["error"]
            for e in events
            if e.get("status") == "aborted"
        } == {
            ("gw0", "attempt-gw0-2"): "first crash",
            ("gw2", "attempt-gw2-1"): "second crash",
            ("gw3", "attempt-gw3-1"): "test started but no terminal event was recorded",
        }


def test_multiple_reports_preserve_order_only_for_the_identified_worker():
    events = project(
        attempt(case("a"), "gw0", 1)[0],
        crash("gw0", "disconnect"),
        crash("gw1", "another worker"),
        crash("gw0", ""),
    )
    (aborted,) = [e for e in events if e.get("status") == "aborted"]
    assert aborted["error"] == "disconnect; worker crashed"
    assert events[-1]["run_status"] == "incomplete"


def test_legacy_and_controller_starts_do_not_inherit_worker_crash():
    events = project(
        dict(kind="test.start", test="legacy"),
        dict(kind="test.start", test="local", worker="controller"),
        dict(kind="test.start", test="bad", worker=123),
        crash("123", "string only"),
        crash("gw0", "not the controller"),
    )
    aborted = [e for e in events if e.get("status") == "aborted"]
    assert [e.get("worker") for e in aborted] == [None, "controller", None]
    assert {e["error"] for e in aborted} == {"test started but no terminal event was recorded"}
    assert events[-1]["run_status"] == "incomplete"


def test_replacement_does_not_inherit_retry_or_crash_in_shared_inventory():
    a, b = case("a"), case("b")
    events = project(
        collection(a, b),
        *attempt(a, "gw0", 1, repeat=True),
        attempt(a, "gw0", 2)[0],
        crash("gw0", "lost worker"),
        collection(a, b, worker="gw2"),
        *attempt(b, "gw2", 1),
    )
    assert events[-1]["not_run"] == 0
    run = LoadedRun.from_events(events)
    assert run.run_status == "incomplete"
    failed, passed = run.tests
    assert (failed.attempt_id, failed.status) == ("attempt-gw0-2", "aborted")
    assert [e.attempt_id for e in failed.reruns] == ["attempt-gw0-1"]
    assert (passed.attempt_id, passed.status) == ("attempt-gw2-1", "passed")
    assert not passed.reruns


def test_mixed_inventory_keeps_legacy_order_and_exact_missing_variant():
    a, b = case("a"), case("b")
    rows = collection(a, b)
    rows.update(selected=5, nodeids=["z", a["nodeid"], "legacy", b["nodeid"], "x"])
    events = project(
        rows,
        dict(kind="test.start", test="legacy"),
        dict(kind="test.end", test="legacy", status="passed"),
        *attempt(a, "gw0", 1),
    )
    assert [(e["nodeid"], e["variant_id"]) for e in events if e.get("status") == "not_run"] == [
        ("z", "default"),
        ("x", "default"),
        (b["nodeid"], "b"),
    ]
    assert events[-1]["run_status"] == "incomplete"
    assert (events[-1]["passed"], events[-1]["not_run"]) == (2, 3)


@pytest.mark.parametrize("status", ["passed", "failed", "broken", "skipped"])
def test_only_nonzero_counts_contribute_to_run_status(status):
    start, end = attempt(case("a"), "gw0", 1)
    final = project(start, dict(end, status=status))[-1]
    assert final[status] == 1
    assert final["run_status"] == ("failed" if status in {"failed", "broken"} else "passed")
