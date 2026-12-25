"""Aggregate independent clean stand runs in opposite order."""

import json
import math
import sys
from pathlib import Path
from statistics import median

from late_field import report, validate


def read(root, reverse):
    rows = json.loads((root / "samples.json").read_text(encoding="utf-8"))
    validate(root / "steps/run.jsonl", rows)
    n, remainder = divmod(len(rows), 4)
    assert n and not remainder
    expected = [
        (i, arm ^ (i % 2) ^ reverse, kind)
        for i in range(n)
        for arm in (0, 1)
        for kind in ("fresh", "repeat")
    ]
    assert [(r["pair"], r["side"], r["kind"]) for r in rows] == expected
    for r in rows:
        assert r["case"] == f"{r['pair']}-{r['side']}-{r['kind']}"
        assert r["trusted"] == 1 and 0 < r["remaining"] <= 10000
        assert r["cycle"] >= r["total"] >= r["click"] > 0
        assert 0 < r["mount"] <= r["event"]
        assert math.isclose(r["event"] - r["mount"], r["lag"])
        assert math.isclose(r["load"] + r["click"] + r["result"], r["cycle"])
    return rows


def combine(left, right):
    assert left.resolve() != right.resolve()
    a, b = read(left, 0), read(right, 1)
    assert len(a) == len(b)
    rows = a + b
    print("verified", len(rows))
    report(rows)
    for kind in ("fresh", "repeat"):
        arms = [[r for r in rows if r["side"] == s and r["kind"] == kind] for s in (0, 1)]
        for field in ("click", "total", "cycle"):
            x, y = [[r[field] for r in arm] for arm in arms]
            print(
                kind,
                field,
                "p95",
                *[round(sorted(v)[math.ceil(len(v) * 0.95) - 1], 1) for v in (x, y)],
                "gain",
                round(100 * (1 - sum(y) / sum(x)), 2),
            )
        print(kind, "mount", *[round(median(r["mount"] for r in arm), 1) for arm in arms])


if __name__ == "__main__":
    combine(*map(Path, sys.argv[1:]))
