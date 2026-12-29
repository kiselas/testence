"""Measure the cost of building the two comparison inputs for serial evidence."""

import argparse
from pathlib import Path
from statistics import median
from time import perf_counter
from unittest.mock import patch

from testence import comparison as bound
from testence import variant_comparison as variants
from testence.evidence.reader import read_pytest_shards
from testence.evidence.reconcile import reconcile_events


def independent(path):
    return variants._read(path, "trial"), bound._read(path, "trial")


def shared(path):
    # Lab-only observer. Only in this process and only during this single read.
    # A consumer must not carry a normalized ledger into the next read.
    raw = read_pytest_shards(path)
    normalized = []

    def observe(events):
        assert events is raw and not normalized
        normalized.append(reconcile_events(events))
        return normalized[0]

    # The assertion reader sorts by timestamp and worker sequence. Limit this
    # prototype to a single worker and prove its ordering matches that reader.
    if any(e["worker"] != "controller" for e in raw):
        raise ValueError("serial study only")
    if raw != sorted(raw, key=lambda e: (str(e.get("ts") or ""), int(e["seq"]))):
        raise ValueError("physical and time order differ")
    with patch.object(variants, "reconcile_events", observe):
        inventory = variants._inventory(raw)
    return inventory, bound._snapshot(normalized.pop())


def measure(fn, paths):
    start = perf_counter()
    results = [fn(p) for p in paths]
    return results, round((perf_counter() - start) * 1000, 3)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("runs", type=Path)
    args = parser.parse_args()
    for left, right, count in (("c-serial", "b-paired", 2), ("h-serial", "i-pairedcss", 0)):
        paths = [args.runs / ("s8295-" + name) for name in (left, right)]
        assertions = bound.compare_runs(*paths)
        execution = variants.compare_variants(*paths)
        assert assertions["counts"].get("outcome_changed", 0) == count
        assert execution["preserved"] and execution["current_outcomes"] == {
            "passed": 20,
            "failed": 4,
        }
        assert execution["retained"] == 24
        reference = [independent(p) for p in paths]
        for inventory, replay in reference:
            assert len(inventory.outcomes) == len(replay.variants) == 24
            assert (
                sum(
                    check.outcome is not None
                    for variant in replay.variants.values()
                    for check in variant.checks.values()
                )
                == 1063
            )
        samples = {independent: [], shared: []}
        for i in range(6):
            order = (shared, independent) if i % 2 else (independent, shared)
            for fn in order:
                actual, ms = measure(fn, paths)
                assert actual == reference
                samples[fn].append(ms)
        print(left, right, "observation changes", count)
        for fn, values in samples.items():
            print(fn.__name__, values, "median ms", round(median(values), 3))
        print(
            "saved total %", round(100 * (1 - sum(samples[shared]) / sum(samples[independent])), 2)
        )


if __name__ == "__main__":
    main()
