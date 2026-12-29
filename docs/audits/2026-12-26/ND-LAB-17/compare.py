"""Check all rows, then split slow browser requests on the server clock."""

import sys
from pathlib import Path
from statistics import median, quantiles

from wire import check_timings, lines


def verify(folder):
    check_timings(folder)
    rows = lines(folder / "wire.jsonl")
    for row, original in zip(rows, lines(folder / "latency.jsonl"), strict=True):
        assert original.items() <= row.items()
    return rows


def compare(root):
    plain, padded = [verify(root / label) for label in ("plain", "padded")]
    for pair in zip(plain, padded, strict=True):
        a, b = pair
        assert all(a[k] == b[k] for k in ("n", "i", "arm", "first"))
        assert a["pad"] == 0 and b["pad"] == 4096
        assert b["length"] - a["length"] == 4096

    for rows in (plain, padded):
        for size in (2, 100):
            batch = [r for r in rows if r["n"] == size and r["i"] >= 0]
            cycles = [r["cycle"] for r in batch]
            print(
                rows[0]["pad"],
                size,
                len(batch),
                "p50/p95/mean",
                *[
                    round(v, 2)
                    for v in (
                        median(cycles),
                        quantiles(cycles, n=20, method="inclusive")[-1],
                        sum(cycles) / len(cycles),
                    )
                ],
            )
            for slow in (False, True):
                subset = [r for r in batch if (r["response"] >= 500) == slow]
                if not subset:
                    continue
                print("slow" if slow else "fast", len(subset))
                if slow:
                    print("cases", [(r["i"], r["arm"], r["first"] == r["arm"]) for r in subset])
                stages = ("accepted", "worker_start", "reading", "line", "parsed", "entry", "sent")
                spans = {b: [r[b] - r[a] for r in subset] for a, b in zip(stages, stages[1:])}
                for key in ("accepted", "response", "saved", "queue", "cycle"):
                    spans[key] = [r[key] for r in subset]
                print(
                    "min/median/max",
                    {
                        k: tuple(round(t, 3) for t in (min(v), median(v), max(v)))
                        for k, v in spans.items()
                    },
                )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    compare(Path(sys.argv[1]))
