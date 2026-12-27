"""Validate ownership, timing comparability, operation counts and first-test cost."""

import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

from orders import BASE, CASES, NEW

from testence.metrics import read_raw_run
from testence.timing import compare, load

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-42"))
from verify import project, transfer  # noqa: E402


def inspect(folder, version, *, mixed):
    data = json.loads((folder / "result.json").read_text())
    path = folder / "runs" / data["id" if mixed else "run_id"]
    rows = read_raw_run(path)
    assert not any(e["kind"] == "ledger.damage" for e in rows)
    stats = defaultdict(list)
    first = {}
    tests = set()
    n = 22 if mixed else CASES
    for e in rows:
        if e["kind"] == "test.start":
            first.setdefault(e["worker"], e["proof_id"])
            tests.add(e["proof_id"])
    workers = {f"gw{i}" for i in range(4)}
    assert len(tests) == n and set(first) == workers
    for key in (
        "driver.start",
        "browser.launch",
        "browser.worker_start",
        "browser.process_close",
        "driver.stop",
        "browser.worker_close",
    ):
        entries = [e for e in rows if e.get("lifecycle_phase") == key]
        assert len(entries) == 4 and {e["worker"] for e in entries} == workers
        assert all(e.get("ok") is True and not e.get("test") for e in entries)
        stats[key].extend(e["duration_ms"] for e in entries)
    starts = set(first.values())
    for key in (
        "context.create",
        "context.configure",
        "page.create",
        "page.emulation",
        "page.observers",
        "context.close",
    ):
        entries = [e for e in rows if e.get("lifecycle_phase") == key]
        assert all(e.get("ok") is True for e in entries)
        owner = [e for e in entries if not e.get("test")]
        bound = [e for e in entries if e.get("test")]
        if version == BASE:
            assert len(owner) == 4 and {e["worker"] for e in owner} == workers
        else:
            assert not owner
        assert len(bound) == n and {e["proof_id"] for e in bound} == tests
        if key == "page.create":
            for e in bound:
                where = "first" if e["proof_id"] in starts else "rest"
                stats["page." + where].append(e["duration_ms"])
            stats["page.owner"].extend(e["duration_ms"] for e in owner)
    for e in rows:
        where = "first" if e.get("proof_id") in starts else "rest"
        if e["kind"] == "test.phase" and e.get("phase") == "setup":
            stats["setup." + where].append(e["duration_ms"])
        if e["kind"] == "test.end":
            stats["attempt." + where].append(e["duration_ms"])
            stats["attempt.all"].append(e["duration_ms"])
    assert len(stats["attempt.first"]) == len(stats["setup.first"]) == 4
    assert len(stats["attempt.rest"]) == len(stats["setup.rest"]) == n - 4
    for key in ("step.start", "step.end"):
        assert Counter(
            e.get("proof_id")
            for e in rows
            if e["kind"] == key and (e.get("operation") or {}).get("method") == "click"
        ) == Counter(tests)
    assert Counter(
        (e.get("proof_id"), e["assertion_id"]) for e in rows if e["kind"] == "assertion"
    ) == Counter((test, aid) for test in tests for aid in ("a.visible", "a.stored"))
    if mixed:
        work, count, reads, result = project(folder)
        assert count == 44 and result["client-repair"] == "unverified"
        transfer(folder)
        identity = [work, result]
    else:
        identity = [data[k] for k in ("variant_sha256", "plan_sha256", "test_sha256", "counts")]
        stats["through_ci"].append(data["clock"]["through_ci_ms"])
    timing = load(path, include_workload=True)
    stats["controller"].append(timing["wall_ms"])
    return stats, timing, identity


def analyze(root, mixed):
    times = json.loads((root / "times.json").read_text())
    versions = [BASE, NEW]
    totals = {v: defaultdict(list) for v in versions}
    n = 6 if mixed else 8
    comparison = []
    target = None
    for i in range(n):
        reports = []
        for v in versions:
            stats, report, identity = inspect(root / f"p{i}-{v}", v, mixed=mixed)
            if target is None:
                target = identity
            assert identity == target
            reports.append(report)
            for name, values in stats.items():
                totals[v][name].extend(values)
        doc = compare(*reports)["workload"]
        print(
            "pair",
            i,
            doc["differences"],
            doc["before"]["issues"],
            doc["after"]["issues"],
            doc["wall_change_pct"],
        )
        comparison.append(doc)
    (root / "review.json").write_text(
        json.dumps({"pairs": comparison, "samples": totals}, indent=2)
    )
    for key in totals[BASE]:
        print(key, *[describe(totals[v][key]) for v in versions])
    a, b = times[BASE], times[NEW]
    assert len(a) == len(b) == n
    print("seconds", describe(a), describe(b))
    print(
        "paired",
        statistics.median(y - x for x, y in zip(a, b, strict=True)),
        "wins",
        sum(x > y for x, y in zip(a, b, strict=True)),
    )
    if all(doc["wall_change_pct"] is not None for doc in comparison):
        print(
            "change median %",
            100 * (statistics.median(b) / statistics.median(a) - 1),
            "sum %",
            100 * (sum(b) / sum(a) - 1),
        )
    elif not mixed:
        raise AssertionError("different order workload")


def describe(sample):
    if not sample:
        return "-"
    return [
        len(sample),
        round(sum(sample), 3),
        round(statistics.median(sample), 3),
        round(sorted(sample)[math.ceil(0.95 * len(sample)) - 1], 3),
    ]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    analyze(root, root.name == "pairs")
