"""Measure how much of the second read still overlaps a pending response."""

import sys
from pathlib import Path
from statistics import median

from trace77 import base, combine


def observations(path, worker):
    calls, node, cdp = combine(path, worker)
    net = base.read(path / f"node-{worker}.json")["network"]
    keys = [key for key, method, a, b in node.values() if method == "click"]
    assert len(net) == 2 * len(keys)
    for k, response in zip(keys, net[1::2], strict=True):
        assert node[k + 1][1] in ("evalOnSelectorAll", "getAttribute")
        j = k + 2
        while node[j][1] == "waitForSelector":
            j += 1
        assert j > k + 2 and node[j][1] == "evaluateExpression"
        x = node[k + 2][2]
        y = node[j - 1][3]
        assert node[k][2] <= response[0] <= y
        queries = [
            (s, t)
            for _, method, s, t, tag, e in cdp
            if x <= s < y and tag == "querySelectorAll" and t
        ]
        assert queries and queries[0][0] < node[k + 2][3]
        yield dict(
            key=k,
            worker=worker,
            path=path.name,
            start=x - response[0],
            wait=y - x,
            attempts=j - k - 2,
            queries=len(queries),
            first=queries[0][1] - queries[0][0],
            overlaps=j > k + 3 and queries[0][1] > node[k + 3][2],
        )


def report(folder):
    for arm in ("base", "candidate"):
        rows = [
            r
            for i in range(2)
            for w in range(4)
            for r in observations(folder / f"p{i}-{arm}", f"gw{w}")
        ]
        assert len(rows) == 64
        print(
            folder.name,
            arm,
            "before",
            sum(r["start"] < 0 for r in rows),
            "queries",
            sum(r["queries"] for r in rows),
            "overlaps",
            sum(r["overlaps"] for r in rows),
        )
        for kind, batch in (
            ("all", rows),
            ("single", [r for r in rows if r["attempts"] == 1]),
            ("multiple", [r for r in rows if r["attempts"] > 1]),
        ):
            if batch:
                print(
                    kind,
                    len(batch),
                    *(round(median(r[k] for r in batch), 2) for k in ("start", "first", "wait")),
                )


if __name__ == "__main__":
    assert __debug__
    for size in ("small", "large"):
        report(Path(sys.argv[1]).resolve() / f"probe-{size}-ab")
