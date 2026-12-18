"""``--testence-schedule longest-first``: the slowest tests start first under xdist.

xdist hands tests out in collection order, so a slow test collected last becomes the
tail of a parallel run. The durations of earlier runs are on disk, in every
``test.end``; the controller reads them and every worker orders its collection by
them, longest first, keeping an ``xdist_group`` together.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from testence.evidence import RUN_ID_ENV
from testence.schedule import durations_from_history, longest_first
from tests.owned_pytest import run_pytest

ROOT = Path(__file__).parents[1]

pytest.importorskip("xdist")


@pytest.mark.parametrize(
    ("installed", "suffix"),
    [("3.6.1", "z"), ("3.7.0", "a_z"), ("3.8.0", "a_z")],
)
def test_group_identity_uses_the_installed_scheduler(monkeypatch, installed, suffix):
    from testence import schedule
    from testence.pytest_plugin import _test_id

    markers = [pytest.mark.xdist_group(name="z").mark, pytest.mark.xdist_group("a").mark]
    original = "test_group.py::test_order[value@z]"
    item = SimpleNamespace(
        nodeid=original + "@" + suffix,
        iter_markers=lambda: iter(markers),
        get_closest_marker=lambda name: markers[0],
    )
    monkeypatch.setattr(schedule, "version", lambda name: installed)
    schedule._single_group_xdist.cache_clear()
    try:
        assert schedule.xdist_groups(item) == ["a", "z"]
        assert schedule.xdist_group_key(item) == suffix
        assert _test_id(item) == original
        item.nodeid = original + "@unrelated"
        assert _test_id(item) == item.nodeid
    finally:
        schedule._single_group_xdist.cache_clear()


def _history(runs: Path, run_id: str, durations: dict[str, float], **extra: Any) -> None:
    directory = runs / run_id
    directory.mkdir(parents=True)
    lines = [
        json.dumps({"kind": "test.end", "nodeid": nodeid, "duration_ms": ms, **extra})
        for nodeid, ms in durations.items()
    ]
    (directory / "run.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_durations_are_the_median_of_recent_runs(tmp_path):
    _history(tmp_path, "r1", {"t.py::a": 100, "t.py::b": 10})
    _history(tmp_path, "r2", {"t.py::a": 300})
    _history(tmp_path, "r3", {"t.py::a": 200})
    _history(tmp_path, "r4", {"t.py::b": 9_999}, rerun=True)
    _history(tmp_path, "current", {"t.py::b": 9_999})
    durations = durations_from_history(tmp_path, exclude_run="current")
    assert durations == {"t.py::a": 200.0, "t.py::b": 10.0}


def test_history_streams_over_torn_utf8_and_invalid_durations(tmp_path, monkeypatch):
    _history(
        tmp_path,
        "r1",
        {
            "valid": 33,
            "negative": -1,
            "boolean": True,
            "infinite": float("inf"),
            "nan": float("nan"),
        },
    )
    ledger = tmp_path / "r1" / "run.jsonl"
    with ledger.open("ab") as stream:
        stream.write(b'{"kind":"note","text":"test.end"}\n')
        stream.write(b'{"kind":"test.end","nodeid":"broken-\xe2')
    monkeypatch.setattr(
        Path, "read_text", lambda *_a, **_k: pytest.fail("do not materialize ledgers")
    )
    assert durations_from_history(tmp_path) == {"valid": 33.0}


def test_prefetch_fits_followup_to_the_lightest_queue_without_splitting_groups():
    # xdist does not request another scope up front for groups larger than two.
    groups = {"a1": "a", "a2": "a", "b1": "b", "b2": "b", "b3": "b"}
    costs = {"a1": 50, "a2": 50, "b1": 25, "b2": 25, "b3": 25, "c": 45, "d": 32, "e": 20, "f": 2}
    items = list(reversed(costs))
    result = longest_first(items, costs, nodeid=str, group=groups.get, prefetch_workers=3)
    assert result == ["a2", "a1", "b3", "b2", "b1", "c", "f", "d", "e"]
    assert items == list(reversed(costs))
    assert longest_first(items, {}, nodeid=str, group=groups.get, prefetch_workers=3) == items


def test_prefetch_preserves_unmarked_module_order_and_equal_cost_ties():
    items = ["a::one", "a::two", "b", "c", "d", "e", "f"]
    costs = dict(zip(items, [40, 40, 60, 55, 40, 12, 10], strict=True))
    assert longest_first(items, costs, nodeid=str, prefetch_workers=2) == items
    ties = ["a", "b", "c", "d", "e", "f"]
    assert longest_first(ties, dict.fromkeys(ties, 10), nodeid=str, prefetch_workers=2) == ties


def test_longest_first_orders_modules_and_groups_keeping_their_tests_together():
    items = ["fast::a", "fast::b", "pair::e", "slow::d", "slow::x", "pair::f", "mid::m"]
    durations = {
        "fast::a": 10,
        "fast::b": 10,
        "slow::d": 300,
        "slow::x": 10,
        "pair::e": 100,
        "pair::f": 100,
        "mid::m": 20,
    }
    groups = {"pair::e": "pair", "pair::f": "pair"}
    ordered = longest_first(items, durations, nodeid=str, group=groups.get)
    # Units by total: slow 310, the pair 200, fast 20 = mid 20 (collection order).
    assert ordered == ["slow::d", "slow::x", "pair::e", "pair::f", "fast::a", "fast::b", "mid::m"]
    assert longest_first(items, {}, nodeid=str) == items


SUITE = """
import time

import pytest


def test_a_quick(testence_settings):
    time.sleep(0.05)


def test_b_quick(testence_settings):
    time.sleep(0.05)


def test_c_quick(testence_settings):
    time.sleep(0.05)


@pytest.mark.xdist_group("pair")
def test_e_pair(testence_settings):
    time.sleep(0.05)


@pytest.mark.xdist_group("pair")
def test_f_pair(testence_settings):
    time.sleep(0.05)
"""


def _run(project: Path, *args: str) -> tuple[Any, list[dict[str, Any]]]:
    env = os.environ.copy()
    env.pop(RUN_ID_ENV, None)
    env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONPATH=str(ROOT / "src"))
    result = run_pytest(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "testence.pytest_plugin",
            "-p",
            "xdist.plugin",
            "--rootdir",
            str(project),
            "-p",
            "no:cacheprovider",
            "-p",
            "no:randomly",
            "-q",
            *args,
        ],
        cwd=project,
        env=env,
        timeout=300,
    )
    events: list[dict[str, Any]] = []
    newest = max((project / "runs").iterdir(), key=lambda path: path.stat().st_mtime)
    for ledger in newest.glob("run*.jsonl"):
        events += [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    return result, events


def _first_started(events: list[dict[str, Any]]) -> dict[str, str]:
    """The first test each worker started."""
    first: dict[str, tuple[int, str]] = {}
    for event in events:
        if event["kind"] == "test.start":
            worker = event["worker"]
            if worker not in first or event["seq"] < first[worker][0]:
                first[worker] = (event["seq"], event["test"].rsplit("::", 1)[-1])
    return {worker: name for worker, (_seq, name) in first.items()}


SLOW = """
import time


def test_w_quick(testence_settings):
    time.sleep(0.05)


def test_d_slow(testence_settings):
    time.sleep(0.3)
"""


def _project(tmp_path: Path) -> Path:
    """Two modules: the slow one is collected last."""
    project = tmp_path / "suite"
    project.mkdir()
    (project / "test_sched.py").write_text(SUITE.lstrip(), encoding="utf-8")
    (project / "test_zslow.py").write_text(SLOW.lstrip(), encoding="utf-8")
    return project


def test_longest_first_starts_the_slowest_test_first(tmp_path):
    project = _project(tmp_path)
    _history(
        project / "runs",
        "earlier",
        {
            "test_sched.py::test_a_quick": 50,
            "test_sched.py::test_b_quick": 50,
            "test_sched.py::test_c_quick": 50,
            "test_sched.py::test_e_pair": 50,
            "test_sched.py::test_f_pair": 50,
            "test_zslow.py::test_w_quick": 50,
            "test_zslow.py::test_d_slow": 3_000,
        },
    )
    result, events = _run(project, "-n", "2", "--testence-schedule", "longest-first")
    assert result.returncode == 0, result.stdout + result.stderr
    # The slow module, collected last, starts first, in its own order, on one worker.
    assert "test_w_quick" in _first_started(events).values()
    workers = {
        event["test"].rsplit("::", 1)[-1]: event["worker"]
        for event in events
        if event["kind"] == "test.start"
    }
    assert workers["test_w_quick"] == workers["test_d_slow"]


def test_longest_first_keeps_an_xdist_group_on_one_worker(tmp_path):
    project = _project(tmp_path)
    _history(
        project / "runs",
        "earlier",
        {
            "test_sched.py::test_a_quick": 50,
            "test_zslow.py::test_d_slow": 300,
            "test_sched.py::test_e_pair": 2_000,
            "test_sched.py::test_f_pair": 2_000,
        },
    )
    result, events = _run(
        project,
        "-n",
        "2",
        "--dist",
        "loadgroup",
        "--testence-schedule",
        "longest-first",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    workers = {
        event["test"].rsplit("::", 1)[-1]: event["worker"]
        for event in events
        if event["kind"] == "test.start"
    }
    assert workers["test_e_pair"] == workers["test_f_pair"]
    assert "test_e_pair" in _first_started(events).values()


def test_another_dist_mode_is_refused(tmp_path):
    project = _project(tmp_path)
    result = run_pytest(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "testence.pytest_plugin",
            "-p",
            "xdist.plugin",
            "--rootdir",
            str(project),
            "-q",
            "-n",
            "2",
            "--dist",
            "loadfile",
            "--testence-schedule",
            "longest-first",
        ],
        cwd=project,
        env={
            **os.environ,
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTHONPATH": str(ROOT / "src"),
        },
        timeout=120,
    )
    assert result.returncode != 0
    assert "works with --dist load or loadgroup" in result.stdout + result.stderr


@pytest.mark.parametrize("with_history", [True, False])
def test_balanced_rejects_split_groups_before_any_body(tmp_path, with_history):
    project = _project(tmp_path)
    (project / "conftest.py").write_text(
        'from pathlib import Path\ndef pytest_runtest_setup(item):\n    Path("started").touch()\n'
    )
    if with_history:
        _history(project / "runs", "earlier", {"test_sched.py::test_e_pair": 300})
    result = run_pytest(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "testence.pytest_plugin",
            "-p",
            "xdist.plugin",
            "--rootdir",
            str(project),
            "-q",
            "-n",
            "2",
            "--dist",
            "load",
            "--testence-schedule",
            "balanced",
        ],
        cwd=project,
        env={**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTHONPATH": str(ROOT / "src")},
        timeout=120,
    )
    output = result.stdout + result.stderr
    assert (
        result.returncode != 0
        and "requires --dist loadgroup" in output
        and "INTERNALERROR" not in output
    )
    assert not (project / "started").exists()


@pytest.mark.parametrize(
    "schedule,history,chunk,expected",
    [
        ("balanced", True, None, 1),
        ("balanced", True, 7, 7),
        ("balanced", False, None, None),
        ("longest-first", True, None, None),
        ("default", True, None, None),
    ],
)
def test_load_cap_is_opt_in_and_respects_user_configuration(
    tmp_path, monkeypatch, schedule, history, chunk, expected
):
    from testence import pytest_plugin

    if history:
        _history(tmp_path, "prior", {"some.py::test_slow": 100})
    config = SimpleNamespace(
        option=SimpleNamespace(dist="load", maxschedchunk=chunk),
        stash={},
        getoption=lambda *a, **kw: schedule,
    )
    monkeypatch.setattr(
        pytest_plugin, "_settings_from_config", lambda _: SimpleNamespace(runs_root=tmp_path)
    )
    pytest_plugin._plan_schedule(config)
    assert config.option.maxschedchunk == expected


def test_balanced_live_groups_are_whole_and_ordered(tmp_path):
    project = _project(tmp_path)
    _history(
        project / "runs",
        "earlier",
        {
            "test_sched.py::test_e_pair": 1000,
            "test_sched.py::test_f_pair": 1000,
            "test_zslow.py::test_d_slow": 100,
            "test_sched.py::test_a_quick": 5,
            "test_sched.py::test_b_quick": 5,
            "test_sched.py::test_c_quick": 5,
        },
    )
    result, events = _run(
        project, "-n", "2", "--dist", "loadgroup", "--testence-schedule", "balanced"
    )
    assert result.returncode == 0, result.stdout + result.stderr
    started = [e for e in events if e["kind"] == "test.start"]
    pair = [e for e in started if e["nodeid"].endswith("_pair")]
    assert len({e["worker"] for e in pair}) == 1
    assert [e["nodeid"] for e in pair] == [
        "test_sched.py::test_e_pair",
        "test_sched.py::test_f_pair",
    ]
    assert len(started) == len({e["nodeid"] for e in started}) == 7
