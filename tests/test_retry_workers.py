"""Lost ends on one worker must not spend another selection's retry or measured time."""

from itertools import zip_longest

import pytest

from testence import metrics
from testence.evidence.reconcile import reconcile_events
from testence.export import LoadedRun
from tests.test_each_evidence import each
from tests.test_reconcile_variants import attempt, case, project


def test_real_each_worker_crashes_during_retry_without_losing_another_copy(tmp_path):
    from tests.test_reruns import _run

    (tmp_path / "test_crash.py").write_text(
        """
import os
import time
from pathlib import Path

def test_retry(worker_id):
    if worker_id == "gw0":
        if not Path("attempted").exists():
            Path("attempted").touch()
            raise AssertionError("controlled first failure")
        # Allow the peer to run the selected tail before breaking the retry.
        until = time.monotonic() + 20
        while not Path("peer").exists():
            assert time.monotonic() < until
            time.sleep(0.01)
        os._exit(7)

def test_tail(worker_id):
    assert worker_id == "gw1"
    Path("peer").touch()
""",
        encoding="utf-8",
    )
    result, events = _run(
        tmp_path,
        "-p",
        "xdist.plugin",
        "-n2",
        "--dist=each",
        "--max-worker-restart=0",
        "--testence-reruns=1",
    )
    assert result.returncode != 0
    assert [e["crashed_worker"] for e in events if e["kind"] == "worker.crash"] == ["gw0"]
    ends = [
        (e["worker"], e["display_name"], e["status"], bool(e.get("rerun")))
        for e in events
        if e["kind"] == "test.end"
    ]
    assert sorted(ends) == [
        ("gw0", "test_retry", "aborted", False),
        ("gw0", "test_retry", "failed", True),
        ("gw0", "test_tail", "not_run", False),
        ("gw1", "test_retry", "passed", False),
        ("gw1", "test_tail", "passed", False),
    ]
    for final in (events[-1], LoadedRun.from_events(events).events[-1]):
        assert final["run_status"] == "incomplete"
        assert (final["passed"], final["reruns"], final["aborted"], final["not_run"]) == (
            2,
            1,
            1,
            1,
        )
        assert "incomplete_retry" in {e["code"] for e in final["integrity_errors"]}


@pytest.mark.parametrize("cut", ["a", "b"])
@pytest.mark.parametrize("mode", ["clean", "retry", "borrow"])
def test_open_boundary_separates_worker_retry_chains(cut, mode):
    a, b = case("a"), case("b")
    inventory = [a, a, b] if cut == "b" else [a, a, b, a]
    left = [
        each("gw0", *inventory),
        *attempt(a, "gw0", 1, repeat=True),
        *attempt(a, "gw0", 2, repeat=True),
        attempt(case(cut), "gw0", 3)[0],
        *(attempt(b, "gw0", 4) if cut == "a" else []),
        *(attempt(a, "gw0", 5, repeat=True) if mode == "retry" else []),
        *attempt(a, "gw0", 6, retries={"clean": 0, "retry": 1, "borrow": 2}[mode]),
    ]
    right = [
        each("gw1", *inventory),
        *attempt(a, "gw1", 1, repeat=True),
        *attempt(a, "gw1", 2, retries=1),
        *attempt(b, "gw1", 3),
        *attempt(a, "gw1", 4),
        *(attempt(a, "gw1", 5) if cut == "a" else []),
    ]
    events = project(*(e for pair in zip_longest(left, right) for e in pair if e))
    final = events[-1]
    assert final["run_status"] == "incomplete"
    errors = sorted(e["code"] for e in final["integrity_errors"])
    expected = ["incomplete_retry", "overlapping_attempt"]
    if mode == "borrow":
        expected.append("retry_count")
    assert errors == expected
    assert (final["aborted"], final["not_run"]) == (1, int(cut == "a"))
    assert reconcile_events(events) == events
    run = LoadedRun.from_events(events)
    assert [(e["worker"], e["variant_id"]) for e in events if e.get("status") == "not_run"] == (
        [("gw0", "a")] if cut == "a" else []
    )
    by_id = {t.attempt_id: t for t in run.tests}
    assert by_id["attempt-gw0-3"].status == "aborted"
    assert [t.attempt_id for t in by_id["attempt-gw0-6"].reruns] == (
        ["attempt-gw0-5"] if mode == "retry" else []
    )
    assert [t.attempt_id for t in by_id["attempt-gw1-2"].reruns] == ["attempt-gw1-1"]
    previous = ["attempt-gw0-1", "attempt-gw0-2"]
    assert [t.attempt_id for t in by_id["attempt-gw0-3"].reruns] == (previous if cut == "a" else [])
    assert [t.attempt_id for t in run.tests if t.rerun] == (previous if cut == "b" else [])


@pytest.mark.parametrize("elapsed", [0.0, 60.0])
def test_synthetic_outcomes_keep_assurance_without_inventing_case_durations(
    elapsed, tmp_path, monkeypatch
):
    a, b = case("a"), case("b")
    start, passed = attempt(a, "gw0", 1)
    events = project(
        each("gw0", a, b, case("missing"), workers=1),
        start,
        dict(passed, duration_ms=elapsed),
        attempt(b, "gw0", 2)[0],
    )
    assert (events[-1]["passed"], events[-1]["aborted"]) == (1, 1)
    monkeypatch.setattr(metrics, "load_run", lambda _: events)
    summary = metrics.aggregate([tmp_path])
    assert summary["incomplete_runs"] == ["trial"]
    assert summary["assurance"]["inconclusive"] == 2
    assert summary["case_duration_s"] == {"n": 1, "p50": elapsed / 1000, "p95": elapsed / 1000}


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("failed", [False, True])
def test_parallel_end_keeps_controller_time_and_worker_error_after_reprojection(reverse, failed):
    ctrl = dict(
        kind="run.end",
        worker="controller",
        event_id="controller:3",
        seq=3,
        ts="2026-12-26T00:01:00Z",
        run_status="passed",
        exit_code=0,
        duration_ms=60000,
    )
    worker = dict(
        kind="run.end",
        worker="gw0",
        event_id="gw0:7",
        seq=7,
        ts="2026-12-26T00:00:40Z",
        run_status="passed",
        exit_code=0,
        duration_ms=40000,
    )
    if failed:
        worker.update(run_status="failed", exit_code=1, error="worker failed")
    raw = [ctrl, worker] if reverse else [worker, ctrl]
    events = reconcile_events(raw)
    assert reconcile_events(events) == events
    run = LoadedRun.from_events(events)
    assert run.duration_ms == 60000
    assert run.run_status == worker["run_status"]
    assert run.events[-1]["exit_code"] == int(failed)
    if failed:
        assert run.events[-1]["error"] == "worker failed"
    for field in ("worker", "seq", "event_id", "ts"):
        assert run.events[-1][field] == ctrl[field]


@pytest.mark.parametrize("reverse", [False, True])
def test_worker_only_end_keeps_failure_without_claiming_a_session_duration(reverse):
    broken = dict(
        kind="run.end",
        worker="gw0",
        run_status="failed",
        error="fault",
        exit_code=1,
        duration_ms=12,
    )
    complete = dict(kind="run.end", worker="gw1", run_status="passed", exit_code=0, duration_ms=20)
    projected = reconcile_events([complete, broken] if reverse else [broken, complete])
    assert projected == reconcile_events(projected)
    end = projected[-1]
    assert (end["run_status"], end["error"], end["exit_code"], end["worker"]) == (
        "failed",
        "fault",
        1,
        "gw0",
    )
    assert "duration_ms" not in end
    legacy = dict(kind="run.end", run_status="passed", duration_ms=80)
    assert reconcile_events([legacy])[-1]["duration_ms"] == 80


@pytest.mark.parametrize("duplicate", [False, True])
def test_missing_or_ambiguous_controller_time_never_uses_worker_duration(duplicate):
    worker = dict(kind="run.end", worker="gw0", run_status="failed", exit_code=1, duration_ms=12)
    controller = dict(kind="run.end", worker="controller", run_status="passed", exit_code=0)
    controllers = [dict(controller, duration_ms=20)] * 2 if duplicate else [controller]
    projected = reconcile_events([worker, *controllers])
    assert projected == reconcile_events(projected)
    assert projected[-1]["run_status"] == "failed" and projected[-1]["exit_code"] == 1
    assert "duration_ms" not in projected[-1]
