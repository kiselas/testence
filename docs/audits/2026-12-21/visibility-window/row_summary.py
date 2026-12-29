"""Validate both directions and summarize paired row costs in milliseconds."""

import argparse
import json
import math
from pathlib import Path


def summarize(root, stems, rounds):
    samples = {}
    for reverse, stem in enumerate(stems):
        rows = (root / f"rows-{stem}.jsonl").read_text(encoding="utf-8").splitlines()
        for line in rows:
            row = json.loads(line)
            assert row["reverse"] is bool(reverse)
            assert all(math.isfinite(row[k]) and row[k] > 0 for k in ("ms", "task"))
            key = reverse, row["n"], row["i"], row["name"]
            assert key not in samples
            samples[key] = row
    for n in (1, 50, 1000):
        names = ("combined", "within", "heading")
        metrics = {name: [] for name in names}
        for reverse in (0, 1):
            for i in range(rounds):
                position = (0, n // 2, n - 1)[(i // 3) % 3]
                for name in names:
                    row = samples.pop((reverse, n, i, name))
                    assert row["index"] == position
                    metrics[name].append(row)
        base = metrics["combined"]
        for name, arm in metrics.items():
            total = sum(r["ms"] for r in arm)
            cost = sum(r["task"] for r in arm)
            wins = sum(r["ms"] < b["ms"] for r, b in zip(arm, base, strict=True))
            saving = 1 - total / sum(b["ms"] for b in base)
            cpu = 1 - cost / sum(b["task"] for b in base)
            print(n, name, len(arm), f"{total:.2f} {saving:.2%} {cost:.2f} {cpu:.2%}", wins)
    assert not samples


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--reads", nargs=2, default=("c", "d"))
    parser.add_argument("--actions", nargs=2, default=("g", "h"))
    args = parser.parse_args()
    summarize(args.root, args.reads, 24)
    summarize(args.root, args.actions, 9)
