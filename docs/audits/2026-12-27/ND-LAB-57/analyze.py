"""Bound each renderer interval with its own CDP request. Never subtract clock origins."""

import json
import math
import os
import sys
from bisect import bisect_left
from pathlib import Path
from statistics import median

from trial import CSS, REPEATS, cases

N = len(CSS) * REPEATS
FUZZ = 0.25


def gap(ticks, left, right):
    if left >= right:
        return 0
    start = bisect_left(ticks, left)
    stop = bisect_left(ticks, right)
    points = [left, *ticks[start:stop], right]
    return max(b - a for a, b in zip(points, points[1:]))


def validate(doc, mode, key):
    i, size, css = key
    assert (doc["i"], doc["size"], doc["css"], doc["mode"], doc["n"]) == (
        i,
        size,
        list(css),
        mode,
        N,
    )
    validate_clock(doc, mode, N)


def validate_clock(doc, mode, count):
    timeline = doc["timeline"]
    state = doc["state"]
    assert state["hidden"] is False
    assert timeline["origin"] == state["origin"] > 0
    assert state["end"] > state["begin"] > 0
    stamps = timeline["readings"]
    if mode == "raw":
        assert not stamps and not state["ticks"]
        return
    assert len(stamps) == count and all(len(s) == 4 for s in stamps), (count, len(stamps))
    for values in ([x for s in stamps for x in s], state["ticks"]):
        assert values and state["begin"] <= values[0] <= values[-1] <= state["end"]
        assert all(math.isfinite(x) for x in values) and values == sorted(values)


def measure(doc, rows):
    stamps = doc["timeline"]["readings"]
    if not stamps:
        return
    # Node = document + offset. Allow for quantization of performance.now().
    lo = max(r["sent"] - t[0] for r, t in zip(rows, stamps, strict=True)) - FUZZ
    hi = min(r["reply"] - t[3] for r, t in zip(rows, stamps, strict=True)) + FUZZ
    assert lo <= hi, (lo, hi)
    for r, (a, b, c, d) in zip(rows, stamps, strict=True):
        s, e = r["sent"], r["reply"]
        left, right = s - lo + FUZZ, e - hi - FUZZ
        r.update(
            offset_width=hi - lo,
            begin=a,
            end=d,
            query=b - a,
            fp=c - b,
            finish=d - c,
            inside=d - a,
            pre_low=max(0, a + lo - s - FUZZ),
            pre_high=a + hi - s + FUZZ,
            post_low=max(0, e - d - hi - FUZZ),
            post_high=e - d - lo + FUZZ,
            page_gap=gap(doc["state"]["ticks"], left, right),
            ticks=sum(left <= t <= right for t in doc["state"]["ticks"]),
        )
        assert r["pre_high"] >= r["pre_low"] and r["post_high"] >= r["post_low"]


def analyze(root, label, pairs):
    def read(suffix):
        return json.loads((root / (label + suffix)).read_bytes())

    mode = label.split("-")[0]
    py = read("-python.json")
    assert not py["malformed"]
    node = read("-node.json")
    beats = read("-pulse.json")
    assert beats == sorted(beats)
    docs = [json.loads(line) for line in (root / (label + ".jsonl")).read_text().splitlines()]
    calls = [r for r in node["calls"] if r[1] == "getAttribute"]
    assert len(calls) == len(py["calls"]) == len(docs) * N
    assert len({c[0] for c in calls}) == len(calls)
    assert max(
        a - start for (_, _, a, _, _), (_, _, start, _) in zip(py["calls"], calls, strict=True)
    ) <= min(b - stop for (_, _, _, b, _), (_, _, _, stop) in zip(py["calls"], calls, strict=True))
    cdp = node["cdp"]
    sent = [r[2] for r in cdp]
    assert sent == sorted(sent)
    series = []
    for pos, (doc, key) in enumerate(zip(docs, cases(pairs), strict=True)):
        validate(doc, mode, key)
        i, size, css = key
        rows = []
        for j in range(N):
            idx = pos * N + j
            k, method, start, stop = calls[idx]
            rid, strategy, a, b, error = py["calls"][idx]
            assert k == rid and strategy == "scan" and start <= stop and a <= b
            commands = cdp[bisect_left(sent, start) : bisect_left(sent, stop)]
            (q,) = [r for r in commands if r[4] == "querySelectorAll"]
            assert q[1] == "Runtime.callFunctionOn" and q[2] <= q[3] and q[5] is False
            if not error:
                assert q[3] <= stop
            assert beats[0] < q[2] and q[3] < beats[-1]
            rows.append(
                dict(
                    label=label,
                    i=i,
                    size=size,
                    index=j,
                    css=CSS.index(css[j // REPEATS]),
                    key=k,
                    wire=b - a,
                    rpc=stop - start,
                    pipe=b - a - (stop - start),
                    sent=q[2],
                    reply=q[3],
                    cdp=q[3] - q[2],
                    node_gap=gap(beats, q[2], q[3]),
                    error=error,
                    late=q[3] - stop,
                )
            )
        assert sum(r["wire"] for r in rows) <= doc["duration"] + 0.1
        measure(doc, rows)
        if mode == "spin":
            assert rows[10]["query"] >= 119.8 and rows[10]["page_gap"] >= 115
        if mode == "queue":
            x, y = doc["timeline"]["block"]
            assert rows[9]["end"] <= x < y <= rows[10]["begin"]
            assert y - x >= 119.8 and rows[10]["pre_low"] >= 100 and rows[10]["page_gap"] >= 100
            assert rows[10]["query"] < 20
        series.extend(rows)
    slow = [r for r in series if r["wire"] >= 100 or r["error"]]
    errors = [(d["i"], d["size"], d["errors"]) for d in docs if d["errors"]]
    print(
        label,
        len(series),
        "slow",
        len(slow),
        "longest",
        round(max(r["wire"] for r in series), 2),
        "faults",
        errors,
    )
    for row in slow:
        print(
            *[
                round(row[k], 2) if isinstance(row[k], float) else row[k]
                for k in (
                    "key",
                    "size",
                    "i",
                    "index",
                    "css",
                    "wire",
                    "pipe",
                    "cdp",
                    "node_gap",
                    "begin",
                    "pre_low",
                    "query",
                    "fp",
                    "post_low",
                    "page_gap",
                    "ticks",
                    "error",
                    "late",
                )
                if k in row
            ]
        )
    for n in (3, 1000):
        group = [d["duration"] for d in docs if d["size"] == n]
        print(n, "median 66", round(median(group), 3), "total", round(sum(group), 3))
    (root / (label + "-analysis.json")).write_text(json.dumps(series, indent=2))
    return not errors and not any(r["error"] for r in series)


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1])
    ok = [analyze(folder, label, 1 if label in ("spin", "queue") else 20) for label in sys.argv[2:]]
    assert ok and all(ok)
