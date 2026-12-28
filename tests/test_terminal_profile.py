"""Controller diagnostics must keep the distinction between physical and logical ends."""

from types import SimpleNamespace

import pytest

from testence import pytest_plugin
from testence._terminal_profile import terminal_profile
from testence.evidence import EvidenceWriter
from testence.evidence.reconcile import reconcile_events
from testence.profiling import summarize


def _rows():
    return [
        {"kind": "run.start", "worker": "controller"},
        {"kind": "run.start", "worker": "gw0"},
        {"kind": "collection.end", "worker": "gw0", "xdist_workers": 1},
        {"kind": "test.start", "test": "case", "worker": "gw0"},
        {"kind": "step.start", "test": "case", "worker": "gw0", "step": "open"},
        {"kind": "step.end", "test": "case", "worker": "gw0", "step": "open", "duration_ms": 12},
        {
            "kind": "test.waits",
            "test": "case",
            "worker": "gw0",
            "ops": 1,
            "waited_ms": 8,
            "by_op": {"click": {"n": 1, "ms": 8}},
        },
        {"kind": "test.end", "test": "case", "worker": "gw0", "status": "failed"},
        {"kind": "run.end", "worker": "gw0", "run_status": "failed", "duration_ms": 20},
        {"kind": "run.end", "worker": "controller", "run_status": "failed", "duration_ms": 30},
    ]


def _check_partial(raw):
    expected = summarize(reconcile_events(raw), limit=3)
    profile, lines = terminal_profile(raw, include_waits=True)
    assert profile == expected
    assert profile["slow_steps"][0]["self_ms"] == 12
    assert len(lines) == 1 and "Wait totals withheld" in lines[0]
    assert "engine operations" not in lines[0]


@pytest.mark.parametrize("kind", ["run.start", "run.end"])
@pytest.mark.parametrize("owner", ["controller", "gw0"])
@pytest.mark.parametrize("copies", [0, 2])
def test_each_participant_needs_one_physical_pair(kind, owner, copies):
    rows = _rows()
    row = next(e for e in rows if e["kind"] == kind and e["worker"] == owner)
    i = rows.index(row)
    rows[i : i + 1] = [row.copy() for _ in range(copies)]
    _check_partial(rows)


@pytest.mark.parametrize("count", [2, True, 0, None])
def test_worker_missing_entirely_or_invalid_count(count):
    rows = _rows()
    rows[2]["xdist_workers"] = count
    _check_partial(rows)


@pytest.mark.parametrize(
    "extra",
    [
        {"kind": "worker.crash", "crashed_worker": "gw0"},
        {"kind": "note", "worker": "gw1"},
        {"kind": "ledger.damage"},
        {"kind": "collection.end", "nodeids": ["missing"]},
        {"kind": "collection.end", "selected": -1},
    ],
)
def test_damage_or_synthetic_outcome_keeps_only_diagnostics(extra):
    rows = _rows()
    rows.insert(3, extra)
    _check_partial(rows)


def test_failed_case_preserves_balanced_waits_and_live_waits_are_not_duplicated():
    expected = summarize(reconcile_events(_rows()), limit=3)
    profile, lines = terminal_profile(_rows(), include_waits=True)
    assert profile == expected
    assert len(lines) == 1 and "unknown 8.0 ms x1" in lines[0]
    assert terminal_profile(_rows(), include_waits=False) == (expected, [])


def test_bad_partition_and_incomplete_worker_are_not_hidden_by_failed_run():
    rows = _rows()
    rows[6]["ops"] = 2
    _check_partial(rows)
    rows = _rows()
    rows[-1]["run_status"] = "incomplete"
    _check_partial(rows)


@pytest.mark.parametrize("complete", [True, False])
def test_terminal_hook_uses_worker_boundaries(tmp_path, monkeypatch, complete):
    with EvidenceWriter(tmp_path, run_id="shards", worker="") as controller:
        controller.emit("run.start")
        with EvidenceWriter(tmp_path, run_id="shards", worker="gw0") as worker:
            worker.emit("run.start")
            worker.emit("test.start", test="case")
            worker.emit(
                "test.waits", test="case", ops=1, waited_ms=8, by_op={"click": {"n": 1, "ms": 8}}
            )
            worker.emit("test.end", test="case", status="failed", duration_ms=12)
            if complete:
                worker.emit("run.end", run_status="failed", duration_ms=20)
        controller.emit("run.end", run_status="failed", duration_ms=30)

    monkeypatch.setattr(pytest_plugin, "_RUN_WAITS", [])
    writer = SimpleNamespace(active=True, worker="", run_dir=controller.run_dir)
    state = SimpleNamespace(writer=writer, profiler=None)
    config = SimpleNamespace(stash={pytest_plugin._LIFECYCLE_KEY: state})
    lines: list[str] = []
    pytest_plugin.pytest_terminal_summary(SimpleNamespace(config=config, write_line=lines.append))
    output = "\n".join(lines)
    assert "profile unavailable" not in output
    assert ("Wait totals withheld" in output) is not complete
    assert ("unknown 8.0 ms x1" in output) is complete
