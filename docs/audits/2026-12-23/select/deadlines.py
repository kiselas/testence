"""Bound the potential gain from sharing a deadline, without changing replay."""

import json
import sys
from pathlib import Path

from testence.evidence import read_serial_ledger

READS = {"expect_text", "expect_enabled", "expect_disabled", "expect_visible", "expect_value"}


def candidate(events):
    if len(events) != 3:
        return None
    start, check, end = events
    if [x["kind"] for x in events] != ["step.start", "assertion", "step.end"]:
        return None
    op = end.get("operation", {})
    if (
        op.get("method") not in READS
        or check.get("oracle_kind") != "ui"
        or check.get("outcome") != "failed"
        or not end.get("soft")
        or end.get("status") != "fail"
        or end["duration_ms"] < 9000
        or start["depth"] != end["depth"]
        or any(len({x[k] for x in events}) != 1 for k in ("proof_id", "step", "attempt_id"))
    ):
        return None
    return (
        (start["proof_id"], start["depth"], op.get("browser_context"), check["claim_id"]),
        (check["assertion_id"], op["method"], end["duration_ms"]),
    )


def measure(run):
    events = read_serial_ledger(run)
    if {x["run_id"] for x in events} != {run.name}:
        raise ValueError("Mixed run")
    groups = []
    previous = None
    for i, event in enumerate(events):
        if event["kind"] != "step.start":
            continue
        match = candidate(events[i : i + 3])
        if match:
            key, row = match
            if (i, key) != previous:
                groups.append([])
            groups[-1].append(row)
            previous = i + 3, key
    pairs = [g for g in groups if len(g) > 1]
    overlap = sum(sum(t for _, _, t in g) - max(t for _, _, t in g) for g in pairs)
    return {
        "run": run.name,
        "slow_failed_reads": sum(map(len, groups)),
        "adjacent": pairs,
        "optimistic_ms": round(overlap, 1),
    }


if __name__ == "__main__":
    for directory in sys.argv[1:]:
        print(json.dumps(measure(Path(directory))))
