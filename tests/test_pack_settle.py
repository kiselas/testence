"""The failure pack owns its settle measurement. A wait total cannot replace it."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from testence import pytest_plugin, timing
from testence.debug import debug
from testence.evidence import EvidenceWriter
from testence.metrics import load_run
from testence.timing_aggregate import aggregate, load_aggregate
from testence.triage import pack
from tests.test_attempt_timing import captured, shards, write_run
from tests.test_pack import FakeEngine


def test_live_pack_has_its_own_measurement_after_an_explicit_wait(tmp_path):
    (tmp_path / "testence.json").write_text(
        json.dumps({"project_id": "audit", "base_url": "http://127.0.0.1:1"})
    )
    (tmp_path / "test_capture.py").write_text("""def test_case(ex):
    ex.goto("data:text/html,<p>ready</p>")
    ex.engine.settle()
    assert False, "original failure"
""")
    run = debug(tmp_path, "test_capture.py::test_case")
    assert run["exit_code"] == 1
    folder = Path(run["run_dir"])
    events = load_run(folder)
    (end,) = [e for e in events if e["kind"] == "test.end"]
    cap = end["failure_capture"]
    assert cap["status"] == "saved"
    raw = cap["settle"]
    assert 0 <= raw["duration_ms"] <= cap["duration_ms"]
    index = json.loads((folder / end["pack"] / "pack.json").read_text(encoding="utf-8"))
    assert raw["settled"] is index["page_settled"]
    (waits,) = [e for e in events if e["kind"] == "test.waits"]
    assert waits["by_op"]["settle"]["n"] >= 2
    row = timing.load(folder)["attempt_timing"]
    assert row == load_aggregate(folder)["attempt_timing"]
    assert row["failure_capture"]["settle"] == {
        "ms": raw["duration_ms"],
        "settled": int(raw["settled"]),
        "unconfirmed": int(not raw["settled"]),
        "unmeasured": 0,
    }
    print(folder.name, "capture ms", cap["duration_ms"], "pack settle ms", raw["duration_ms"])


@pytest.mark.parametrize("outcome", [True, False, "raise", "later"])
def test_real_assembly_measures_only_one_settle_before_snapshot(tmp_path, outcome):
    calls = []

    class Engine(FakeEngine):
        _testence_state: dict[str, Any] = {}

        def settle(self, timeout_ms=1500):
            calls.append(("settle", timeout_ms))
            if outcome == "raise":
                raise RuntimeError("unavailable")
            return outcome is True

        def aria_snapshot(self):
            calls.append(("aria", 0))
            return super().aria_snapshot()

        def network_log(self):
            if outcome == "later":
                raise RuntimeError("network unavailable")
            return super().network_log()

    item: Any = SimpleNamespace(stash={pytest_plugin._ENGINE_KEY: Engine()})
    with EvidenceWriter(tmp_path, worker="") as writer:
        state: Any = SimpleNamespace(writer=writer)
        with patch.object(pack, "time") as inner, patch.object(pytest_plugin, "time") as outer:
            inner.perf_counter.side_effect = [10.01, 10.025]
            outer.perf_counter.side_effect = [10, 10.04]
            path = pytest_plugin._failure_pack(item, state, "example", "original")
        cap = item.stash[pytest_plugin._CAPTURE_KEY]
        assert cap["duration_ms"] == 40
        if outcome == "raise":
            assert calls == [("settle", 1500)]
            assert path is None and cap == {"status": "failed", "duration_ms": 40}
            return
        assert calls == [("settle", 1500), ("aria", 0)]
        assert cap["settle"] == {"settled": outcome is True, "duration_ms": 15}
        if outcome == "later":
            assert path is None and cap["status"] == "failed"
            return
        assert path and cap["status"] == "saved"
        doc = json.loads((writer.run_dir / path / "pack.json").read_text(encoding="utf-8"))
        assert doc["page_settled"] is outcome
        assert "settle" not in doc


def _record(result=True, ms=12.3, status="saved"):
    event = captured(status)
    event["failure_capture"]["settle"] = {"settled": result, "duration_ms": ms}
    return event


def test_mix_of_recorded_unconfirmed_and_legacy_capture(tmp_path):
    run = write_run(
        tmp_path,
        [
            _record(),
            _record(False, 0.2, "failed"),
            dict(captured(), pack="private/legacy/pack"),
            {"failure_capture": {"status": "not_requested"}},
            {"failure_capture": {"status": "no_engine"}},
        ],
    )
    report = timing.load(run)
    by_worker = load_aggregate(run)
    row = report["attempt_timing"]
    assert row == report["by_test"][0]["attempt_timing"] == by_worker["attempt_timing"]
    assert row["ms"] == 500 and row["failure_capture"]["ms"] == 120
    assert row["failure_capture"]["settle"] == {
        "ms": 12.5,
        "settled": 1,
        "unconfirmed": 1,
        "unmeasured": 1,
    }
    expected = "including pack settle 12.5 ms (1 settled, 1 unconfirmed, 1 unmeasured)"
    assert timing.render(report).count(expected) == 2
    assert timing.render(timing.compare(report, report)).count(expected) == 2


@pytest.mark.parametrize(
    "sample",
    [
        None,
        {},
        [],
        False,
        {"duration_ms": 1},
        {"settled": True},
        {"duration_ms": 0, "settled": 1},
        {"duration_ms": 1, "settled": "true"},
        {"duration_ms": True, "settled": True},
        {"duration_ms": -1, "settled": True},
        {"duration_ms": 40.1, "settled": False},
        {"duration_ms": 1.01, "settled": True},
    ],
)
def test_bad_sample_in_one_worker_preserves_capture_and_other_worker(sample):
    events = list(shards())
    first, last = [e for e in events if e["kind"] == "test.end"]
    first["failure_capture"]["settle"] = {"duration_ms": 0, "settled": False}
    last["failure_capture"]["settle"] = sample
    report = aggregate(events)
    capture = report["attempt_timing"]["failure_capture"]
    assert "settle" not in capture and capture["ms"] == 61
    valid, invalid = [w["attempt_timing"]["failure_capture"] for w in report["workers"]]
    assert valid["settle"] == {"ms": 0, "settled": 0, "unconfirmed": 1, "unmeasured": 0}
    assert "settle" not in invalid


def test_worker_merge_sums_exact_tenths():
    events = list(shards())
    first, last = [e for e in events if e["kind"] == "test.end"]
    first["failure_capture"]["settle"] = {"duration_ms": 30, "settled": True}
    last["failure_capture"]["settle"] = {"duration_ms": 0.1, "settled": False}
    capture = aggregate(events)["attempt_timing"]["failure_capture"]
    assert capture["ms"] == 61
    assert capture["settle"] == {"ms": 30.1, "settled": 1, "unconfirmed": 1, "unmeasured": 0}


@pytest.mark.parametrize(
    "broken",
    [
        {
            "failure_capture": {
                "status": "not_requested",
                "settle": {"settled": True, "duration_ms": 0},
            }
        },
        {"failure_capture": {"status": "no_engine", "settle": {"settled": True, "duration_ms": 0}}},
        {"failure_capture": {"status": "saved", "duration_ms": 5}},
        {},
    ],
)
def test_contradictory_or_missing_capture_never_yields_phase(tmp_path, broken):
    run = write_run(tmp_path, [_record(), broken])
    report = timing.load(run)
    assert "settle" not in report["attempt_timing"]["failure_capture"]
    assert "pack settle" not in timing.render(report)
