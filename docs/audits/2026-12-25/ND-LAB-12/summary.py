"""Report reference and candidate timings for each size without pooling cycle types."""

import argparse
import json
from pathlib import Path
from statistics import median, quantiles


def report(label, pairs):
    a, b = zip(*pairs, strict=True)
    stats = {}
    for name, fn in [
        ("p50", median),
        ("p95", lambda values: quantiles(values, n=20, method="inclusive")[-1]),
        ("total", sum),
        ("max", max),
    ]:
        stats[name] = [round(fn(x), 3) for x in (a, b)]
    print(
        json.dumps(
            dict(
                label=label,
                n=len(a),
                wins=sum(y < x for x, y in pairs),
                saving_pct=round(100 * (1 - sum(b) / sum(a)), 2),
                **stats,
            )
        )
    )


def main(root):
    for stem, n in [("probe", 40), ("recheck", 64)]:
        rows = [json.loads(line) for line in (root / f"{stem}.jsonl").read_text().splitlines()]
        for size in (1, 50, 1000):
            group = [r["values"] for r in rows if r["size"] == size]
            assert len(group) == 3 * n
            for key in ("current", "original", "cached"):
                report(f"{stem}/{size}/{key}", [(r[key], r["capture"]) for r in group])
    for size in (1, 100, 1000):
        runs = [json.loads((root / key / f"{size}.json").read_text()) for key in ("pairA", "pairB")]
        for metric in ("first", "warm", "cycle", "follow"):
            pairs = [
                (a[metric], b[metric])
                for run in runs
                for shape in ("list", "record", "report")
                for a, b in run[shape]
            ]
            assert len(pairs) == 72
            report(f"{size}/{metric}", pairs)


def after_navigation(root):
    for stem, n in [("steady", 80), ("tail", 240)]:
        rows = [
            json.loads(line)
            for suffix in ("A", "B")
            for line in (root / (stem + suffix) / "steady.jsonl").read_text().splitlines()
        ]
        for size in (1, 50, 1000):
            pairs = [tuple(r["arms"]) for r in rows if r["size"] == size]
            assert len(pairs) == 6 * n
            report(f"{stem}/{size}", pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--steady", action="store_true")
    args = parser.parse_args()
    main(args.root)
    if args.steady:
        after_navigation(args.root)
