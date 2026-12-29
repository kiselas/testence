"""Audit one combined learner replay against disjoint real single-case receipts."""

import argparse
import json
from copy import deepcopy
from pathlib import Path
from time import perf_counter

from stand.compare import compare, expectations, read


def collect(ids):
    result = {}
    for run in ids:
        path = Path(f"runs/nd058-{run}")
        inspection = json.loads(
            Path(f".local/{path.name}-inspect.json").read_text(encoding="utf-8-sig")
        )
        rows = read(path)
        if (
            inspection["run_id"] != path.name
            or inspection["integrity_errors"]
            or inspection["tests"] != len(rows)
            or result.keys() & rows.keys()
            or not rows
        ):
            raise ValueError("Missing or repeated variant, run mismatch or failed integrity check")
        result.update(rows)
    return result


def same(left, right):
    details = compare(left, right)
    return (
        bool(left)
        and left.keys() == right.keys()
        and details["matched"] == len(left)
        and not details["changed_test_digests"]
        and not expectations(left, right)["changes"]
        and all(c.required <= c.observations.keys() for c in right.values())
    )


def mutations(before, after):
    changed = deepcopy(after)
    rejected = 0
    start = perf_counter()
    for key, row in changed.items():
        for proof in sorted(row.required):
            kind, status = row.observations.pop(proof)
            if same(before, changed):
                raise ValueError("Missed omission")
            rejected += 1
            if kind == "ui":
                row.observations[proof] = ("api", status)
                if same(before, changed):
                    raise ValueError("Missed API substitution")
                rejected += 1
            row.observations[proof] = (kind, status)
            old = row.expected[proof]
            row.expected[proof] = old + " changed"
            if same(before, changed):
                raise ValueError("Missed expectation change")
            row.expected[proof] = old
            rejected += 1
        original = changed.copy()
        del original[key]
        if same(before, original):
            raise ValueError("Missing case")
        rejected += 1
    if not same(before, changed):
        raise ValueError("Recovery failed")
    print("Mutations rejected", rejected, "ms", round((perf_counter() - start) * 1000, 2))  # noqa: T201


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("batch", type=int)
    parser.add_argument("individual", type=int, nargs="+")
    args = parser.parse_args()
    before = collect(args.individual)
    after = collect([args.batch])
    if not same(before, after):
        raise ValueError("Different declarations, required results, outcomes or expectations")
    print(
        "Equal",
        len(before),
        "variants",
        compare(before, after)["matched_observations"],
        "observations",
    )  # noqa: T201
    for key, row in before.items():
        print(
            key,
            len(row.required),
            sum(status == "failed" for _, status in row.observations.values()),
            "failed, ms",
            round(row.ms),
            round(after[key].ms),
        )  # noqa: T201
    mutations(before, after)
