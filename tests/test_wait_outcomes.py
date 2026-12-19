"""An operation can fail inside a passing test, or pass before a failed assertion."""

import json
import time
from types import SimpleNamespace

import pytest

from testence import pytest_plugin, timing
from testence.evidence import EvidenceWriter
from testence.metrics import load_run
from testence.timing_aggregate import load_aggregate


def write_run(root, *, raw=None, complete=True):
    with EvidenceWriter(root, run_id="split", worker="") as writer:
        writer.emit("run.start")
        writer.emit("test.start", test="mixed")
        if raw is None:
            ledger = [
                {"op": "expect_text", "ms": 1000.1, "ok": False},
                {"op": "expect_text", "ms": 0.1, "ok": False},
                {"op": "context.configure", "ms": 300, "nested_in": "setup", "ok": False},
                {"op": "private-op", "ms": 20.5, "ok": 1},
                {"op": "private-op", "ms": 0.0},
                *[{"op": "expect_text", "ms": 150.1, "ok": True} for _ in range(6)],
            ]
            pytest_plugin._emit_waits(writer, "mixed", ledger, time.perf_counter())
        else:
            writer.emit("test.waits", test="mixed", **raw)
        writer.emit("test.end", test="mixed", status="passed", duration_ms=2200.0)
        if complete:
            writer.emit("run.end", duration_ms=2500.0)
    return writer.run_dir


def test_all_operations_counted_beyond_top_five_and_without_nested_times(tmp_path, monkeypatch):
    monkeypatch.setattr(pytest_plugin, "_RUN_WAITS", [])
    path = write_run(tmp_path)
    event = next(e for e in load_run(path) if e["kind"] == "test.waits")
    assert len(event["top"]) == 5 and event["ops"] == 10
    assert event["by_op"]["expect_text"]["outcomes"] == {
        "ok": {"n": 6, "ms": 900.6},
        "failed": {"n": 2, "ms": 1000.2},
    }
    doc = timing.load(path)
    split = doc["wait_outcomes"]
    assert split["failed"] == {"n": 2, "ms": 1000.2}
    assert split["ok"] == {"n": 6, "ms": 900.6}
    assert split["unknown"] == {"n": 2, "ms": 20.5}
    assert split["by_op"]["other"]["unknown"] == split["unknown"]
    assert split["by_op"]["expect_text"]["failed"] == split["failed"]
    assert "private-op" not in json.dumps(split)
    assert round(sum(split[k]["ms"] for k in ("ok", "failed", "unknown")), 1) == doc["waited_ms"]
    assert doc["by_test"][0]["wait_outcomes"] == split
    assert load_aggregate(path)["wait_outcomes"] == split
    assert "failed 1000.2 ms x2" in timing.render(doc)
    comparison = timing.compare(doc, doc)
    assert comparison["before"]["wait_outcomes"] == split
    assert "failed 1000.2 ms x2" in timing.render(comparison)
    lines = []
    pytest_plugin.pytest_terminal_summary(SimpleNamespace(write_line=lines.append))
    line = next(line for line in lines if "engine operations" in line)
    assert "failed 1000.2 ms x2" in line and "private-op" not in line


def test_old_top_five_cannot_classify_all_operations(tmp_path):
    doc = timing.load(
        write_run(
            tmp_path,
            raw={
                "by_op": {"click": {"n": 8, "ms": 340}},
                "waited_ms": 340,
                "ops": 8,
                "top": [{"op": "click", "ok": False, "ms": 290}],
            },
        )
    )
    assert doc["wait_outcomes"]["unknown"] == {"n": 8, "ms": 340}
    assert "unknown 340.0 ms x8" in timing.render(doc)


@pytest.mark.parametrize(
    "bad",
    [
        {"n": True, "ms": 8},
        {"n": 2, "ms": 8},
        {"n": 1, "ms": -1},
        {"n": 1, "ms": 7.9},
        {"n": 1, "ms": "8"},
        None,
        {},
    ],
)
def test_bad_partition_suppresses_split_without_affecting_totals(tmp_path, bad):
    group = {"n": 1, "ms": 8, "outcomes": {"ok": bad}}
    path = write_run(tmp_path, raw={"by_op": {"click": group}, "waited_ms": 8, "ops": 1})
    doc = timing.load(path)
    assert doc["waited_ms"] == 8
    assert doc["wait_outcomes"] is None and load_aggregate(path)["wait_outcomes"] is None


@pytest.mark.parametrize("complete,n,ms", [(False, 1, 8), (True, 2, 8), (True, 1, 9)])
def test_partial_or_inconsistent_ledger_cannot_give_a_complete_split(tmp_path, complete, n, ms):
    group = {"n": 1, "ms": 8, "outcomes": {"ok": {"n": 1, "ms": 8}}}
    path = write_run(
        tmp_path, raw={"by_op": {"click": group}, "waited_ms": ms, "ops": n}, complete=complete
    )
    assert timing.load(path)["wait_outcomes"] is None
    assert load_aggregate(path)["wait_outcomes"] is None
