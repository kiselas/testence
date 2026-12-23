"""Combine opposite-order trials. Ignore the rejected prototype (trialA)."""

import argparse
import json
from pathlib import Path
from statistics import median, quantiles


def show(case, pairs):
    left, right = zip(*pairs, strict=True)
    stats = {}
    for key, fn in (
        ("median", median),
        ("p95", lambda values: quantiles(values, n=20, method="inclusive")[-1]),
        ("sum", sum),
    ):
        stats[key] = [round(fn(arm), 2) for arm in (left, right)]
    print(
        json.dumps(
            dict(
                case=case,
                pairs=len(left),
                wins=sum(b < a for a, b in pairs),
                saving_pct=round(100 * (1 - sum(right) / sum(left)), 2),
                **stats,
            )
        )
    )


def main(root):
    for n in (1, 100, 1000):
        runs = [json.loads((root / key / f"{n}.json").read_text()) for key in ("trialB", "trialC")]
        for metric in ("first", "warm", "cycle", "follow"):
            group = []
            for key in ("list", "record", "report"):
                pairs = [(a[metric], b[metric]) for run in runs for a, b in run[key]]
                assert len(pairs) == 24
                show(f"{n}/{key}/{metric}", pairs)
                group.extend(pairs)
            show(f"{n}/all/{metric}", group)
    cycles = [
        json.loads(line)
        for key in ("cycleA", "cycleB")
        for line in (root / f"{key}.jsonl").read_text().splitlines()
    ]
    for n in (50, 1000):
        for metric in ("ms", "task"):
            pairs = [tuple(arm[metric] for arm in row["arms"]) for row in cycles if row["n"] == n]
            assert len(pairs) == 24
            show(f"workflow/{n}/{metric}", pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    main(parser.parse_args().root)
