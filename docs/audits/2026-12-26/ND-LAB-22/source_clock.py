"""Measure source lookup inside each full UI cycle, keeping the caller frame correct."""

import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

import cycle

from testence import oracle


def profile(path, baseline, n):
    calls = []
    data = []
    run = cycle.run

    def timed(fn, arm):
        def measured(depth=2):
            start = perf_counter_ns()
            location = fn(depth + 1)
            calls.append((arm, (perf_counter_ns() - start) / 1e6))
            return location

        return measured

    def record(*args):
        calls.clear()
        row = run(*args)
        assert len(calls) == (32 if row["fault"] == "wrong-ui" else 33)
        assert all(arm == row["arm"] for arm, elapsed in calls)
        row["sources"] = sum(t for _, t in calls)
        row["preview_sources"] = sum(t for _, t in calls[1:31])
        data.append(row)
        return row

    with (
        patch.object(cycle, "run", record),
        patch.object(baseline, "_source_location", timed(baseline._source_location, 0)),
        patch.object(oracle, "_source_location", timed(oracle._source_location, 1)),
    ):
        cycle.measure(path, baseline, n)
    assert data == cycle.lines(path / "cycles.jsonl")
    report(data)


def report(rows):
    for key in ("sources", "preview_sources", "checks", "cycle"):
        a, b = [
            [r[key] for r in rows if r["arm"] == arm and r["fault"] == "ok" and r["i"] >= 0]
            for arm in (0, 1)
        ]
        diff = [y - x for x, y in zip(a, b, strict=True)]
        print(
            key,
            "median",
            [round(median(t), 3) for t in (a, b)],
            "paired ms",
            round(median(diff), 3),
            "delta %",
            round(100 * sum(diff) / sum(a), 3),
            "faster",
            sum(v < 0 for v in diff),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(root))
    import baseline

    size = int(sys.argv[3])
    assert size in (2, 100)
    profile(root / sys.argv[2], baseline, size)
