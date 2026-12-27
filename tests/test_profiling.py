"""Automatic latency diagnostics are derived observations, never proof or retries."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from testence import timing
from testence.evidence import EvidenceWriter
from testence.evidence.reconcile import reconcile_events
from testence.mcp import McpServer
from testence.profiling import Profiler, render, summarize
from testence.wait_sites import test_sites as sites_for


def start(step, depth=0, **extra):
    return {
        "kind": "step.start",
        "test": "test_x.py::test_a",
        "step": step,
        "depth": depth,
        "intent": "synthetic-private",
        "target": "synthetic-private",
        "source_line": 7,
        **extra,
    }


def end(step, ms, depth=0, children=0, **extra):
    return {
        "kind": "step.end",
        "test": "test_x.py::test_a",
        "step": step,
        "depth": depth,
        "children": children,
        "duration_ms": ms,
        "status": "ok",
        **extra,
    }


def test_timing_matches_standalone_profile_with_nested_and_open_steps(tmp_path, monkeypatch):
    raw = [
        {"kind": "run.start"},
        start("parent"),
        start("child", 1),
        end("child", 35, 1),
        end("parent", 40, children=1),
        start("open"),
        {"kind": "run.end", "duration_ms": 70, "run_status": "passed"},
    ]
    monkeypatch.setattr("testence.metrics.read_raw_run", lambda path: raw)
    expected = summarize(reconcile_events(raw), limit=1)
    assert expected["steps"] == 2 and expected["unpaired_or_invalid"] == 1
    assert [row["step"] for row in expected["slow_steps"]] == ["child"]
    for include in (False, True):
        assert (
            timing.load(tmp_path, profile_limit=1, include_workload=include)["profile"] == expected
        )


def test_rank_by_exclusive_time_and_keep_attempts_and_workers_separate():
    rows = [
        start("s1"),
        start("s1", worker="gw1"),
        start("s2", 1),
        start("s3", 2),
        end("s3", 450, 2),
        end("s1", 125, worker="gw1"),
        end("s2", 700, 1, 1),
        end("s1", 750, 0, 1),
        start("s1", attempt_id="retry"),
        end("s1", 220, attempt_id="retry", status="fail"),
        {"kind": "run.end"},
    ]
    profile = summarize(rows)
    assert profile["steps"] == 5 and profile["unpaired_or_invalid"] == 0
    steps = profile["slow_steps"]
    assert [s["self_ms"] for s in steps] == [450, 250, 220, 125, 50]
    assert steps[2]["attempt"] == "retry" and steps[2]["status"] == "fail"
    assert steps[3]["worker"] == "gw1"
    assert steps[4]["total_ms"] == 750 and steps[4]["line"] == 7
    assert "synthetic-private" not in json.dumps(profile)
    small = summarize(rows, limit=2)
    assert small["steps"] == 5 and small["slow_steps"] == steps[:2]


@pytest.mark.parametrize(
    "events",
    [
        [start("s1")],
        [end("s2", 10)],
        [start("s1"), end("s1", -3)],
        [start("s1"), end("s1", float("nan"))],
        [start("s1"), end("s1", 500, children=1)],
        [start("s1"), end("s2", 100)],
        [start("s1"), end("s1", True)],
    ],
)
def test_bad_or_unfinished_steps_have_no_invented_cost(events):
    doc = summarize(events)
    assert doc["unpaired_or_invalid"] and not doc["slow_steps"]
    assert not doc["run_end_seen"]
    assert "Partial timing data" in " ".join(render(doc))


def test_sites_do_not_double_count_parameters_and_never_appear_as_observed_ms():
    site = {"kind": "sleep", "line": 33, "literal_ms": 90000}
    events: list[dict[str, Any]] = [
        {"kind": "test.start", "test": f"test.py::test_x[{i}]", "wait_sites": [site]}
        for i in [1, 2]
    ]
    events += [{"kind": "note", "lifecycle_phase": "browser.launch", "duration_ms": 19}] * 2
    events += [
        {
            "kind": "test.waits",
            "test": "a",
            "by_op": {"settle": {"n": 2, "ms": 22.4}},
            "top": [{"detail": "synthetic-private"}],
        }
    ] * 2
    result = summarize(events)
    assert result["steps"] == 0 and result["source_candidates"] == 1
    assert result["browser_launches"]["ms"] == 38
    assert result["operations"][0]["ms"] == 44.8 and result["operations"][0]["n"] == 4
    output = " ".join(render(result))
    assert "test.py:33" in output and "unmeasured" in output
    assert "synthetic-private" not in output and "--testence-browser-reuse" in output


def test_one_launch_per_xdist_worker_does_not_suggest_browser_reuse():
    rows = [
        {"kind": "note", "worker": worker, "duration_ms": 400, "lifecycle_phase": "browser.launch"}
        for worker in ("gw0", "gw1")
    ]
    assert summarize(rows)["browser_launches"] == {"n": 2, "ms": 800, "workers": 2, "hint": None}
    assert summarize([*rows, rows[0]])["browser_launches"]["hint"]


def test_preparation_preserves_inclusive_boundaries_and_ignores_unknown_fields(tmp_path):
    profile = Profiler()
    with EvidenceWriter(tmp_path, run_id="prep", worker="") as writer:
        writer.observe_timings(profile.feed)
        writer.emit("run.start")
        for phase, ms, parent, flags in [
            ("context.configure", 110, "context.fresh", {}),
            ("page.create", 104, "context.configure", {"ok": False}),
            ("auth", 0, None, {"reused": True}),
            ("auth", 0, None, {"skipped": True}),
            ("auth", 20, None, {"ok": True}),
            ("navigation.first", 16, "auth", {}),
            ("navigation.first", 7, "goto", {}),
            ("synthetic-private", 90, "synthetic-private", {}),
            ("page.observers", -1, None, {}),
        ]:
            writer.emit(
                "note",
                test="test_x.py::test_a",
                lifecycle_phase=phase,
                duration_ms=ms,
                nested_in=parent,
                detail="synthetic-private",
                **flags,
            )
        writer.emit("run.end", duration_ms=135)
    doc = profile.result()
    assert doc == timing.load(writer.run_dir)["profile"]
    assert "synthetic-private" not in json.dumps(doc)
    rows = doc["preparation"]
    assert [r["ms"] for r in rows] == [110, 104, 20, 16, 7]
    assert rows[1]["failed"] == 1
    assert rows[2]["n"] == rows[2]["skipped"] == rows[2]["reused"] == 1
    assert [r["nested_in"] for r in rows[-2:]] == ["auth", "goto"]
    assert "page.create x1 104.0 ms" in " ".join(render(doc))
    assert not summarize([])["preparation"]


def test_nested_setup_does_not_extend_wait_budget(tmp_path, monkeypatch):
    import time

    from testence.metrics import load_run
    from testence.pytest_plugin import _emit_waits

    monkeypatch.setattr("testence.pytest_plugin._RUN_WAITS", [])
    with EvidenceWriter(tmp_path, run_id="waits", worker="") as writer:
        _emit_waits(
            writer,
            "test_a",
            [
                {"op": "page.create", "ms": 80, "nested_in": "context.configure"},
                {"op": "context.configure", "ms": 100, "detail": "", "ok": True},
            ],
            time.perf_counter(),
        )
    waits = next(e for e in load_run(writer.run_dir) if e["kind"] == "test.waits")
    assert waits["waited_ms"] == 100
    assert waits["ops"] == 1 and set(waits["by_op"]) == {"context.configure"}


def test_source_index_matches_decorators_excludes_helpers_and_invalidates_by_digest(tmp_path):
    module = tmp_path / "case.py"
    source = """import time as t
def helper():
    t.sleep(5)
@decorator
def case():
    t.sleep(0.25)
    def inner():
        t.sleep(1)
"""
    module.write_text(source, encoding="utf-8")
    assert [s["literal_ms"] for s in sites_for(module, "v1", "case", 4)] == [250]
    module.write_text(source.replace("0.25", "0.5"), encoding="utf-8")
    assert [s["literal_ms"] for s in sites_for(module, "v2", "case", 4)] == [500]
    assert not sites_for(module, "v2", "unknown", 4)


def test_online_and_saved_profiles_match_and_observer_failure_cannot_change_results(tmp_path):
    collector = Profiler()
    with EvidenceWriter(tmp_path, run_id="r-stream", worker="") as writer:
        writer.observe_timings(collector.feed)
        writer.emit("run.start")
        writer.emit("test.start", test="test_x.py::test_a")
        for event in [start("s1"), end("s1", 23)]:
            writer.emit(**event)
        writer.emit("test.end", test="test_x.py::test_a", status="passed")
        writer.emit("run.end", duration_ms=80.0)
    assert collector.result() == timing.load(writer.run_dir)["profile"]

    def broken_observer(_: dict[str, Any]) -> None:
        raise ZeroDivisionError("synthetic observer failure")

    with EvidenceWriter(tmp_path, run_id="r-broken", worker="") as writer:
        writer.observe_timings(broken_observer)
        writer.emit("run.start")
        writer.emit("run.end", duration_ms=100)
    assert timing.load(writer.run_dir)["wall_ms"] == 100


def test_offline_repeats_count_exclusive_time_below_individual_cutoff(tmp_path):
    live = Profiler(limit=1)
    with EvidenceWriter(tmp_path, run_id="r-repeats", worker="") as writer:
        writer.observe_timings(live.feed)
        writer.emit("run.start")
        for i in range(2):
            test = f"test_x.py::test_a[{i}]"
            writer.emit("test.start", test=test)
            for event in [
                start("s1"),
                start("s2", 1, intent=f"unique-{i}"),
                end("s2", 100, 1),
                end("s1", 110 + i, children=1),
                start("s3"),
                end("s3", 300, status="fail"),
            ]:
                writer.emit(**{**event, "test": test})
            writer.emit("test.end", test=test, status="failed")
        writer.emit("run.end", duration_ms=900)
    doc = timing.load(writer.run_dir, profile_limit=1)
    assert live.result() == doc["profile"]
    assert doc["profile"]["slow_steps"][0]["status"] == "fail"
    repeats = doc["repeated_steps"]
    assert repeats["groups"] == 1 and repeats["omitted_steps"] == 0
    (row,) = repeats["rows"]
    assert row["count"] == 2 and row["self_ms"] == 21
    assert row["outside_largest_ms"] == 10 and row["max_self_ms"] == 11
    assert row["sample_worker"] == "controller" and row["sample_seq"] > 0
    legacy = {key: value for key, value in doc.items() if key != "repeated_steps"}
    assert "repeated label" not in timing.render(legacy)
    comparison = timing.compare(legacy, doc)
    assert comparison["after"]["repeated_steps"] == repeats
    for report in (doc, comparison):
        rendered = timing.render(report)
        assert "repeated label x2 (ok)  21.0 ms self  10.0 ms excluding largest" in rendered
        assert f"step.end controller seq={row['sample_seq']}" in rendered
        assert "synthetic-private" not in rendered


def test_repeats_report_omissions_and_exclude_invalid_timings():
    from testence._repeated_steps import RepeatedSteps, render_repeats

    repeats = RepeatedSteps()
    profile = summarize(
        [
            start("s1"),
            end("s1", 1),
            start("s2"),
            end("s2", 100, children=1),
            start("s3", variant_id="a"),
            end("s3", 100, variant_id="b"),
            start("s4", intent="x" * 1025),
            end("s4", 100),
            start("s5"),
            end("s5", 100, operation={"method": []}),
            start("s6", target={}),
            end("s6", 100),
            start("s" * 240 + "1"),
            end("s" * 240 + "2", 100),
        ],
        repeated=repeats,
    )
    assert profile["unpaired_or_invalid"] == 1
    result = repeats.result(5)
    assert result == {"groups": 0, "rows": [], "omitted_steps": 5}
    assert "Omitted ok steps: 5" in " ".join(render_repeats(result, 5))


def test_profile_automatic_and_available_via_mcp_and_timing(tmp_path):
    (tmp_path / "test_example.py").write_text(
        """import pytest
import time
from testence.dsl import Actions
@pytest.mark.parametrize('param', [1,2])
def test_example(param, testence_writer, request):
    ex=Actions(object(),testence_writer,request.node.nodeid)
    with ex.step('synthetic-private'):
        assert param > 0
    if param < 0:
        time.sleep(120)
""",
        encoding="utf-8",
    )
    env = {
        **os.environ,
        "TESTENCE_AUTH": "none",
        "TESTENCE_RUN_ID": "r-demo",
        "TESTENCE_RUNS_ROOT": str(tmp_path / "runs"),
        "PYTHONPATH": str(Path(__file__).parents[1] / "src"),
    }
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "test_example.py"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "testence profile (" in result.stdout and "test_example.py:10" in result.stdout
    assert "synthetic-private" not in result.stdout
    run = tmp_path / "runs" / "r-demo"
    (tmp_path / "test_example.py").unlink()
    document = timing.load(run)
    assert document["profile"]["source_candidates"] == 1 and document["profile"]["steps"] == 2
    assert document["profile"]["slow_steps"][0]["line"] == 7
    assert "ex.wait_for" in timing.render(document)
    server = McpServer(tmp_path)
    try:
        rpc = server.handle(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "testence_inspect", "arguments": {"run_dir": "runs/r-demo"}},
            }
        )
        assert rpc and not rpc["result"]["isError"]
        payload = json.loads(rpc["result"]["content"][0]["text"])
        assert payload["profile"] == document["profile"]
        assert payload["execution"] == {"passed": 2}
    finally:
        server.close()
