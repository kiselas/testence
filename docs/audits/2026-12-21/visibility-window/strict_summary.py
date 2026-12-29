"""Pool matched synthetic waits without averaging percentages or percentiles."""

import json
import math
import sys
from pathlib import Path

from early_summary import summarize

NAMES = ("two", "combined")


def load(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def totals(groups, key):
    a, b = [sum(row[key] for row in g) for g in groups]
    print(key, round(a, 2), round(b, 2), round(100 * (1 - b / a), 2), end=" ")


def pooled(root, series, names):
    waits = []
    for letters in series:
        summarize(root, letters, names)
        for letter in letters:
            waits.extend(load(root / f"early-{letter}.jsonl"))
    for size in (1, 50, 1000, None):
        for low, high in ((0, 500), (0, 0), (1, 99), (100, 500)):
            rows = [
                r
                for r in waits
                if (size is None or r["size"] == size) and low <= r["delay"] <= high
            ]
            arms = [[r for r in rows if r["name"] == name] for name in names]
            print("pooled", size or "all", low, high, len(arms[0]), end=" ")
            for key in ("ms", "task", "cpu", "reads"):
                totals(arms, key)
            print(
                "p95 lag",
                *[
                    round(sorted(r["lag"] for r in group)[math.ceil(0.95 * len(group)) - 1], 2)
                    for group in arms
                ],
            )


def main(root):
    pooled(root, ("mn", "op"), NAMES)
    bound = []
    for letter in "ab":
        rows = load(root / f"bound-{letter}.jsonl")
        assert len(rows) == 2000
        assert {(r["arm"], r["i"]) for r in rows} == {
            (name, i) for name in NAMES for i in range(1000)
        }
        bound.extend(rows)
    print("bound", end=" ")
    totals([[r for r in bound if r["arm"] == name] for name in NAMES], "ms")
    print()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
