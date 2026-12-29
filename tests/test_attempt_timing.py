"""An operation is not a phase. Only a timed failure capture can identify diagnostic work."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from testence import timing
from testence.debug import debug
from testence.evidence import EvidenceWriter
from testence.metrics import load_run
from testence.timing_aggregate import aggregate, load_aggregate


def write_run(root: Path, captures: list[dict], *, finish: bool = True) -> Path:
    with EvidenceWriter(root, worker="") as out:
        out.emit("run.start")
        for i, extra in enumerate(captures):
            ids = dict(
                test="private::test_item",
                attempt_id=f"a{i}",
                variant_id=f"v{i % 2}",
                proof_id=f"proof-{i}",
            )
            out.emit("test.start", **ids)
            for phase, ms in zip(timing.PHASES, (10, 30, 10), strict=True):
                out.emit("test.phase", phase=phase, duration_ms=ms, **ids)
            out.emit("test.waits", **ids, waited_ms=80, by_op={"settle": {"n": 1, "ms": 80}})
            if finish:
                out.emit("test.end", **ids, **{"status": "failed", "duration_ms": 100, **extra})
        if finish:
            out.emit("run.end", duration_ms=500)
        return out.run_dir


def captured(status="saved", ms=40):
    return {
        "failure_capture": {"status": status, "duration_ms": ms},
        **({"pack": "private/path"} if status == "saved" else {}),
    }


def test_attempt_scopes_and_pack_measurements(tmp_path):
    run = write_run(
        tmp_path,
        [
            {**captured(), "rerun": True},
            captured("failed", 20),
            {"failure_capture": {"status": "no_engine"}},
            {"status": "passed", "failure_capture": {"status": "not_requested"}},
        ],
    )
    normal = timing.load(run)
    by_worker = load_aggregate(run)
    metric = normal["attempt_timing"]
    assert (
        normal["by_test"][0]["attempt_timing"]
        == metric
        == by_worker["attempt_timing"]
        == by_worker["workers"][0]["attempt_timing"]
    )
    assert normal["by_test"][0]["ms"] == 200
    assert normal["waited_ms"] == 320
    assert metric == {
        "completed": 4,
        "ms": 400,
        "failure_capture": {
            "saved": 1,
            "failed": 1,
            "no_engine": 1,
            "not_requested": 1,
            "missing": 0,
            "invalid": 0,
            "ms": 60,
        },
    }
    assert "private" not in json.dumps(by_worker)
    assert "failure capture" in timing.render(normal)
    diff = timing.compare(normal, normal)
    assert diff["before"]["attempt_timing"] == metric == diff["after"]["attempt_timing"]
    assert "failure capture" in timing.render(diff)


def test_legacy_and_missing_measurements_are_unknown(tmp_path):
    run = write_run(tmp_path, [{"pack": "legacy"}, captured()])
    normal = timing.load(run)
    row = normal["attempt_timing"]
    assert row["ms"] == 200 and row["failure_capture"]["missing"] == 1
    assert row["failure_capture"]["ms"] is None
    assert row == load_aggregate(run)["attempt_timing"]
    assert "unavailable" in timing.render(normal)


@pytest.mark.parametrize(
    "record",
    [captured(ms=x) for x in (-1, True, "private", None, 101)]
    + [
        captured(status="private"),
        {"failure_capture": []},
        {"failure_capture": {"status": "saved", "duration_ms": 5}},
        {"pack": "private", "failure_capture": {"status": "failed", "duration_ms": 0}},
        {"failure_capture": {"status": "not_requested", "duration_ms": 10}},
    ],
)
def test_bad_capture_does_not_invent_diagnostic_time(tmp_path, record):
    run = write_run(tmp_path, [record])
    row = timing.load(run)["attempt_timing"]
    assert row == load_aggregate(run)["attempt_timing"]
    assert row["ms"] == 100
    assert row["failure_capture"]["ms"] is None and row["failure_capture"]["invalid"] == 1
    assert "private" not in json.dumps(row)


def test_no_capture_has_a_known_zero_duration(tmp_path):
    run = write_run(
        tmp_path, [{"status": "passed", "failure_capture": {"status": "not_requested"}}]
    )
    row = timing.load(run)["attempt_timing"]
    assert row["failure_capture"]["ms"] == 0 and row["ms"] == 100
    assert timing.load(run)["waited_ms"] == 80


def test_interrupted_attempt_never_gets_a_zero_estimate(tmp_path):
    run = write_run(tmp_path, [{}], finish=False)
    assert timing.load(run)["attempt_timing"] is None
    assert load_aggregate(run)["attempt_timing"] is None


def shards():
    yield {"kind": "run.start", "worker": "controller"}
    for kind in ("run.start", "test.start", "test.end", "run.end"):
        for i in range(2):
            event = dict(kind=kind, worker=f"gw{i}", duration_ms=80)
            if kind.startswith("test."):
                event.update(
                    test="private", variant_id=str(i), attempt_id="first", proof_id=f"private-{i}"
                )
            if kind == "test.end":
                event.update(**captured(ms=30 + i))
                event["pack"] = f"private/gw{i}/pack"
            yield event
    yield {"kind": "run.end", "duration_ms": 100, "worker": "controller"}


def test_attempts_overlap_across_workers():
    report = aggregate(list(shards()))
    assert report["wall_ms"] == 100 and report["attempt_timing"]["ms"] == 160
    assert report["attempt_timing"]["failure_capture"]["ms"] == 61
    assert [w["attempt_timing"]["failure_capture"]["ms"] for w in report["workers"]] == [30, 31]
    assert "private" not in json.dumps(report)


def test_shared_pack_cannot_supply_a_capture_duration():
    events = list(shards())
    for event in events:
        if event["kind"] == "test.end":
            event["pack"] = "private/shared/pack"
    report = aggregate(events)
    capture = report["attempt_timing"]["failure_capture"]
    assert capture["invalid"] == 2 and capture["ms"] is None
    assert "private" not in json.dumps(report)


def test_duplicate_completed_proof_is_not_two_attempts():
    events = list(shards())
    events[7:7] = events[3:7]
    events[-1]["duration_ms"] = 300
    assert aggregate(events)["attempt_timing"] is None


def test_same_proof_reused_across_workers():
    events = list(shards())
    for event in events:
        if "proof_id" in event:
            event["proof_id"] = "same"
    assert aggregate(events)["attempt_timing"] is None


@pytest.mark.parametrize(
    "key", ["attempt_id", "variant_id", "proof_id", "test", "case_id", "run_id"]
)
def test_swapped_attempt_rejected(key):
    events = list(shards())
    end = next(e for e in events if e["kind"] == "test.end")
    end[key] = "private-other"
    assert aggregate(events)["attempt_timing"] is None


@pytest.mark.parametrize("mode", ["saved", "failed", "no_engine", "not_requested"])
def test_real_pytest_capture(tmp_path, mode):
    (tmp_path / "testence.json").write_text(
        json.dumps({"project_id": "audit", "base_url": "http://127.0.0.1:1"})
    )
    browser = mode != "no_engine"
    (tmp_path / "test_failure.py").write_text(f"""import testence.pytest_plugin as plugin
def test_case({"ex" if browser else ""}):
    def broken(*args,**kwargs):
        raise RuntimeError("controlled failure in capture")
    if {browser}:
        ex.goto('data:text/html,<p>ready</p>')
        ex.engine.settle()
    if {mode == "failed"}:
        plugin.assemble_pack=broken
    assert {mode == "not_requested"}, "original failure"
""")
    run = debug(tmp_path, "test_failure.py::test_case")
    assert run["exit_code"] == int(mode != "not_requested")
    path = Path(run["run_dir"])
    (end,) = [e for e in load_run(path) if e["kind"] == "test.end"]
    assert end["failure_capture"]["status"] == mode
    assert ("pack" in end) == (mode == "saved")
    if mode != "not_requested":
        assert "original failure" in end["error"]
    metric = timing.load(path)["attempt_timing"]
    assert metric == load_aggregate(path)["attempt_timing"]
    assert metric["failure_capture"][mode] == 1
    if mode in ("saved", "failed"):
        assert 0 <= metric["failure_capture"]["ms"] <= metric["ms"]
    else:
        assert metric["failure_capture"]["ms"] == 0
