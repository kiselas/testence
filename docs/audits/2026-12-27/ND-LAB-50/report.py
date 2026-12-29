"""Bound overlap with checkElementStates using the physical pointerdown event."""

import json
import math
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-48"))
from measure import compare, orders, read  # noqa: E402

THRESHOLD = 300


def gap(points):
    return max(b - a for a, b in zip(points, points[1:]))


def unpack(entry, mode):
    _, trusted, visible, down, click, values = entry
    assert trusted is visible is True
    dish, _, start, delay, hidden, busy_start, busy_end, n, *both = values
    assert dish == 12 and delay == 0 and hidden == 0 and 0 < start <= down <= click
    assert type(n) is int and n >= 0 and len(both) > n
    frames = both[:n]
    m = both[n]
    timers = both[n + 1 :]
    assert type(m) is int and m == len(timers)
    assert all(type(v) in (int, float) and math.isfinite(v) for v in values)
    for channel in (frames, timers):
        assert channel and channel[0] <= down
        assert channel == sorted(channel) and all(start <= v <= click for v in channel)
    if mode == "spin":
        assert start <= busy_start < busy_end <= down and busy_end - busy_start >= 99.9
        assert frames and timers and min(frames[0], timers[0]) >= busy_end
    else:
        assert busy_start == busy_end == 0
    return dict(start=start, down=down, frames=frames, timers=timers)


def partition(row, clock):
    start, down = clock["start"], clock["down"]
    assert abs(down - start - row["down"]) < 0.01
    frames = [start, *[t for t in clock["frames"] if t <= down], down]
    timers = [start, *[t for t in clock["timers"] if t <= down], down]
    # The event occurs between sending mousePressed and receiving its reply.
    # Include the 0.5 ms margin at each edge for document clock rounding.
    a, b = row["pressed"]
    assert row["seek"] + row["states"] <= a <= b
    left = down + row["seek"] - a + 0.5
    right = down + row["seek"] + row["states"] - b - 0.5
    # Longest observed callback gap, including an initial or final partial gap.
    x, y = max(zip(frames, frames[1:]), key=lambda v: v[1] - v[0])
    inside = [t for t in timers[1:-1] if x < t < y]
    row.update(
        frame_gap=y - x,
        timer_gap=gap(timers),
        timer_inside=gap([x, *inside, y]),
        frame_at=x - start,
        frame_end=y - start,
        ticks=len(inside),
        overlap=max(0, min(right, y) - max(left, x)),
        uncertainty=b - a,
        first_frame=frames[1] - start,
        first_timer=timers[1] - start,
    )
    assert 0 <= row["overlap"] <= row["states"] + 0.001


def block(path, mode):
    clocks = {}

    def extract(file):
        node = read(file)
        worker = file.stem.removeprefix("node-")
        assert worker not in clocks
        samples = clocks[worker] = []
        for i, event in enumerate(node["frames"]):
            if i % 3 or mode == "base":
                assert len(event[-1]) == 4
            else:
                samples.append(unpack(event, mode))
                event[-1] = event[-1][:4]
        return node

    rows, identity, timing = orders(path, "eager", read_node=extract)
    first = [r for r in rows if r["index"] == 1]
    assert len(first) == 12 and sum(r["first"] for r in first) == 4
    for worker, samples in clocks.items():
        local = [r for r in first if r["worker"] == worker]
        assert local[0]["first"]
        if mode != "base":
            for row, clock in zip(local, samples, strict=True):
                partition(row, clock)
        for row in local:
            row["mode"] = mode
    return first, identity, timing


def dist(group, key):
    vals = sorted(r[key] for r in group)
    return [
        round(f, 3)
        for f in (
            min(vals),
            statistics.median(vals),
            vals[math.ceil(0.95 * len(vals)) - 1],
            max(vals),
        )
    ]


def describe(group):
    if not group:
        print("empty")
        return
    print(len(group), "states>=300", sum(r["states"] >= THRESHOLD for r in group))
    for k in (
        "step",
        "rpc",
        "seek",
        "states",
        "pipe",
        "frame_gap",
        "timer_gap",
        "timer_inside",
        "ticks",
        "overlap",
        "uncertainty",
        "first_frame",
        "first_timer",
    ):
        if k in group[0]:
            print(k, dist(group, k))
    if "overlap" in group[0]:
        print(
            "large frames",
            sum(r["frame_gap"] >= THRESHOLD for r in group),
            "timer >=100",
            sum(r["timer_gap"] >= 100 for r in group),
        )


def analyze(root):
    pilot, ref, _ = block(root / "spin", "spin")
    print("known blocking interval")
    describe(pilot)
    times = {"base": [], "clocks": []}
    all_rows = []
    for series in ("pairs", "reverse"):
        samples, rows = collect(root / series, ref)
        print(series)
        summarize(rows, samples)
        for key in times:
            times[key].extend(samples[key])
        all_rows.extend(rows)
    print("combined")
    summarize(all_rows, times)
    (root / "combined.json").write_text(
        json.dumps(dict(pilot=pilot, rows=all_rows, times=times), indent=2)
    )


def collect(root, ref):
    times = read(root / "times.json")
    assert set(times) == {"base", "clocks"} and all(len(v) == 8 for v in times.values())
    all_rows = []
    for i in range(8):
        pair = []
        for mode in ("base", "clocks"):
            batch, identity, timing = block(root / f"p{i}-{mode}", mode)
            assert identity == ref
            for row in batch:
                row["series"] = root.name
            all_rows.extend(batch)
            pair.append(timing)
        assert compare(*pair)["workload"]["wall_change_pct"] is not None
    return times, all_rows


def summarize(all_rows, times):
    for mode in ("base", "clocks"):
        print(mode, "wall median/sum", statistics.median(times[mode]), sum(times[mode]))
        for cold in (True, False):
            group = [r for r in all_rows if r["mode"] == mode and r["first"] == cold]
            print(mode, "cold" if cold else "rest")
            describe(group)
    delta = [b - a for a, b in zip(times["base"], times["clocks"], strict=True)]
    print("paired", statistics.median(delta), "faster", sum(d < 0 for d in delta))
    slow = [r for r in all_rows if r["mode"] == "clocks" and r["states"] >= THRESHOLD]
    print("slow")
    describe(slow)
    if slow:
        print("peak", max(slow, key=lambda r: r["states"]))
        print("min overlap fraction", min(r["overlap"] / r["states"] for r in slow))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    analyze(Path(sys.argv[1]))
