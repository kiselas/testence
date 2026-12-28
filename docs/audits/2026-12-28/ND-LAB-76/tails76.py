"""Bound concurrent slow CDP commands using enclosing RPCs on the same host."""

import itertools
import json
import sys
from pathlib import Path
from statistics import median

from read76 import base, combine


def commands(path, worker):
    calls, node, cdp = combine(path, worker)
    # Node receives after the worker starts sending and responds before dispatch.
    lo = max(x - node[i][2] for i, m, x, s, y in calls)
    hi = min(y - node[i][3] for i, m, x, s, y in calls)
    assert lo <= hi
    for _, method, a, b, tag, err in cdp:
        if b is None or b - a < 200:
            continue
        owners = [
            (k, m, stop - start, v - u)
            for k, m, start, sent, stop in calls
            for _, _, u, v in [node[k]]
            if u <= a < v
        ]
        yield dict(
            worker=worker,
            cmd=tag or method,
            dur=b - a,
            begin=a + hi,
            end=b + lo,
            uncertainty=hi - lo,
            owners=owners,
        )


def tails(root):
    for name in sorted(base.read(root / "times.json")["results"]):
        groups = [list(commands(root / name, f"gw{w}")) for w in range(4)]
        best = 0
        for group in itertools.product(*groups):
            start = max(r["begin"] for r in group)
            overlap = min(r["end"] for r in group) - start
            if overlap > best:
                best = overlap
                chosen = group
        if best > 0:
            print(
                name, round(best, 2), "uncertainty", round(max(r["uncertainty"] for r in chosen), 3)
            )
            for r in chosen:
                print(
                    r["worker"],
                    r["cmd"],
                    round(r["dur"], 2),
                    [(k, m, round(x, 2), round(y, 2)) for k, m, x, y in r["owners"]],
                )


def misses(root):
    for path in sorted((root / "pulses").glob("*/samples.jsonl")):
        data = list(map(json.loads, path.read_bytes().splitlines()))
        for case in sorted({r["case"] for r in data if r["case"].endswith("-short")}):
            rows = [r for r in data if r["case"] == case and not r["ok"]]
            gaps = []
            for row in rows:
                samples = row["samples"]
                before = [end for start, end, _ in samples if end <= row["start"]]
                after = [start for start, end, _ in samples if start >= row["end"]]
                if (
                    before
                    and after
                    and not any(a < row["end"] and b > row["start"] for a, b, n in samples)
                ):
                    gaps.append(min(after) - max(before))
            print(
                path.parent.name,
                case,
                len(rows),
                len(gaps),
                round(median(gaps), 2) if gaps else "-",
            )
        print(
            "negative searches",
            path.parent.name,
            [len(r["samples"]) for r in data if not r["case"].endswith(("-short", "-stable"))],
        )


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1]).resolve()
    for folder in (root, root / "extra"):
        tails(folder / "probe")
        misses(folder)
