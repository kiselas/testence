"""Duration-based test ordering under xdist.

xdist hands tests out in collection order. A suite whose slowest tests sit at the end
finishes on one busy worker while the others idle: the classic tail of a parallel run.
Longest-processing-time-first ordering removes most of it, and the durations are
already on disk: every ``test.end`` of earlier runs records ``duration_ms``.

The controller reads the history once and hands it to every worker, so all workers
reorder their collection identically (xdist refuses differing collections). The unit
of order is a module: modules go longest first by their total, and the tests of a
module stay adjacent in the collection. Under load, xdist may still split a
module across workers. Use ``xdist_group`` and loadgroup for worker affinity.
Without history nothing is reordered.
"""

from __future__ import annotations

import json
import math
import statistics
from collections.abc import Callable, Iterable, Sequence
from functools import cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar

if TYPE_CHECKING:
    import pytest

SCHEDULES = ("default", "longest-first", "balanced")
#: Recent runs read for durations, newest first; enough to smooth one slow run.
HISTORY_RUNS = 20
#: Observations of one test kept, newest first; their median is its duration.
OBSERVATIONS = 5

Item = TypeVar("Item")


def xdist_groups(item: pytest.Item) -> list[str]:
    """Keep all declared groups for diagnostics and preflight drift checks."""
    return sorted(
        {
            str(mark.args[0] if mark.args else mark.kwargs.get("name", "default"))
            for mark in item.iter_markers()
            if mark.name == "xdist_group"
        }
    )


@cache
def _single_group_xdist() -> bool:
    try:
        return version("pytest-xdist").startswith("3.6.")
    except PackageNotFoundError:
        return False


def xdist_group_key(item: pytest.Item) -> str | None:
    """Rebuild the exact loadgroup suffix used by the installed worker."""
    names = xdist_groups(item)
    if len(names) > 1 and _single_group_xdist():
        # 3.6 selects the nearest marker. 3.7 introduced composite groups.
        mark = item.get_closest_marker("xdist_group")
        assert mark is not None
        return str(mark.args[0] if mark.args else mark.kwargs.get("name", "default"))
    return "_".join(names) if names else None


def durations_from_history(
    runs_root: Path | str, *, exclude_run: str = "", runs: int = HISTORY_RUNS
) -> dict[str, float]:
    """Median ``duration_ms`` of each test over its recent ``test.end`` events.

    Reads the newest ``runs`` run directories under ``runs_root`` (by modification
    time), skipping ``exclude_run`` (the run being started). Repeated attempts
    (``rerun: true``) and tests that did not run are not durations of the test.
    """
    root = Path(runs_root)
    if not root.is_dir():
        return {}
    directories = [path for path in root.iterdir() if path.is_dir() and path.name != exclude_run]
    directories.sort(key=_mtime, reverse=True)
    seen: dict[str, list[float]] = {}
    for directory in directories[:runs]:
        for ledger in sorted(directory.glob("run*.jsonl")):
            for event in _test_ends(ledger):
                nodeid = event.get("nodeid")
                duration = event.get("duration_ms")
                if (
                    not isinstance(nodeid, str)
                    or not isinstance(duration, (int, float))
                    or isinstance(duration, bool)
                    or not 0 <= duration < 1e15
                ):
                    continue
                if event.get("rerun") or event.get("status") in ("skipped", "not_run"):
                    continue
                observed = seen.setdefault(nodeid, [])
                if len(observed) < OBSERVATIONS:
                    observed.append(float(duration))
    return {nodeid: round(statistics.median(values), 1) for nodeid, values in seen.items()}


def longest_first(
    items: Sequence[Item],
    durations: dict[str, float],
    *,
    nodeid: Callable[[Item], str],
    group: Callable[[Item], str | None] = lambda _item: None,
    prefetch_workers: int = 0,
) -> list[Item]:
    """``items`` with the longest work first; the order of equals is kept.

    A unit is every test of one ``group`` (``xdist_group``), or else every test of one
    module (the node id before ``::``), in collection order; its duration is the sum
    of its tests. A test without history counts as the median known test: neither
    first nor last by accident. Under loadgroup, prefetch_workers opts into
    balancing the initial queue when the units correspond to xdist scopes.
    """
    if not durations:
        return list(items)
    fallback = statistics.median(durations.values())
    units: dict[str, list[Item]] = {}
    for item in items:
        name = group(item)
        module = nodeid(item).split("::", 1)[0]
        units.setdefault(f"group:{name}" if name else f"module:{module}", []).append(item)

    def cost(members: Iterable[Item]) -> float:
        return sum(durations.get(nodeid(member), fallback) for member in members)

    ordered = sorted(units.values(), key=lambda members: -cost(members))
    # loadgroup treats each unmarked item as its own scope. Do not scatter
    # tests from an unmarked module in order to predict that queue.
    if 1 < prefetch_workers < len(ordered) and all(
        name.startswith("group:") or len(members) == 1 for name, members in units.items()
    ):
        ordered = _balance_prefetch(ordered, prefetch_workers, [cost(u) for u in ordered])
    return [item for members in ordered for item in members]


def _balance_prefetch(
    units: list[list[Item]], workers: int, costs: list[float]
) -> list[list[Item]]:
    """Keep long groups first, then fit a second scope into each short queue.

    With reordering disabled xdist 3.8 loadgroup initially takes one scope
    per worker, then one more for workers with at most two pending items.
    This is only an ordering hint. xdist owns assignment and crash handling.
    """
    target = sum(costs) / workers
    if not math.isfinite(target):
        return units
    first = units[:workers]
    pending = list(range(workers, len(units)))
    second = []
    for i, unit in enumerate(first):
        if len(unit) > 2 or not pending:
            continue
        # Find the longest job still below the mean load. If even the
        # shortest job overshoots, choose that one and preserve ties.
        limit = max(target - costs[i], costs[pending[-1]])
        pos = next(j for j, index in enumerate(pending) if costs[index] <= limit)
        second.append(units[pending.pop(pos)])
    return first + second + [units[i] for i in pending]


def _test_ends(ledger: Path) -> Iterable[dict[str, Any]]:
    # Long browser runs contain far more step data than test ends. Filter
    # before decoding and keep at most a single raw event in memory.
    try:
        with ledger.open("rb") as stream:
            for line in stream:
                if b'"test.end"' not in line:
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    continue  # a torn last line of an interrupted run
                if isinstance(event, dict) and event.get("kind") == "test.end":
                    yield event
    except OSError:
        return


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0
