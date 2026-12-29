"""Paired wall times and per-attempt phases, including cold starts and the last five."""

import json
import math
import statistics
import sys
from pathlib import Path

from proof import inspect
from scale import CHANNELS, PAIRS, SIZES

from testence.timing import compare

median = statistics.median


def paired(a, b):
    delta = [x - y for x, y in zip(a, b, strict=True)]
    return dict(
        full=median(a),
        shell=median(b),
        gain=median(delta),
        wins=sum(d > 0 for d in delta),
        total_full=sum(a),
        total_shell=sum(b),
        deltas=delta,
    )


def display(label, values):
    print(label, *[round(values[k], 3) for k in ("full", "shell", "gain", "wins")])


def split(rows):
    yield "first", [r for r in rows if r["position"] == 1]
    yield "later", [r for r in rows if r["position"] > 1]
    if any(r["position"] > 12 for r in rows):
        last = [r for r in rows if r["left"] < 5]
        assert all(r["position"] > 1 for r in last)
        yield "last5", last


def stats(block):
    result = {}
    for phase, rows in split(block):
        if phase == "last5":
            assert len(rows) == 20
        result[phase] = {
            key: median(r[key] for r in rows)
            for key in (
                "attempt",
                "setup",
                "call",
                "teardown",
                "page",
                "context",
                "nav",
                "clicks",
                "checks",
                "close",
            )
        }
    return result


def detail(rows):
    print(
        "teardown, last test vs rest",
        *[
            median(r["teardown"] for r in rows if (r["left"] == 0) == last)
            for last in (True, False)
        ],
    )
    for group, pick in split(rows):
        print(
            group,
            "button medians",
            [round(median(r["buttons"][i] for r in pick), 3) for i in range(4)],
        )
        print(group, len(pick), end=" ")
        for key in ("page", "clicks", "attempt"):
            vals = sorted(r[key] for r in pick)
            print(
                key,
                [
                    round(median(vals), 3),
                    round(vals[math.ceil(0.95 * len(vals)) - 1], 3),
                    round(vals[-1], 3),
                ],
                end=" ",
            )
        print("buttons >=300", [sum(r["buttons"][i] >= 300 for r in pick) for i in range(4)])


def analyze(root):
    times = json.loads((root / "times.json").read_bytes())
    assert len(times) == len(CHANNELS) * len(SIZES) * PAIRS and min(times.values()) > 0
    all_runs = {}
    for n in SIZES:
        print(n, "full / shell / paired saving / shell wins")
        ref = None
        records = {c: [] for c in CHANNELS}
        for i in range(PAIRS):
            reports = []
            for channel in CHANNELS:
                path = root / f"p{i}-{n}-{channel}"
                rows, metrics, work, timing = inspect(path, n, channel)
                if ref is None:
                    ref = work
                assert work == ref, path
                reports.append(timing)
                metrics["wall"] = times[path.name]
                records[channel].append(dict(metrics=metrics, rows=rows, stats=stats(rows)))
            result = compare(*reports)["workload"]
            assert result["wall_change_pct"] is not None, result["differences"]
        all_runs[n] = records
        for key in ("wall", "pytest", "through", "startup", "shutdown"):
            values = [[r["metrics"][key] for r in group] for group in records.values()]
            if key in ("startup", "shutdown"):
                values = [[median(row) for row in group] for group in values]
            result = paired(*values)
            display(key, result)
            if key == "wall":
                print(
                    "totals",
                    result["total_full"],
                    result["total_shell"],
                    "percent saved",
                    100 * (1 - result["total_shell"] / result["total_full"]),
                    "deltas",
                    result["deltas"],
                )
        for group, phases in records["full"][0]["stats"].items():
            for phase in phases:
                display(
                    group + "." + phase,
                    paired(
                        *[[r["stats"][group][phase] for r in runs] for runs in records.values()]
                    ),
                )
        for channel, runs in records.items():
            print(channel, "pooled median / p95 / max, ms")
            detail([row for r in runs for row in r["rows"]])
            print(
                "peak (ms, pair, worker, number, position, steps)",
                max(
                    (
                        max(row["buttons"]),
                        i,
                        row["worker"],
                        row["number"],
                        row["position"],
                        row["buttons"],
                    )
                    for i, run in enumerate(runs)
                    for row in run["rows"]
                ),
            )
    display(
        "96 minus 12, s",
        paired(
            *[
                [
                    large["metrics"]["wall"] - small["metrics"]["wall"]
                    for small, large in zip(
                        all_runs[12][channel], all_runs[96][channel], strict=True
                    )
                ]
                for channel in CHANNELS
            ]
        ),
    )
    (root / "summary.json").write_text(json.dumps(all_runs, indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    analyze(Path(sys.argv[1]))
