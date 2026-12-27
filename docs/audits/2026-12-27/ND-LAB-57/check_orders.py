"""Link every order's five diagnostic reads and the four clicks to its document."""

import json
import sys
from copy import deepcopy
from pathlib import Path
from statistics import median
from unittest.mock import patch

from analyze import gap, measure, validate_clock
from orders import COUNT, HERE, LABELS, PAIRS
from proof import inspect, read_raw_run

from testence.timing import compare

sys.path.insert(0, str(HERE.parent / "ND-LAB-51"))
from report import click_trace  # noqa: E402

sys.path.insert(0, str(HERE.parent / "ND-LAB-54"))
from controls import corrupt  # noqa: E402


def prove(path):
    clicks = []
    groups, _, work, timing = inspect(path, COUNT, "full", read_node=click_trace, details=clicks)
    return groups, clicks, work, timing


def audit(path, mode):
    groups, clicks, work, timing = prove(path)
    reads = []
    for w in range(4):
        worker = f"gw{w}"
        node = click_trace(path / f"node-{worker}.json")
        docs = [json.loads(line) for line in (path / (worker + ".clocks")).read_text().splitlines()]
        tests = [g for g in groups if g["worker"] == worker]
        starts = [i for i, c in enumerate(node["calls"]) if c[1] == "goto"]
        assert len(starts) == len(docs) == len(tests)
        for k, (g, doc, start) in enumerate(zip(tests, docs, starts, strict=True)):
            assert doc["node"] == f"test_save.py::test_save[{g['number']}]"
            validate_clock(doc, mode, 5)
            stop = starts[k + 1] if k + 1 < len(starts) else len(node["calls"])
            calls = node["calls"][start:stop]
            indices = [i for i, c in enumerate(calls) if c[1] == "getAttribute"]
            assert [calls[i - 1][1] for i in indices] == ["fill"] + ["click"] * 4
            four = [r for r in clicks if r["order"] == g["number"]]
            assert [r["rpc_id"] for r in four] == [calls[i - 1][0] for i in indices[1:]]
            assert all(r["queries"] == 1 for r in four)
            # Last evaluateExpression reads the timer, excluded from the Save bound.
            (history,) = [i for i, c in enumerate(calls) if c[1] == "textContent"]
            assert calls[history - 1][1] == "evaluateExpression"
            observed = [
                c[3] for c in calls[indices[-1] + 1 : history - 1] if c[1] == "evaluateExpression"
            ]
            req, resp = node["network"][2 * k : 2 * k + 2]
            assert observed and four[-1]["window"][0] <= req[0] <= resp[0] <= observed[-1]
            rows = []
            for j, i in enumerate(indices):
                rid, _, a, b = calls[i]
                (query,) = [c for c in node["cdp"] if a <= c[2] < b and c[4] == "querySelectorAll"]
                assert (
                    query[1] == "Runtime.callFunctionOn"
                    and query[2] <= query[3] <= b
                    and query[5] is False
                )
                rows.append(
                    dict(
                        folder=path.name,
                        worker=worker,
                        order=g["number"],
                        step=(4, 5, 6, 7, 9)[j],
                        key=rid,
                        rpc=b - a,
                        sent=query[2],
                        reply=query[3],
                        cdp=query[3] - query[2],
                    )
                )
            measure(doc, rows)
            reads.extend(rows)
            if mode == "marked":
                lo = max(r["sent"] - r["begin"] for r in rows) - 0.25
                hi = min(r["reply"] - r["end"] for r in rows) + 0.25
                for r in four:
                    (command,) = [c for c in calls if c[0] == r["rpc_id"]]
                    left = command[2] + r["seek"] - lo + 0.25
                    right = command[2] + r["seek"] + r["states"] - hi - 0.25
                    r["gap"] = gap(doc["state"]["ticks"], left, right)
    assert len(reads) == COUNT * 5
    return reads, clicks, work, timing


def reject(fn, *args):
    try:
        fn(*args)
    except AssertionError:
        return
    raise AssertionError("corruption accepted")


def negatives(path):
    events = read_raw_run(path / "runs" / ("session-" + path.name))
    for label in (
        "missing",
        "duplicate",
        "save-api",
        "force",
        "repair",
        "order",
        "ui",
        "early",
        "cleanup",
        "optional",
    ):
        bad = deepcopy(events)
        corrupt(bad, label)
        with (
            patch("proof.read_raw_run", return_value=bad),
            patch("measure.read_raw_run", return_value=bad),
        ):
            reject(prove, path)
    if path.name.endswith("-marked"):
        doc = json.loads((path / "gw0.clocks").read_text().splitlines()[0])
        for bad in ("stale", "missing", "hidden", "timer", "reverse"):
            target = deepcopy(doc)
            if bad == "stale":
                target["timeline"]["origin"] -= 1
            if bad == "missing":
                target["timeline"]["readings"].pop()
            if bad == "hidden":
                target["state"]["hidden"] = True
            if bad == "timer":
                target["state"]["ticks"] = []
            if bad == "reverse":
                target["timeline"]["readings"].reverse()
            reject(validate_clock, target, "marked", 5)
    prove(path)


def main(root):
    times = json.loads((root / "times.json").read_bytes())
    assert len(times) == 2 * PAIRS
    summary = {m: dict(reads=[], clicks=[], wall=[]) for m in LABELS}
    ref = None
    for i in range(PAIRS):
        reports = []
        for mode, group in summary.items():
            path = root / f"p{i}-{mode}"
            reads, clicks, work, timing = audit(path, mode)
            if i == 0:
                negatives(path)
            if ref is None:
                ref = work
            assert work == ref
            group["reads"].extend(reads)
            group["clicks"].extend(clicks)
            group["wall"].append(times[path.name])
            reports.append(timing)
        assert compare(*reports)["workload"]["wall_change_pct"] is not None
    for mode, group in summary.items():
        reads = group["reads"]
        slow = [r for r in group["clicks"] if r["states"] >= 100]
        print(
            mode,
            "wall",
            median(group["wall"]),
            "reads",
            len(reads),
            "median rpc",
            round(median(r["rpc"] for r in reads), 3),
            "peak",
            max(reads, key=lambda r: r["rpc"]),
        )
        print(
            "states >=100", len(slow), "peak", round(max(r["states"] for r in group["clicks"]), 3)
        )
        if mode == "marked" and slow:
            print(
                "page gap median,peak", median(r["gap"] for r in slow), max(r["gap"] for r in slow)
            )
    print(
        "marked minus raw",
        [
            round(y - x, 4)
            for x, y in zip(summary["raw"]["wall"], summary["marked"]["wall"], strict=True)
        ],
    )
    (root / "summary.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]))
