"""Check the workloads independently of order across workers and actual poll counts."""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

from pairs import BASE, NEW

from testence.metrics import read_raw_run


def project(folder):
    data = json.loads((folder / "result.json").read_text())
    events = read_raw_run(folder / "runs" / data["id"])
    assert not any(e["kind"] == "ledger.damage" for e in events)
    starts = [e for e in events if e["kind"] == "test.start"]
    work = {}
    counts = 0
    for start in starts:
        rows = [e for e in events if e.get("proof_id") == start["proof_id"]]
        name = start["test"]
        assert name not in work
        tasks = []
        for e in rows:
            kind = e["kind"]
            if kind not in {
                "step.start",
                "step.end",
                "api.request",
                "assertion",
                "persistence.write",
                "test.end",
            }:
                continue
            if kind == "assertion":
                counts += 1
            tasks.append(
                (
                    kind,
                    e.get("step"),
                    e.get("assertion_id"),
                    e.get("claim_id"),
                    e.get("assertion_ref"),
                    e.get("target"),
                    e.get("status"),
                    e.get("outcome"),
                    (e.get("operation") or {}).get("method") or e.get("method"),
                )
            )
        work[name] = (
            start["case_id"],
            start["variant_id"],
            start["plan_digest"],
            start["test_digest"],
            tasks,
        )
    assert len(work) == 22
    return (work, data["writes"]), counts, sum(data["reads"].values()), data["results"]


def main(root):
    times = json.loads((root / "times.json").read_text())
    target = None
    outcomes = {}
    for version in (BASE, NEW):
        for pair in range(6):
            work, count, reads, result = project(root / f"p{pair}-{version}")
            if target is None:
                target = work
            if work != target:
                print(
                    "differences",
                    version,
                    pair,
                    [key for key, value in work[0].items() if value != target[0][key]],
                )
                raise AssertionError("different workload")
            print(
                version, pair, "assertions", count, "reads", reads, "writes", sum(work[1].values())
            )
            assert outcomes.setdefault(version, result) == result
    assert outcomes[BASE]["client-repair"] == "verified"
    assert outcomes[NEW] == {**outcomes[BASE], "client-repair": "unverified"}
    a, b = times[BASE], times[NEW]
    print("median %", 100 * (statistics.median(b) / statistics.median(a) - 1))
    print("sum %", 100 * (sum(b) / sum(a) - 1))
    print("wins", sum(y < x for x, y in zip(a, b, strict=True)))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]))
