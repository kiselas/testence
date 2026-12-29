"""Partition stock pytest wall time and check for long transport pauses in probe."""

import json
import sys
from pathlib import Path
from statistics import median

from report78 import ARMS, base, combine, stats

from elapsed77 import clock  # isort: skip
from tails76 import commands  # isort: skip


def delays(folder):
    for arm in ARMS:
        rows = base.read(folder / f"{arm}.json")
        print(folder.name, arm, len(rows))
        for kind, subset in [
            ("instant", [r for r in rows if not any(r["asked"])]),
            ("delayed", [r for r in rows if any(r["asked"])]),
        ]:
            sums = {
                k: round(sum(r[k] for r in subset), 2)
                for k in (
                    "check",
                    "waiting_lo",
                    "waiting_hi",
                    "ready_lo",
                    "ready_hi",
                    "js",
                    "query_ms",
                    "outside",
                    "host",
                )
            }
            print(kind, len(subset), sums)
        for k in ("attempts", "hits"):
            print(k, sum(r[k] > 1 for r in rows))
        extra = [r for r in rows if r["hits"] > 1]
        print("extra", [(r["number"], r["asked"], r["matches"][:-1]) for r in extra])
    long = []
    queries = []
    transport = []
    for name in base.read(folder / "times.json"):
        for i in range(4):
            path = folder / name
            worker = f"gw{i}"
            long.extend(dict(name=name, **r) for r in commands(path, worker))
            calls, node, cdp = combine(path, worker)
            for k, method, a, s, b in calls:
                if method in (
                    "waitForSelector",
                    "click",
                    "fill",
                    "getAttribute",
                    "evaluateExpression",
                ):
                    transport.append((b - a - (node[k][3] - node[k][2]), name, worker, k, method))
            queries.extend(
                (b - a, name, worker, k)
                for k, _, a, b, tag, _ in cdp
                if b is not None and tag == "querySelectorAll"
            )
    print("cdp >=200", len(long), max(long, key=lambda r: r["dur"], default=None))
    print("querySelectorAll", stats([r[0] for r in queries]), max(queries))
    print("rpc outside Node", stats([r[0] for r in transport]), max(transport))
    (folder / "long.json").write_text(json.dumps(long))


def stock(folder):
    times = base.read(folder / "times.json")
    rows = {key: clock(folder / key) for key in times}
    (folder / "elapsed.json").write_text(json.dumps(rows))
    print(folder.name, "last worker attempts", [r["attempts"] for r in rows.values()])
    for key in ("before", "setup", "s45", "other", "rest", "gaps", "after", "pytest"):
        changes = [rows[f"p{i}-candidate"][key] - rows[f"p{i}-base"][key] for i in range(4)]
        print(key, [round(x, 2) for x in changes], round(median(changes), 2))
    for arm in ARMS:
        rows = base.read(folder / f"{arm}.json")
        print(
            arm,
            "p50/p95/max",
            {k: stats([r[k] for r in rows]) for k in ("s4", "s5", "s45", "attempt")},
        )
        print("slowest s45", max(rows, key=lambda r: r["s45"]))


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1]).resolve()
    for size in ("small", "large"):
        delays(root / f"probe-{size}")
        stock(root / f"stock-{size}")
