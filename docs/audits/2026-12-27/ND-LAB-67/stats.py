"""Summarize complete randomized triplets and include terminal reads in costs."""

import json
import math
import random
import sys
from pathlib import Path
from statistics import median


def p95(items):
    return round(sorted(items)[math.ceil(len(items) * 0.95) - 1], 3)


def summarize(rows, label, mode):
    def total(key):
        return sum(row[key] for row in rows)

    result = dict(
        n=len(rows),
        ms=round(total("elapsed"), 2),
        median=round(median(r["elapsed"] for r in rows), 3),
        p95=p95([r["elapsed"] for r in rows]),
        samples=total("samples"),
        reads=total("samples") + total("timeouts") + total("late"),
        late=total("late"),
        timeouts=total("timeouts"),
        pauses=total("pauses"),
        read_ms=round(total("read_us") / 1000, 3),
        pause_ms=round(total("pause_us") / 1000, 3),
    )
    assert all(r["read_us"] + r["pause_us"] <= 1000 * r["elapsed"] + 1 for r in rows)
    if label == "ready":
        assert all(r["samples"] == 1 and not r["pauses"] for r in rows)
    if label in ("short", "long"):
        result.update(
            lag=p95([r["lag"] for r in rows]),
            lower=p95([r["lower"] for r in rows]),
            upper=p95([r["upper"] for r in rows]),
        )
    print(label, mode, result)
    return result


def read(root, name):
    lines = (root / f"{name}.log").read_text(encoding="utf-8-sig").splitlines()
    (data,) = [json.loads(line) for line in lines if line.startswith("{")]
    assert data["turns"] > 0
    assert data["verified"] == (58 if name == "pressure" else 390)
    return data["results"]


def main(root):
    modes = ("baseline", "cap12", "burst")
    report = {}
    pressure = read(root, "pressure")
    assert len(pressure) == 58
    for label, n in (("duplicate", 24), ("mismatch", 5)):
        for mode in ("baseline", "burst"):
            rows = [r for r in pressure if r["mode"] == mode and r["label"] == label]
            assert len(rows) == n
            report[f"{label}-{mode}"] = summarize(rows, label, mode)

    full = []
    for seed in range(225, 228):
        data = read(root, str(seed))
        rng = random.Random(seed)
        windows = iter(json.loads((root / f"{seed}-windows.json").read_bytes()))
        assert len(data) == 360
        for i in range(-10, 120):
            delay = 0 if i < 0 or i >= 100 else rng.randint(55, 145)
            if i >= 110:
                delay = rng.randint(375, 525)
            order = rng.sample(modes, 3)
            if i < 0:
                continue
            for row, mode in zip(data[i * 3 : i * 3 + 3], order, strict=True):
                assert row["delay"] == delay and row["mode"] == mode
                if delay:
                    before, after, end = next(windows)
                    actual = row["elapsed"] - row["lag"]
                    row.update(
                        lower=(end - after) / 1e6 - actual, upper=(end - before) / 1e6 - actual
                    )
                    assert before <= after <= end and row["lag"] <= row["lower"] + 0.001
                assert (
                    not row["late"] and not row["timeouts"] and row["pauses"] == row["samples"] - 1
                )
                row["label"] = "ready" if not delay else "long" if delay > 300 else "short"
        assert next(windows, None) is None
        print(seed)
        for mode in modes:
            rows = [r for r in data if r["mode"] == mode and r["label"] == "short"]
            report[f"{seed}-{mode}"] = summarize(rows, "short", mode)
        full.extend(data)

    print("All")
    for label, n in (("ready", 30), ("short", 300), ("long", 30)):
        for mode in modes:
            rows = [r for r in full if r["mode"] == mode and r["label"] == label]
            assert len(rows) == n
            report[f"{label}-{mode}"] = summarize(rows, label, mode)
    (root / "stats.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]))
