"""Fixture attribution must preserve the real pytest outcome and LIFO cleanup."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest

from testence import timing
from testence.evidence import RUN_ID_ENV
from testence.evidence.reconcile import reconcile_with_ends
from testence.fixture_profile import FixtureTimings
from testence.metrics import load_run
from testence.timing_aggregate import aggregate, load_aggregate
from testence.timing_fixtures import fixture_name, fixture_report
from tests.owned_pytest import run_pytest

SUITE = """
from pathlib import Path
import pytest

def note(s):
    with Path("order.txt").open("a") as out:
        print(s,file=out)

@pytest.fixture(scope="module",params=["private-parameter-a","private-parameter-b"],ids=["a","b"])
def service(request):
    note("start")
    request.addfinalizer(lambda:note("last"))
    yield "private-value"
    note("stop")

@pytest.fixture
def dynamic():
    yield 1

@pytest.fixture
def selected(request):
    result=request.getfixturevalue("dynamic")
    request.addfinalizer(lambda:note("clean"))
    yield result

def test_one(service,selected):
    assert selected==1

def test_two(service):
    pass
"""


def replay(root: Path, source: str, *args: str) -> tuple[Path, int, str]:
    (root / "test_costs.py").write_text(source, encoding="utf-8")
    (root / "testence.json").write_text('{"project_id":"costs","base_url":"http://127.0.0.1:1"}')
    env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    env.pop(RUN_ID_ENV, None)
    env.pop("PYTEST_XDIST_WORKER", None)
    env["PYTHONPATH"] = str(Path(__file__).parents[1] / "src")
    result = run_pytest(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "testence.pytest_plugin",
            "--testence-headless",
            "-q",
            *args,
        ],
        cwd=root,
        env=env,
    )
    assert result.returncode in (0, 1), result.stdout + result.stderr
    (run,) = (root / "runs").iterdir()
    return run, result.returncode, result.stdout


@pytest.mark.parametrize("enabled", [False, True])
def test_sharing_dynamic_finalizers_and_default(tmp_path, enabled):
    args = ["--testence-fixture-timing"] if enabled else []
    run, code, _ = replay(tmp_path, SUITE, *args)
    assert code == 0
    assert (tmp_path / "order.txt").read_text().splitlines() == [
        "start",
        "clean",
        "stop",
        "last",
    ] * 2
    end = next(e for e in load_run(run) if e["kind"] == "run.end")
    normal = timing.load(run)
    aggregate = load_aggregate(run)
    if not enabled:
        assert "fixture_timing" not in end
        assert normal.get("fixture_timing") is aggregate.get("fixture_timing") is None
        return
    assert "private-" not in json.dumps(end["fixture_timing"])
    detail = normal["fixture_timing"]
    fixtures = {r["name"]: r for r in detail["by_fixture"]}
    assert fixtures["service"]["scope"] == "module"
    assert fixtures["service"]["setups"] == fixtures["service"]["teardowns"] == 2
    assert fixtures["service"]["callbacks"] == 4
    assert fixtures["selected"]["setups"] == fixtures["dynamic"]["teardowns"] == 2
    assert aggregate["fixture_timing"] == {k: v for k, v in detail.items() if k != "by_fixture"}
    assert "service" not in json.dumps(aggregate["fixture_timing"])
    assert "service" in timing.render(normal)
    assert "service" in timing.render(timing.compare(normal, normal))


def test_failed_setup_cleanup_and_skip(tmp_path):
    source = (
        SUITE.split("@pytest.fixture(scope=")[0]
        + """
@pytest.fixture
def bad_setup(request):
    request.addfinalizer(lambda:note("cleaned"))
    raise ValueError("setup sentinel")

@pytest.fixture
def bad_exit(request):
    def late():
        note("late")
        raise ValueError("second failure")
    request.addfinalizer(late)
    yield
    note("early")
    raise RuntimeError("cleanup sentinel")

@pytest.fixture
def absent():
    pytest.skip("fixture unavailable")

def test_bad_setup(bad_setup): pass
def test_bad_exit(bad_exit): pass
def test_skipped(absent): pass
"""
    )
    run, code, out = replay(tmp_path, source, "--testence-fixture-timing")
    assert (
        code == 1
        and "setup sentinel" in out
        and "cleanup sentinel" in out
        and "second failure" in out
    )
    assert (tmp_path / "order.txt").read_text().splitlines() == ["cleaned", "early", "late"]
    rows = {r["name"]: r for r in timing.load(run)["fixture_timing"]["by_fixture"]}
    assert rows["bad_setup"]["setup_failed"] == rows["bad_setup"]["teardowns"] == 1
    assert rows["bad_exit"]["teardown_failed"] == rows["bad_exit"]["teardowns"] == 1
    assert rows["bad_exit"]["callbacks"] == 2
    assert rows["absent"]["setup_skipped"] == 1
    assert rows["absent"]["teardowns"] == 0


class Request:
    def __init__(self, name, scope="function"):
        self.scope = scope
        self.fixturename = name
        self.stack = []

    def addfinalizer(self, finalizer):
        self.stack.append(finalizer)

    def finish(self):
        while self.stack:
            self.stack.pop()()


def test_exclusive_time_nested_fixture_and_finalizers():
    # 0..15 setup contains 2..12. 20..50 cleanup contains 22..39.
    ticks = iter([0, 2, 12, 15, 20, 22, 39, 50])
    profiler = FixtureTimings(clock=lambda: next(ticks) * 1_000_000)
    outer = Request("shared", "module")
    child = Request("child")
    setup = profiler.pytest_fixture_setup(outer)
    next(setup)
    nested = profiler.pytest_fixture_setup(child)
    next(nested)
    child.addfinalizer(lambda: None)
    with pytest.raises(StopIteration):
        nested.send(1)
    with pytest.raises(StopIteration):
        setup.send(2)
    assert profiler.snapshot() is None
    outer.addfinalizer(child.finish)
    outer.finish()
    assert "addfinalizer" not in vars(outer)
    result = fixture_report([profiler.snapshot()], complete=True, names=True)
    assert result is not None
    by_name = {r["name"]: r for r in result["by_fixture"]}
    assert result["ms"] == 45
    assert by_name["shared"]["setup_ms"] == 5
    assert by_name["shared"]["teardown_ms"] == 13
    assert by_name["child"]["setup_ms"] == 10
    assert by_name["child"]["teardown_ms"] == 17


def sample():
    return dict(
        name="customer_database",
        scope="session",
        setups=2,
        teardowns=1,
        callbacks=3,
        setup_ns=1_000_000,
        teardown_ns=500_000,
        setup_failed=1,
        setup_skipped=0,
        teardown_failed=0,
        teardown_skipped=1,
    )


_INVALID_FIXTURES: list[dict[str, object]] = [
    {"name": None},
    {"scope": "account-123"},
    {"setup_ns": -1},
    {"setup_ns": True},
    {"teardown_ns": 2**80},
    {"callbacks": 0},
    {"teardowns": 0, "teardown_skipped": 0},
    {"teardowns": 3},
    {"setup_skipped": 2},
    {"teardown_failed": 1},
]


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        [None],
        [sample(), sample()],
        *[[dict(sample(), **override)] for override in _INVALID_FIXTURES],
    ],
)
def test_bad_shard_cannot_produce_a_partial_total(bad):
    assert fixture_report([[sample()], bad], complete=True) is None


def test_totals_do_not_leak_names_or_report_complete_when_missing():
    shards = [[sample()], [sample()], []]
    assert fixture_report(shards, complete=False) is None
    total = fixture_report(shards, complete=True)
    assert total is not None
    assert total["ms"] == 3 and total["setups"] == 4 and total["callbacks"] == 6
    assert total["by_scope"][0]["teardown_skipped"] == 2
    assert "customer_database" not in json.dumps(total)
    assert fixture_name("email@example.com") == fixture_name("bad\\nlabel") == "<other>"


def test_parallel_worker_summaries_exclude_controller_and_fixture_labels():
    events: list[dict[str, Any]] = [
        dict(kind="run.start", worker=w) for w in ("controller", "gw0", "gw1")
    ]
    for worker in ("gw0", "gw1"):
        events.append(
            dict(kind="run.end", worker=worker, fixture_timing=[sample()], duration_ms=80)
        )
    events.append(dict(kind="run.end", worker="controller", fixture_timing=[], duration_ms=100))
    result = aggregate(events)
    assert result["fixture_timing"]["ms"] == 3
    assert all(w["fixture_timing"]["ms"] == 1.5 for w in result["workers"])
    assert "customer_database" not in json.dumps(result)
    assert aggregate(events[:-1])["fixture_timing"] is None
    del events[3]["fixture_timing"]
    assert aggregate(events)["fixture_timing"] is None


@pytest.mark.parametrize("fault", ["none", "missing", "duplicate", "missing_fixtures"])
def test_timing_keeps_raw_worker_ends_even_when_controller_supplies_wall_time(
    tmp_path, monkeypatch, fault
):
    starts = [dict(kind="run.start", worker=w) for w in ("controller", "gw0", "gw1")]
    ends = [
        dict(
            kind="run.end",
            worker="gw1",
            run_status="failed",
            duration_ms=70,
            fixture_timing=[sample()],
        ),
        dict(
            kind="run.end",
            worker="controller",
            run_status="passed",
            duration_ms=100,
            fixture_timing=[],
        ),
        dict(
            kind="run.end",
            worker="gw0",
            run_status="passed",
            duration_ms=80,
            fixture_timing=[sample()],
        ),
    ]
    if fault == "missing":
        ends.pop()
    elif fault == "duplicate":
        ends.append(ends[-1].copy())
    elif fault == "missing_fixtures":
        del ends[-1]["fixture_timing"]
    raw = starts + ends
    snapshot = json.dumps(raw)
    monkeypatch.setattr("testence.metrics.read_raw_run", lambda path: raw)

    logical, shards = reconcile_with_ends(raw)
    assert shards == ends
    assert logical[-1]["run_status"] == "failed"
    assert logical[-1]["worker"] == "controller"
    for include in (False, True):
        report = timing.load(tmp_path, include_workload=include)
        assert report["wall_ms"] == 100
        assert report["profile"]["run_end_seen"] is True
        if fault == "none":
            assert report["fixture_timing"]["ms"] == 3
        else:
            assert report["fixture_timing"] is None
        if include:
            issues = report["workload"]["issues"]
            assert "unsuccessful_run" in issues
            assert ("incomplete_shards" in issues) == (fault in {"missing", "duplicate"})
    assert json.dumps(raw) == snapshot


def test_synthetic_end_never_becomes_a_worker_receipt():
    assert reconcile_with_ends([]) == ([], [])
    logical, shards = reconcile_with_ends([dict(kind="run.start", worker="controller")])
    assert not shards
    assert logical[-1]["kind"] == "run.end"
    assert logical[-1]["run_status"] == "incomplete"


@pytest.mark.parametrize("fault", ["none", "ledger.damage", "worker.crash", "unknown_worker"])
def test_legacy_controller_end_does_not_hide_damage(tmp_path, monkeypatch, fault):
    raw: list[dict[str, Any]] = [{"kind": "run.start", "worker": "controller"}]
    if fault == "unknown_worker":
        raw.append(dict(kind="run.end", worker="gw8", fixture_timing=[]))
    elif fault != "none":
        raw.append(dict(kind=fault, worker="controller", crashed_worker="gw8"))
    raw.append(dict(kind="run.end", duration_ms=80, fixture_timing=[sample()], run_status="passed"))
    monkeypatch.setattr("testence.metrics.read_raw_run", lambda path: raw)

    report = timing.load(tmp_path, include_workload=True)
    if fault == "none":
        assert report["fixture_timing"]["ms"] == 1.5
    else:
        assert report["fixture_timing"] is None
        issue = "incomplete_shards" if fault == "unknown_worker" else "incomplete_run"
        assert issue in report["workload"]["issues"]
