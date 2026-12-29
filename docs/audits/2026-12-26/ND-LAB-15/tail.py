"""Audit all reads in ND-LAB-12/14/15, including both arms of each pair."""

import argparse
import json
from pathlib import Path
from statistics import median, quantiles


def read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def order(n, reverse):
    for size in (1000, 50, 1) if reverse else (1, 50, 1000):
        for name in ("list", "record", "report"):
            for i in range(n):
                yield size, name, i, (i + reverse) % 2


def steady(folder, n, reverse, driver=None):
    pairs = read(folder / "steady.jsonl")
    if driver is not None:
        log = json.loads(driver.read_text(encoding="utf-8"))
        # Exactly four warm-up pairs per document in ND-LAB-12/steady.py.
        assert len(log) == 18 * (n + 4)
        assert all(x[0] < y[0] for x, y in zip(log, log[1:]))
        assert all(calls == 1 and pending == 0 for _, _, _, calls, pending in log)
        records = iter(log)
    for row, (size, name, i, first) in zip(pairs, order(n, reverse), strict=True):
        assert (row["size"], row["name"], row["i"], row["first"]) == (size, name, i, first)
        assert len(row["arms"]) == 2
        if driver is not None and i == 0:
            for _ in range(8):
                next(records)
        for arm in (first, 1 - first):
            wall = row["arms"][arm]
            sample = dict(size=size, name=name, i=i, arm=arm, wall=wall, other=row["arms"][1 - arm])
            if driver is not None:
                request, total, cdp, _, _ = next(records)
                assert 0 <= cdp <= total <= wall
                sample.update(id=request, browser=cdp, node=total - cdp, outside=wall - total)
            yield sample


def instrumented(folder, n, reverse, paired):
    items = read(folder / "samples.jsonl")
    controls, rows = items[:4], items[4:]
    phases = ("python", "pipe", "node", "browser")
    for row, key in zip(controls, phases, strict=True):
        assert row["name"] == key and row["i"] == -1 and row[key] > 50
    assert all(x["id"] < y["id"] for x, y in zip(items, items[1:]))
    expected = (
        (size, name, i, arm)
        for size, name, i, first in order(n, reverse)
        for arm in ((first, 1 - first) if paired else (None,))
    )
    for row, key in zip(rows, expected, strict=True):
        assert (row["size"], row["name"], row["i"], row.get("arm")) == key
        assert row["calls"] == 1 and abs(sum(row[k] for k in phases) - row["wall"]) < 1e-6
        yield row


def summary(label, data):
    rows = list(data)
    times = [r["wall"] for r in rows]
    slow = [
        dict(
            row,
            before=times[i - 1] if i else None,
            after=times[i + 1] if i + 1 < len(rows) else None,
        )
        for i, row in enumerate(rows)
        if times[i] > 100
    ]
    percentiles = quantiles(times, n=100, method="inclusive")
    print(
        json.dumps(
            dict(
                series=label,
                n=len(rows),
                median=median(times),
                p95=percentiles[94],
                p99=percentiles[98],
                over100=len(slow),
                samples=slow or [max(rows, key=lambda row: row["wall"])],
            )
        )
    )


def main(root, passive):
    old, meter, new = (root / f"nd-lab{lab}" for lab in (12, 14, 15))
    for k, n in (("steady", 80), ("tail", 240)):
        for side in "AB":
            summary(f"12/{k}{side}", steady(old / f"{k}{side}", n, side == "B"))
    for k in ("wire", "cpu", "mixed", "bare"):
        paired = k in ("mixed", "bare")
        for side in "AB":
            summary(
                f"14/{k}{side}",
                instrumented(meter / f"{k}{side}", 270 if paired else 450, side == "B", paired),
            )
    for side in "AB":
        summary(f"15/tail{side}", instrumented(new / f"tail{side}", 360, side == "B", True))
    if passive:
        summary("15/plain", steady(new / "plain", 360, False))
        summary("15/passive2", steady(new / "passive2", 360, True, new / "passive-driver.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("outputs", type=Path)
    parser.add_argument("--passive", action="store_true")
    args = parser.parse_args()
    main(args.outputs, args.passive)
