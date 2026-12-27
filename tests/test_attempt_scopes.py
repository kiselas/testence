"""Run, worker and test scopes keep independent pairing and proof histories."""

from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from testence import timing, timing_attempts
from testence.timing_attempts import AttemptTimes, attempt_row


def _pair(name="a", proof="p", worker="controller"):
    ids = dict(
        test="same display name",
        nodeid=name,
        project_id="shop",
        run_id="run",
        case_id="item",
        variant_id="v",
        attempt_id="1",
        proof_id=proof,
        worker=worker,
    )
    return (
        dict(ids, kind="test.start"),
        dict(
            ids,
            kind="test.end",
            status="failed",
            duration_ms=25,
            pack="private/path",
            failure_capture={"status": "saved", "duration_ms": 7},
        ),
    )


def _report(*events: dict[str, Any]):
    end = dict(kind="run.end", duration_ms=100)
    doc = timing._from_reconciled(Path("local"), [{"kind": "run.start"}, *events, end], [end])
    return doc["attempt_timing"], {t["test"]: t["attempt_timing"] for t in doc["by_test"]}


def test_overlapping_starts_on_one_worker_only_break_the_run():
    a, b = _pair()
    c, d = _pair("b", "next")
    total, rows = _report(a, c, b, d)
    assert total is None
    assert set(rows) == {"a", "b"}
    for row in rows.values():
        assert row["completed"] == 1 and row["ms"] == 25
        assert row["failure_capture"]["ms"] == 7


def test_proof_reused_across_names_is_still_seen_globally():
    total, rows = _report(*_pair(), *_pair("b"))
    assert total is None
    assert rows["a"]["completed"] == rows["b"]["completed"] == 1


@pytest.mark.parametrize(
    "key",
    ["worker", "nodeid", "project_id", "run_id", "case_id", "variant_id", "attempt_id", "proof_id"],
)
def test_swapped_identity_preserves_unrelated_test(key):
    a, b = _pair()
    b[key] = "other"
    total, rows = _report(a, b, *_pair("good", "fresh"))
    assert total is None
    assert rows["a"] is None
    if key == "nodeid":
        assert rows["other"] is None
    assert rows["good"]["failure_capture"]["saved"] == 1


@pytest.mark.parametrize("duration", [True, -1, None, "25", float("inf")])
def test_bad_duration_withholds_both_estimates(duration):
    a, b = _pair()
    b["duration_ms"] = duration
    assert _report(a, b) == (None, {"a": None})


@pytest.mark.parametrize("mode", ["missing", "overrun", "failed", "saved", "unrequested"])
def test_one_capture_classification_and_fresh_reports(mode):
    a, b = _pair()
    expected = mode
    ms: float | None = 7
    if mode == "missing":
        del b["failure_capture"]
        ms = None
    elif mode == "overrun":
        b["failure_capture"]["duration_ms"] = 26
        expected, ms = "invalid", None
    elif mode == "failed":
        del b["pack"]
        b["failure_capture"]["status"] = "failed"
    elif mode == "unrequested":
        del b["pack"]
        b["failure_capture"] = {"status": "not_requested"}
        expected, ms = "not_requested", 0
    run, test = AttemptTimes(), AttemptTimes()
    with patch.object(timing_attempts, "_capture", wraps=timing_attempts._capture) as capture:
        for event in (a, b):
            run.observe(event, per_test=test)
        capture.assert_called_once_with(b, 25)
    row = run.row(complete=True)
    assert row is not None and row == test.row(complete=True)
    assert row["failure_capture"][expected] == 1
    assert row["failure_capture"]["ms"] == ms
    assert "private" not in repr(row)
    row["failure_capture"].clear()
    assert run.row(complete=True) == attempt_row([test], complete=True)
    assert run.row(complete=False) is None


def test_parallel_workers_and_a_retry_are_counted_once_each():
    run, test = AttemptTimes(), AttemptTimes()
    a, b = _pair()
    c, d = _pair("a", "second", "gw1")
    e, f = _pair("a", "third")
    b["rerun"] = True
    e["attempt_id"] = f["attempt_id"] = "2"
    for event in (a, c, d, b, e):
        run.observe(event, per_test=test)
    assert run.row(complete=True) is test.row(complete=True) is None
    run.observe(f, per_test=test)
    row = run.row(complete=True)
    assert row is not None and row == test.row(complete=True)
    assert row["completed"] == 3 and row["ms"] == 75
    assert row["failure_capture"]["ms"] == 21
    assert attempt_row([test, run], complete=True) is None


@pytest.mark.parametrize("kind", ["test.start", "test.end"])
def test_synthetic_boundary_never_restores_a_pair(kind):
    run, test = AttemptTimes(), AttemptTimes()
    for event in _pair():
        if event["kind"] == kind:
            event["synthetic"] = True
        run.observe(event, per_test=test)
    assert run.row(complete=True) is test.row(complete=True) is None
