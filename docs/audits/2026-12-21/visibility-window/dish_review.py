"""Validate and separate layout and detection times on matched NextDish steps."""

import json
import math
import statistics
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path

from dish_clock import FIELD, split
from nd_collection_review import checked, join
from review import identity

from testence.metrics import load_run


def measurement(clock):
    assert all(math.isfinite(t) for t, _ in clock["marks"])
    phase, until, lag = split(clock)
    at = clock["marks"][-1][0]
    low, high = [
        max(0, min(clock["elapsed"], clock["elapsed"] - at + sign * clock["error"]))
        for sign in (-1, 1)
    ]
    assert low <= lag <= high
    return clock["elapsed"], until, lag, clock["error"], phase, low, high


def collect(events, groups, mode):
    join(groups, events, mode)
    steps = {
        (*identity(e), e["step"]): e["target"] or "" for e in events if e["kind"] == "step.start"
    }
    ends = [e for e in events if e["kind"] == "test.end"]
    result = {}
    for group, end in zip(groups, ends, strict=True):
        for row in group["samples"]:
            target = steps[(*identity(end), row["step"])]
            assert ("clock" in row) == (target == FIELD.describe()), "misattributed clock"
            if "clock" not in row:
                continue
            assert row["kind"] == "css" and row["exact"] and row["status"] == "ok"
            clock = row["clock"]
            assert abs(clock["elapsed"] - row["ns"] / 1e6) < 1e-4
            key = (*identity(end)[:2], row["step"], row["assertion"])
            assert key not in result
            result[key] = measurement(clock)
    assert len(result) == 23
    return result


def percentile(values):
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]


def show(label, rows):
    print(label, len(rows), end=" ")
    if rows:
        print(dict(Counter(r[4] for r in rows)), "max error", round(max(r[3] for r in rows), 2))
        for i, col in enumerate(("total", "until", "lag")):
            values = [r[i] for r in rows]
            print(
                col,
                *[
                    round(v, 2)
                    for v in (
                        sum(values),
                        statistics.median(values),
                        percentile(values),
                        max(values),
                    )
                ],
            )
        print("lag p95 bounds", *[round(percentile([r[i] for r in rows]), 2) for i in (5, 6)])
    else:
        print()


def verify(suite, number, mode):
    run = "nd058-" + number
    path = suite / "runs" / run
    trace = suite / ".local" / "tmp" / (run + "-text.jsonl")
    checked(path, trace, mode)
    events = load_run(path)
    groups = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    result = collect(events, groups, mode)
    for fault in (
        "missing",
        "late",
        "wrong",
        "duration",
        "unstable",
        "uncertain",
        "infinite",
        "extra",
    ):
        bad = deepcopy(groups)
        rows = [s for g in bad for s in g["samples"]]
        target = next(s for s in rows if "clock" in s)
        clock = target["clock"]
        if fault == "missing":
            del target["clock"]
        elif fault == "late":
            clock["marks"] = [[clock["elapsed"] + 20, True]]
        elif fault == "wrong":
            clock["marks"] = [[0, False]]
        elif fault == "duration":
            clock["elapsed"] += 10
        elif fault == "unstable":
            clock["marks"] = [[-10, True], [0, False], [1, True]]
        elif fault == "uncertain":
            clock["error"] = 6
        elif fault == "infinite":
            clock["marks"] = [[-math.inf, True]]
        else:
            next(s for s in rows if "clock" not in s)["clock"] = clock
        try:
            collect(events, bad, mode)
        except AssertionError:
            continue
        raise AssertionError(f"accepted {fault}")
    print("eight observer corruptions rejected")
    show(number, list(result.values()))
    show("delayed", [r for r in result.values() if r[4] == "delayed"])
    return result


def main(suite, numbers):
    pooled = []
    for old, new in zip(numbers[::2], numbers[1::2], strict=True):
        a, b = verify(suite, old, "two"), verify(suite, new, "combined")
        assert a.keys() == b.keys()
        pairs = [(a[k], b[k]) for k in a]
        pooled.extend(pairs)
        print(
            "wins",
            sum(x[0] > y[0] for x, y in pairs),
            "lag wins",
            sum(x[2] > y[2] for x, y in pairs),
        )
    for group in ("all", "delayed", "ready", "boundary"):
        selected = [(x, y) for x, y in pooled if group == "all" or x[4] == y[4] == group]
        for i, name in enumerate(("two", "combined")):
            show(group + " " + name, [p[i] for p in selected])
    print("phase pairs", dict(Counter((a[4], b[4]) for a, b in pooled)))


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:])
