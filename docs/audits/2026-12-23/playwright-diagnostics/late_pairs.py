"""Combine two opposite-order series, retaining all timings and negative controls."""

import json
import math
import sys
from pathlib import Path
from statistics import median

from late_link import CONTROLS, DELAYS, validate


def read(root):
    rows = json.loads((root / "samples.json").read_text(encoding="utf-8"))
    validate(root / "steps/run.jsonl", rows)
    assert len({r["case"] for r in rows}) == len(rows)
    controls = [r for r in rows if r["index"] < 0]
    assert len(controls) == len(CONTROLS) * 2
    assert {(r["mode"], r["preflight"]) for r in controls} == {
        (mode, side) for mode in CONTROLS for side in (False, True)
    }
    for r in controls:
        assert r["observed"] == (["result"] if r["mode"] == "broken" else ["click"])
    pairs = [r for r in rows if r["index"] >= 0]
    assert not any(r["observed"] for r in pairs)
    return pairs


def p95(values):
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]


def report(left, right):
    assert left.resolve() != right.resolve()
    first, second = read(left), read(right)
    size, remainder = divmod(len(first), 2 * len(DELAYS))
    assert size and not remainder and len(first) == len(second)
    for mode in DELAYS:
        for i in range(size):
            orders = [
                [r["preflight"] for r in series if r["mode"] == mode and r["index"] == i]
                for series in (first, second)
            ]
            assert sorted(orders) == [[False, True], [True, False]]
    records = first + second
    for mode in (*DELAYS, "late", "all"):
        rows = [
            r
            for r in records
            if r["mode"] == mode or mode == "all" or (mode == "late" and r["mode"] >= 340)
        ]
        a, b = [[r for r in rows if r["preflight"] == side] for side in (False, True)]
        assert all(
            (x["index"], x["mode"]) == (y["index"], y["mode"]) for x, y in zip(a, b, strict=True)
        )
        before, after = ([r["total_ms"] for r in side] for side in (a, b))
        diff = [y - x for x, y in zip(before, after, strict=True)]
        print(
            mode,
            len(a),
            *[round(f(values), 1) for f in (median, p95, sum) for values in (before, after)],
            round(median(diff), 1),
            sum(d < 0 for d in diff),
            round((1 - sum(after) / sum(before)) * 100, 2),
            "lag",
            *[round(median(r["lag_ms"] for r in side), 1) for side in (a, b)],
        )


if __name__ == "__main__":
    report(*map(Path, sys.argv[1:]))
