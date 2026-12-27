"""Explain the duration of a click without subtracting unrelated clock readings."""

import json
import math
import statistics
import sys
from pathlib import Path

from experiment import CHANNELS, HERE, SCHEDULE, SEQUENCES, N
from proof import inspect

from testence.timing import compare

sys.path.insert(0, str(HERE.parent / "ND-LAB-51"))
from report import click_trace  # noqa: E402

PARTS = ("host", "fingerprint", "pipe", "seek", "states", "until_mouse", "mouse", "finish")
median = statistics.median


def timeline(py, node, rows):
    calls = py["calls"]
    indices = [i for i, c in enumerate(calls) if c[1] == "click"]
    assert len(node["network"]) * 2 == len(rows)
    for j, (index, r) in enumerate(zip(indices, rows, strict=True)):
        key, _, start, _, stop = calls[index]
        assert key == r["rpc_id"] and stop - start == r["wire"]
        _, method, begin, _, end = calls[index + 1]
        assert method == "getAttribute" and stop <= begin <= end
        r["fingerprint"] = end - begin
        r["host"] = r["step"] - r["wire"] - r["fingerprint"]
        assert r["host"] >= -0.1
        if j % 4 == 3:
            req, resp = node["network"][2 * (j // 4) : 2 * (j // 4) + 2]
            # Require delivery before the last UI observation of this order.
            observations = []
            for _, method, _, done in node["calls"][index + 2 :]:
                if method in ("close", "newContext", "click", "goto"):
                    break
                if method == "evaluateExpression":
                    observations.append(done)
            assert observations and r["window"][0] <= req[0] <= resp[0] <= observations[-1]
            assert req[1] <= resp[1]
            r["headers"] = resp[3] - resp[2]
            assert r["headers"] >= 0


def cell(path, order, key, traced):
    ids = SEQUENCES[order]
    clicks = []
    traces = {}

    def collect(file):
        worker = file.stem.removeprefix("node-")
        assert worker not in traces
        traces[worker] = click_trace(file)
        return traces[worker]

    groups, metrics, work, timing = inspect(
        path, N, key, ids=ids, read_node=collect if traced else None, details=clicks
    )
    plan = json.loads((path / "plan.json").read_bytes())
    assert plan["id"] == ("session.scale" if order == "ascending" else "session.scale.reverse")
    choice = ",".join(map(str, ids))
    assert next(a["expected"] for a in plan["assertions"] if a["id"] == "a.selection") == choice
    for name in ("a.visible", "a.selection"):
        actions = plan["x-testence-ui"][name]["actions"]
        assert [a["target"] for a in actions[1:4]] == [
            f"css='#catalog > .dish{dish} > button'" for dish in ids
        ]
    assert (
        len(list(path.glob("node-*.json")))
        == len(list(path.glob("python-*.json")))
        == (4 if traced else 0)
    )
    by_number = {r["number"]: r for r in groups}
    assert len(by_number) == N and len(clicks) == 4 * N
    if traced:
        assert set(traces) == {f"gw{i}" for i in range(4)}
        for worker, node in traces.items():
            py = json.loads((path / f"python-{worker}.json").read_bytes())
            timeline(py, node, [r for r in clicks if r["worker"] == worker])
    for r in clicks:
        g = by_number[r["order"]]
        assert g["worker"] == r["worker"] and r["first"] == (g["position"] == 1)
        assert r["step"] == g["buttons"][r["index"] - 1]
        r["dish"] = (*ids, "Save")[r["index"] - 1]
        if traced:
            assert r["queries"] == 1 and not r["gaps"]
            assert r["mouse_tail"] == 0 and r["until_mouse"] >= 0 and r["finish"] >= 0
            assert math.isclose(sum(r[k] for k in PARTS), r["step"], abs_tol=1e-5)
    return clicks, metrics, work, timing


def load(root, traced):
    times = json.loads((root / "times.json").read_bytes())
    assert len(times) == 4 * len(SCHEDULE) and min(times.values()) > 0
    series = {}
    for i in range(len(SCHEDULE)):
        reports = {}
        for order in SEQUENCES:
            for key in CHANNELS:
                path = root / f"p{i}-{order}-{key}"
                clicks, metrics, work, timing = cell(path, order, key, traced)
                group = series.setdefault(order, dict(work=work, full=[], shell=[]))
                assert group["work"] == work
                reports[order, key] = timing
                group[key].append(dict(wall=times[path.name], clicks=clicks, metrics=metrics))
            pair = compare(reports[order, "full"], reports[order, "shell"])["workload"]
            assert pair["wall_change_pct"] is not None, pair["differences"]
        for key in CHANNELS:
            mixed = compare(reports["ascending", key], reports["descending", key])["workload"]
            assert mixed["wall_change_pct"] is None and {"revisions", "operations"} <= set(
                mixed["differences"]
            )
            print("cross-order", i, key, mixed["differences"])
    for idx in (0, 1):
        assert series["ascending"]["work"][0][idx] != series["descending"]["work"][0][idx]
    return series


def summarize(series, traced):
    if traced:
        print("parts ms", *PARTS)
    for order, group in series.items():
        a, b = ([r["wall"] for r in group[k]] for k in CHANNELS)
        deltas = [x - y for x, y in zip(a, b, strict=True)]
        print(
            order,
            "wall",
            round(median(a), 3),
            round(median(b), 3),
            "paired",
            round(median(deltas), 3),
            "wins",
            sum(d > 0 for d in deltas),
        )
        for key in CHANNELS:
            rows = [r for sample in group[key] for r in sample["clicks"]]
            warm = [r for r in rows if not r["first"]]
            assert len(warm) == 4 * (N - 4) * len(SCHEDULE)
            print(
                key,
                "cold >=300",
                sum(r["first"] and r["step"] >= 300 for r in rows),
                "warm >=300",
                sum(r["step"] >= 300 for r in warm),
            )
            for first in (True, False):
                cohort = [r for r in rows if r["first"] == first]
                peak = max(cohort, key=lambda r: r["step"])
                print(
                    "first" if first else "later",
                    "at least 470 ms",
                    sum(r["step"] >= 470 for r in cohort),
                    "peak",
                    *[peak[k] for k in ("folder", "worker", "order", "index", "seq", "step")],
                )
                if traced:
                    print("  peak parts", *[round(peak[k], 3) for k in PARTS])
            if traced:
                print(
                    "mouse sum larger than window",
                    sum(r["mouse_sum"] > r["mouse"] for r in rows),
                    "of",
                    len(rows),
                    "overstatement, ms",
                    round(sum(r["mouse_sum"] - r["mouse"] for r in rows), 3),
                )
            for j in range(1, 5):
                block = [r for r in warm if r["index"] == j]
                steps = sorted(r["step"] for r in block)
                print(
                    key,
                    j,
                    block[0]["dish"],
                    len(steps),
                    "median p95 mean",
                    round(median(steps), 3),
                    steps[math.ceil(0.95 * len(steps)) - 1],
                    round(statistics.mean(steps), 3),
                )
                if traced:
                    print(
                        "  mean", *[round(statistics.mean(r[k] for r in block), 3) for k in PARTS]
                    )
                    print("  median", *[round(median(r[k] for r in block), 3) for k in PARTS])
        for j in range(1, 5):
            changes = []
            for full, shell in zip(group["full"], group["shell"], strict=True):
                x, y = [
                    median(r["step"] for r in runs["clicks"] if not r["first"] and r["index"] == j)
                    for runs in (full, shell)
                ]
                changes.append(round(y - x, 3))
            print("paired step shell minus full", j, changes)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    assert root.name in ("traced", "stock")
    tracing = root.name == "traced"
    series = load(root, tracing)
    summarize(series, tracing)
    if not tracing:
        traced = json.loads((root.parent / "traced" / "summary.json").read_bytes())
        for name, group in series.items():
            assert json.loads(json.dumps(group["work"])) == traced[name]["work"]
            print("same workload in both modes", name)
    (root / "summary.json").write_text(json.dumps(series, indent=2))
