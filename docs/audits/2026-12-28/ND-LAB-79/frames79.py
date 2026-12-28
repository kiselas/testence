"""Bound the part of a native stability check with no animation callback."""

import json
import sys
from itertools import pairwise
from pathlib import Path

from click79 import base, cell

from trace77 import Trace, orders  # isort: skip


def measure(path, item, trace):
    worker, n = item["worker"], item["n"]
    marks = base.read(path / f"marks-{n}.json")
    page = marks["page"]
    assert page["trusted"] and page["visible"]
    lo = max(x for x, _ in marks["bounds"]) - 0.1
    hi = min(y for _, y in marks["bounds"]) + 0.1
    assert lo <= hi and len(page["frames"]) < 200 and len(page["ticks"]) < 300
    spans = base.read(path / f"spans-{n}.json")
    k, _, _, start, stop, _ = trace.find(spans, 3, "click", "checkElementStates")
    assert k == item["click"]["id"]
    # Trim both ends so the interval remains inside the CDP command and
    # between the same two frame callbacks for all feasible offsets.
    edges = [page["input"], *(t for t in page["frames"] if t < page["click"]), page["click"]]
    assert edges == sorted(edges)
    widths = []
    for a, b in pairwise(edges):
        left = max(start + trace.hi, a + hi)
        right = min(stop + trace.lo, b + lo)
        widths.append((right - left, left, right))
    width, left, right = max(widths)
    return dict(
        worker=worker,
        n=n,
        first=k == min(i for i, row in trace.rpc.items() if row[1] == "click"),
        state=stop - start,
        no_frame=max(0, width),
        start=left,
        stop=right,
        page_ticks=sum(left < t + lo and t + hi < right for t in page["ticks"]),
        node_ticks=sum(left < t + trace.lo and t + trace.hi < right for t in trace.ticks),
    )


def analyze(folder, name):
    path = folder / name
    traces = {f"gw{i}": Trace(path, f"gw{i}") for i in range(4)}
    rows = [
        measure(path, item, traces[item["worker"]])
        for item in orders(folder, name, cell(folder, name)[0])
    ]
    first = [r for r in rows if r["first"]]
    assert len(rows) == 32 and len(first) == 4
    overlap = max(0, min(r["stop"] for r in first) - max(r["start"] for r in first))
    slow = [r for r in rows if r["state"] >= 100]
    print(folder.name, name, len(slow), round(overlap, 2))
    for r in slow:
        print(
            r["worker"],
            r["n"],
            r["first"],
            round(r["state"], 2),
            round(r["no_frame"], 2),
            r["page_ticks"],
            r["node_ticks"],
        )
    return dict(rows=rows, overlap=overlap)


if __name__ == "__main__":
    assert __debug__
    source, root = map(Path, sys.argv[1:])
    data = {}
    for folder in sorted(source.glob("probe*")):
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("p*-*")):
            if path.is_dir():
                data[f"{folder.name}/{path.name}"] = analyze(folder, path.name)
    assert len(data) == 20
    (root / "frames.json").write_text(json.dumps(data))
