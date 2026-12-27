"""Separate time inside Playwright click from the surrounding DSL step on saved runs."""

import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from orders import BASE, CASES, NEW

from testence.metrics import read_raw_run


def one(folder):
    data = json.loads((folder / "result.json").read_text())
    path = folder / "runs" / (data.get("id") or data["run_id"])
    events = read_raw_run(path)
    assert not any(e["kind"] == "ledger.damage" for e in events)
    by_proof = defaultdict(list)
    for event in events:
        if event.get("test"):
            by_proof[event["proof_id"]].append(event)
    seen = set()
    first = []
    for rows in by_proof.values():
        (start,) = [e for e in rows if e["kind"] == "test.start"]
        (call,) = [
            e
            for e in rows
            if e["kind"] == "step.end" and (e.get("operation") or {}).get("method") == "click"
        ]
        (check,) = [e for e in rows if e["kind"] == "step.start" and e["step"] == call["step"]]
        (waits,) = [e for e in rows if e["kind"] == "test.waits"]
        assert call["status"] == "ok" and not check.get("weakenings")
        assert "click(fast)" not in waits["by_op"]
        item = waits["by_op"]["click"]
        assert item["n"] == 1 and item["outcomes"] == {"ok": {"n": 1, "ms": item["ms"]}}
        assert call["duration_ms"] + 0.1 >= item["ms"]
        worker = start["worker"]
        if worker not in seen:
            first.append(
                (worker, call["seq"], check["ts"], call["ts"], call["duration_ms"], item["ms"])
            )
        yield (
            "rest" if worker in seen else "first",
            worker,
            call["seq"],
            call["duration_ms"],
            item["ms"],
        )
        seen.add(worker)
    assert len(seen) == 4
    if any(row[-1] >= 300 for row in first):
        print(path.name, "first clicks")
        for record in sorted(first):
            print(*record)


def describe(root):
    for group, n, cases in (("orders", 8, CASES), ("pairs", 6, 22)):
        for version in (BASE, NEW):
            data = defaultdict(list)
            for i in range(n):
                path = root / group / f"p{i}-{version}"
                rows = list(one(path))
                assert len(rows) == cases
                for role, worker, seq, step, engine in rows:
                    data[role].append((engine, step - engine, i, worker, seq))
            for role, values in data.items():
                assert len(values) == n * (4 if role == "first" else cases - 4)
                ms = sorted(x[0] for x in values)
                print(
                    group,
                    version,
                    role,
                    len(values),
                    "median",
                    round(statistics.median(ms), 2),
                    "p95",
                    ms[math.ceil(0.95 * len(ms)) - 1],
                    ">=300",
                    sum(x >= 300 for x in ms),
                    "sum",
                    round(sum(ms), 1),
                    "max",
                    max(values),
                )
                print(
                    "outside median",
                    round(statistics.median(x[1] for x in values), 2),
                    "max",
                    round(max(x[1] for x in values), 2),
                )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    describe(Path(sys.argv[1]))
