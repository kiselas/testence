"""Separate early CDP work and compare matching paths including the visible result."""

import sys
from pathlib import Path
from statistics import median

from trace81 import overlap, read


def summary(data):
    return [round(f(data), 3) for f in (min, median, max)]


def study(root):
    data = read(root / "trace.json")
    by_path = {}
    counts = {}
    for item in data:
        i = int(item["name"].split("-")[0][1:])
        pair = by_path.setdefault((i, item["variant"]), {})
        arm = item["probe"]
        assert arm not in pair
        pair[arm] = item
        if not arm:
            continue
        node = read(root / item["name"] / item["worker"])
        (call,) = [row for row in node["calls"] if row[0] == item["rpc_id"]]
        _, method, start, stop = call
        assert method == "click"
        (query,) = [
            row for row in node["cdp"] if start <= row[2] < stop and row[4] == "querySelectorAll"
        ]
        assert abs(query[2] - start - item["pre"]) < 0.001
        ev = [
            (a, b)
            for _, cmd, a, b, tag, err in node["cdp"]
            if start <= a < query[2] and cmd == "Runtime.evaluate" and not err
        ]
        counts[len(ev)] = counts.get(len(ev), 0) + 1
        item["evaluations"] = overlap(start, query[2], ev)
        item["first_eval"] = min(query[2], ev[0][1]) - ev[0][0] if ev else 0
    assert len(by_path) == 132 and all(len(p) == 2 for p in by_path.values())
    print("evaluations", counts)
    for first in (True, False):
        pairs = [
            (p[False], p[True])
            for p in by_path.values()
            if p[False]["first"] == p[True]["first"] == first
        ]
        print("first", first, "matched", len(pairs))
        for key in ("goto", "click", "visible", "path_ms"):
            print(key, "probe minus stock", summary([b[key] - a[key] for a, b in pairs]))
        rows = [r for r in data if r["probe"] and r["first"] == first]
        for key in ("evaluations", "first_eval", "send"):
            print(key, summary([r[key] for r in rows]))
        slow = [r for r in rows if r["state"] >= 100]
        if slow:
            for key in ("state", "frame_gap", "page_ticks", "node_ticks", "outside"):
                print("slow", key, summary([r[key] for r in slow]))
            print("at least 100 ms shared with gap", sum(r["frame_gap"] >= 100 for r in slow))
    for row in sorted([r for r in data if r["probe"]], key=lambda r: -r["click"])[:6]:
        print(
            row["name"],
            row["worker"],
            row["variant"],
            *[
                round(row[k], 2)
                for k in (
                    "click",
                    "outside",
                    "driver",
                    "cdp",
                    "state",
                    "frame_gap",
                    "page_ticks",
                    "node_ticks",
                )
            ],
        )
    times = read(root / "times.json")
    delta = [b - a for a, b in zip(times["base"], times["new"], strict=True)]
    print("wall seconds", summary(times["base"]), summary(times["new"]), summary(delta))


if __name__ == "__main__":
    assert __debug__
    study(Path(sys.argv[1]).resolve())
