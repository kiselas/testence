"""Reverse table allocation for the same short-page cases without swapping proof IDs."""

import sys
from pathlib import Path
from statistics import median, quantiles

import browser
from replay import prepare


def report(root, mode):
    a, b = [], []
    for path, old in ((root / f"{mode}2", 0), (root / f"reverse-{mode}2", 1)):
        rows = browser.cycle.lines(path / "cycles.jsonl")
        assert len(rows) == 48
        for row in rows:
            if row["fault"] == "ok" and row["i"] >= 0:
                (a if row["arm"] == old else b).append(row)
        assert [(r["direction"], r["i"]) for r in a] == [(r["direction"], r["i"]) for r in b]
    assert len(a) == len(b) == 40
    for start in (20, 0):
        for key in ("write", "checks", "cycle"):
            left, right = ([r[key] for r in batch[start:]] for batch in (a, b))
            diff = [y - x for x, y in zip(left, right, strict=True)]
            print(
                mode,
                len(diff),
                key,
                "before/after p50 p95 sum",
                [
                    [
                        round(n, 3)
                        for n in (median(t), quantiles(t, n=20, method="inclusive")[-1], sum(t))
                    ]
                    for t in (left, right)
                ],
                "paired",
                round(median(diff), 3),
                "delta %",
                round(100 * sum(diff) / sum(left), 3),
                "faster",
                sum(v < 0 for v in diff),
            )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    assert mode in ("bound", "direct")
    # browser.measure prints the raw arm 0 -> 1 comparison (new -> old here).
    # The last six lines below always report old -> new.
    browser.measure(root / f"reverse-{mode}2", prepare(root)[::-1], 2, mode == "bound")
    report(root, mode)
