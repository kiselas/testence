"""One-pass vs re-opening synthetic run ledgers for the same seven receipts.

Use ND-058 tests_e2e/testence as working directory and on PYTHONPATH.
Keep read order alternating. Comparing identical inputs does not grant assurance.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from stand import analytics_evidence as analytics
from stand import expectation_sources as audit
from stand.compare import compare, expectations, read


def repeated(path: Path) -> tuple[dict, dict]:
    cases = read(path)
    seed = analytics.fixture(path)
    analytics.validate(cases[analytics.KEY], seed)
    report_seed = analytics.fixture(path, claim=audit.REPORT)
    receipts = {}
    with (path / "run.jsonl").open(encoding="utf-8") as file:
        for line in file:
            e = json.loads(line)
            if e["kind"] != "assertion":
                continue
            key = e["claim_id"], e["assertion_id"]
            if key not in audit.REPORT_FIELDS:
                continue
            audit.require((e["case_id"], e["variant_id"]) == audit.REPORT_KEY)
            audit.require(e["outcome"] == "passed" and key not in receipts)
            receipts[key] = e["actual"]
    audit.require(receipts.keys() == audit.REPORT_FIELDS)
    return cases, {
        analytics.KEY: dict.fromkeys(analytics.dynamic(seed), "fixture"),
        audit.REPORT_KEY: audit.report_sources(cases[audit.REPORT_KEY], report_seed, receipts),
    }


def once(path: Path) -> tuple[dict, dict]:
    cases = read(path, retain=audit.RETAIN)
    return cases, audit.sources(cases)


def measure(before: Path, after: Path, pairs: int = 6) -> dict:
    audit.require(before.resolve() != after.resolve())
    samples: list[list[float]] = []
    baseline = None
    for i in range(pairs + 2):
        times = {}
        for reader in (once, repeated) if i % 2 else (repeated, once):
            start = perf_counter_ns()
            old, left = reader(before)
            new, right = reader(after)
            result = compare(old, new), expectations(old, new), left, right
            times[reader] = (perf_counter_ns() - start) / 1e6
            if baseline is None:
                baseline = result
            audit.require(result == baseline)
            audit.require(left == right and not result[0]["changed_outcomes_or_plans"])
        if i >= 2:
            samples.append([round(times[repeated], 3), round(times[once], 3)])
    old_ms = median(row[0] for row in samples)
    new_ms = median(row[1] for row in samples)
    return {
        "diagnostic_only": True,
        "pairs_ms": samples,
        "medians_ms": [old_ms, new_ms],
        "reduction_pct": round((1 - new_ms / old_ms) * 100, 2),
    }


if __name__ == "__main__":
    print(json.dumps(measure(Path(sys.argv[1]), Path(sys.argv[2]))))
