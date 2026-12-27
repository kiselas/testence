"""An inspection and its timing report describe one fresh, reconciled run."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from testence import application, profiling, timing
from testence.cli import main
from testence.evidence import EvidenceWriter, reconcile
from testence.evidence.writer import ledger_paths
from testence.report import html
from tests.test_combined_comparison import bound
from tests.test_timing_workload import write_run


@pytest.mark.parametrize("mode", [None, "load", "each"])
def test_inspect_timing_uses_one_read_and_one_profile(tmp_path, monkeypatch, mode):
    root = bound(tmp_path, "variants", mode=mode)
    plain = application.inspect_run(root)
    expected = timing.load(root)
    inputs = ledger_paths(root)
    reads = []
    original = Path.read_bytes

    def track(path):
        reads.append(path)
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", track)
    with (
        patch.object(reconcile, "_reconcile", wraps=reconcile._reconcile) as merge,
        patch.object(profiling, "Profiler", wraps=profiling.Profiler) as profiler,
    ):
        report = application.inspect_run(root, include_timing=True)
    assert all(reads.count(path) == 1 for path in inputs)
    assert len(inputs) == (3 if mode else 1)
    assert merge.call_count == profiler.call_count == 1
    assert report == {**plain, "timing": expected}
    assert "timing" not in plain


@pytest.mark.parametrize(
    "fault", ["", "missing", "omitted", "relabeled", "truncated", "skip", "retry", "shortcut"]
)
def test_reports_keep_each_original_outcome(tmp_path, capsys, fault):
    root = write_run(tmp_path, "variants", fault=fault)
    plain = application.inspect_run(root)
    full = timing.load(root)
    args = ["inspect", str(root)]
    assert main(args + ["--timing", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {**plain, "timing": full}
    assert main(args) == 0
    text = capsys.readouterr().out
    assert main(args + ["--timing"]) == 0
    assert capsys.readouterr().out == text + timing.render(full) + "\n"


def test_profile_limits_are_independent_even_with_ties(tmp_path):
    root = write_run(tmp_path, "many", count=12, waits=[{"expect_visible": 1}] * 12)
    report = application.inspect_run(root, include_timing=True)
    short, full = report["profile"], report["timing"]["profile"]
    assert short == application.inspect_run(root)["profile"]
    assert len(short["slow_steps"]) == len(short["operations"]) == 3
    assert len(full["slow_steps"]) == 15
    assert len(full["operations"]) == 12
    short["slow_steps"][0]["self_ms"] = -1
    full["operations"][0]["n"] = 100
    assert full["slow_steps"][0]["self_ms"] == 2
    assert short["operations"][0]["n"] == 1


@pytest.mark.parametrize("fault", ["manifest", "tail", "new_shard"])
def test_next_invocation_detects_damage(tmp_path, fault):
    root = write_run(tmp_path, "saved")
    first = application.inspect_run(root, include_timing=True)
    assert not first["integrity_errors"]
    if fault == "tail":
        with (root / "run.jsonl").open("ab") as stream:
            stream.write(b"{")
    elif fault == "manifest":
        (root / "manifest.json").write_text("{}", encoding="utf-8")
    else:
        (root / "run-gw0.jsonl").write_bytes(b"")
    next_report = application.inspect_run(root, include_timing=True)
    assert next_report["run_status"] == "incomplete"
    assert next_report["integrity_errors"]
    assert next_report["timing"] == timing.load(root)
    assert first["timing"]["polling"]["api_calls"] == 0
    assert next_report["timing"]["polling"]["api_calls"] is None
    assert not first["integrity_errors"]


@pytest.mark.parametrize("fault", ["none", "missing", "duplicate"])
def test_only_physical_ends_can_supply_complete_timing(tmp_path, fault):
    row = dict(
        scope="function",
        name="service",
        setups=1,
        teardowns=1,
        callbacks=1,
        setup_failed=0,
        setup_skipped=0,
        teardown_failed=0,
        teardown_skipped=0,
        setup_ns=1000000,
        teardown_ns=2000000,
    )
    with EvidenceWriter(tmp_path, "clock", worker="") as controller:
        controller.emit("run.start")
        with EvidenceWriter(tmp_path, "clock", worker="gw0") as worker:
            worker.emit("run.start")
            for _ in range({"none": 1, "missing": 0, "duplicate": 2}[fault]):
                worker.emit(
                    "run.end",
                    run_status="passed",
                    exit_code=0,
                    duration_ms=100,
                    fixture_timing=[row],
                )
        controller.emit(
            "run.end", run_status="passed", exit_code=0, duration_ms=150, fixture_timing=[]
        )
    run = controller.run_dir
    report = application.inspect_run(run, include_timing=True)["timing"]
    assert report == timing.load(run)
    assert report["wall_ms"] == 150
    if fault == "none":
        assert report["fixture_timing"]["ms"] == 3
    else:
        assert report["fixture_timing"] is None


@pytest.mark.parametrize("option", ["--compare", "--compare-all", "--compare-variants"])
def test_comparison_cannot_silently_discard_timing(option):
    with pytest.raises(SystemExit) as exc:
        main(["inspect", "after", option, "before", "--timing"])
    assert exc.value.code == 2


def test_bad_input_never_outputs_a_partial_success(tmp_path, capsys):
    (tmp_path / "run.jsonl").write_bytes(b"{broken}\n")
    assert main(["inspect", str(tmp_path), "--timing", "--json"]) == 2
    out, err = capsys.readouterr()
    assert not out and "inspect failed" in err


def test_demo_report_reuses_events_and_still_redacts(tmp_path):
    root = write_run(tmp_path, "demo")
    _, events = application._inspect_snapshot(root)
    baseline = html.render_report(root, tmp_path / "baseline.html")
    with patch.object(html, "load_run", side_effect=AssertionError("duplicate read")):
        actual = html._render_reconciled(events, root, tmp_path / "shared.html")
        assert actual.read_bytes() == baseline.read_bytes()
        events[0]["password"] = "synthetic-only-password"
        html._render_reconciled(events, root, actual)
        assert b"synthetic-only-password" not in actual.read_bytes()
