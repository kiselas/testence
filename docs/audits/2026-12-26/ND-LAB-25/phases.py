"""Join the two clocks by ID. Count overlapping CDP intervals only once."""

import json
import sys
from bisect import bisect_left
from copy import deepcopy
from pathlib import Path
from statistics import median, quantiles


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def overlap(start, end, ranges):
    # Input may contain concurrent RPCs or a command left pending after a timeout.
    total = 0
    cursor = start
    for a, b in ranges:
        if a >= end:
            break
        if b > cursor:
            total += max(0, min(end, b) - max(cursor, a))
            cursor = b
    return total


def align(py, node):
    left, right = py["calls"], node["calls"]
    assert left and len({r[0] for r in left}) == len(left)
    lower, upper = [], []
    for (key, method, s, f, t), (rid, name, a, b) in zip(left, right, strict=True):
        assert (key, method) == (rid, name) and s <= f <= t and a <= b
        lower.append(s - a)
        upper.append(t - b)
    lo, hi = max(lower), min(upper)
    assert lo <= hi, (lo, hi)
    return lo, hi


def intervals(py, node):
    lo, hi = align(py, node)
    shift = (lo + hi) / 2
    commands = py["calls"]
    starts = [r[2] for r in commands]
    assert starts == sorted(starts)
    rpc = node["cdp"]
    assert len({r[0] for r in rpc}) == len(rpc) and all(0 <= a <= b for _, _, a, b in rpc)
    assert [r[2] for r in rpc] == sorted(r[2] for r in rpc)
    gc = py["gc"]
    pauses = []
    for (s, begin, n), (t, end, m) in zip(gc[::2], gc[1::2], strict=True):
        assert (begin, end, n) == ("start", "stop", m) and s <= t
        pauses.append((s, t))
    first = 0
    for x, y in zip(py["steps"][::2], py["steps"][1::2], strict=True):
        case, step, _, _, begin_step = x
        end_step = y[3]
        assert (
            x[:2] == y[:2]
            and x[2] == "step.start"
            and y[2] == "step.end"
            and x[3] <= begin_step < end_step <= y[4]
        )
        i, j = bisect_left(starts, begin_step), bisect_left(starts, end_step)
        assert i < j
        prev = begin_step
        pre = post = driver = busy = 0
        methods = []
        for k in range(i, j):
            key, method, s, f, t = commands[k]
            _, _, a, b = node["calls"][k]
            assert prev <= s <= t <= end_step
            prev = t
            pre += a + shift - s
            post += t - b - shift
            driver += b - a
            while first < len(rpc) and rpc[first][3] <= a:
                first += 1
            active = []
            for q in range(first, len(rpc)):
                _, op, u, v = rpc[q]
                if u >= b:
                    break
                if v > a:
                    active.append((u, v))
                    methods.append((round(min(b, v) - max(a, u), 3), op))
            busy += overlap(a, b, active)
        outside = end_step - begin_step - pre - post - driver
        assert min(outside, pre, post, driver - busy) > -0.001
        yield dict(
            case=case,
            step=step,
            wall=end_step - begin_step,
            head=commands[i][2] - begin_step,
            tail=end_step - commands[j - 1][4],
            outside=outside,
            pre=pre,
            post=post,
            node=driver - busy,
            cdp=busy,
            gc=overlap(begin_step, end_step, pauses),
            first=commands[i][0],
            calls=j - i,
            error=(hi - lo) * (j - i) / 2,
            peak=max(methods, default=(0, "-")),
        )


def wire(rows, py, node, cycles, *, previews=30):
    lo, hi = align(py, node)
    shift = (lo + hi) / 2
    index = {(case, step, kind): stamp for case, step, kind, stamp, _ in py["steps"]}
    by_case = {r["case"]: r for r in rows if r["step"] == f"s{previews + 5}"}
    assert len(py["posts"]) == len(node["fetches"]) == len(cycles)
    for r, (request, response, begin, finish, headers) in zip(cycles, node["fetches"], strict=True):
        case = r["case"]
        line, entry, sent = py["posts"][case]
        click = index[case, f"s{previews + 4}", "step.start"]
        stop = index[case, f"s{previews + 5}", "step.end"]
        assert click <= line <= entry <= sent <= stop
        assert (
            click <= request + shift <= response + shift <= stop and 0 <= begin <= finish <= headers
        )
        by_case[case].update(wait=headers - finish, server=sent - line, line=line - click)


def analyze(path):
    py, node = read(path / "python.json"), read(path / "driver.json")
    cycles = lines(path / "cycles.jsonl")
    events = lines(path / "source/run.jsonl")
    assert len(cycles) == 48 and len(events) == 4988
    for (case, step, kind, *_), event in zip(
        py["steps"], (e for e in events if e["kind"] in ("step.start", "step.end")), strict=True
    ):
        assert (case, step, kind) == (event["test"], event["step"], event["kind"])
    rows = list(intervals(py, node))
    assert len(rows) == len(cycles) * 35
    if path.name.endswith("Wire"):
        wire(rows, py, node, cycles)
    else:
        assert not py.get("posts") and not node.get("fetches")
    if path.name == "pilot":
        assert rows[1]["first"] == node["injected"] and rows[1]["node"] >= 65
        assert rows[33]["first"] == py["injected"] and rows[33]["pre"] >= 55
        assert rows[34]["wall"] >= 145
        for r in (rows[1], rows[33], rows[34]):
            show(r)
    else:
        assert py["injected"] is None and node["injected"] is None
    measured = {r["case"] for r in cycles if r["fault"] == "ok" and r["i"] >= 0}
    assert len(measured) == 40
    selected = [r for r in rows if r["case"] in measured]
    assert len(selected) == 1400
    times = [r["cycle"] for r in cycles if r["case"] in measured]
    lo, hi = align(py, node)
    print(
        path.name,
        len(py["calls"]),
        len(node["cdp"]),
        "offset width",
        round(hi - lo, 4),
        "cycle p50 p95 sum",
        *[
            round(v, 2)
            for v in (median(times), quantiles(times, n=20, method="inclusive")[-1], sum(times))
        ],
    )
    for r in selected:
        if r["wall"] >= 300:
            show(r)
    print(
        "max GC, outside, pre+post",
        *[round(max(r[k] for r in selected), 2) for k in ("gc", "outside")],
        round(max(r["pre"] + r["post"] for r in selected), 2),
    )
    if path.name.endswith("Wire"):
        slow = [r for r in selected if r["wall"] >= 300 and r["step"] == "s35"]
        if slow:
            print(
                "s35 slow",
                len(slow),
                [
                    (k, round(min(r[k] for r in slow), 2), round(max(r[k] for r in slow), 2))
                    for k in ("wait", "server", "cdp", "line")
                ],
            )
    return rows


def show(r):
    print(
        r["case"],
        r["step"],
        r["first"],
        r["calls"],
        *[round(r[k], 2) for k in ("wall", "outside", "pre", "post", "node", "cdp", "gc", "error")],
        r["peak"],
        round(r.get("wait", 0), 2),
    )


def controls(path):
    assert overlap(0, 10, [(0, 3), (1, 2), (2, 9), (3, 12)]) == 10
    assert overlap(0, 10, [(-2, 1), (3, 4), (4, 6), (9, 20)]) == 5
    py, node = read(path / "python.json"), read(path / "driver.json")
    for fault in ("lost", "method", "clock", "duplicate", "cdp"):
        changed = deepcopy(node)
        if fault == "lost":
            changed["calls"].pop(9)
        elif fault == "method":
            changed["calls"][9][1] = "wrong"
        elif fault == "clock":
            changed["calls"][9][3] += 500
        elif fault == "duplicate":
            changed["calls"][9][0] = changed["calls"][8][0]
        else:
            changed["cdp"][1][0] = changed["cdp"][0][0]
        try:
            list(intervals(py, changed))
        except (AssertionError, ValueError):
            continue
        raise AssertionError(f"accepted {fault}")
    print("rejected 5 trace mutations")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    controls(root / "pilot")
    for name in sys.argv[2:]:
        data = analyze(root / name)
        (root / name / "phases.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in data), encoding="utf-8"
        )
