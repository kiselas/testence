"""Partition sequential NextDish phase time, subtracting only direct child steps."""

import math
import sys
from collections import Counter
from pathlib import Path

from testence.evidence import read_serial_ledger
from testence.timing_aggregate import aggregate

PHASES = ("setup", "call", "teardown")


def duration(e):
    ms = e["duration_ms"]
    assert type(ms) in (float, int) and math.isfinite(ms) and ms >= 0
    return ms


def partition(events):
    assert events[0]["kind"] == "run.start" and events[-1]["kind"] == "run.end"
    owner = None
    seen = set()
    stack = []
    keys = set()
    elapsed = Counter()
    counts = Counter()
    balances = Counter()
    groups = Counter()
    per_parent = Counter()
    steps = Counter()
    for e in events:
        assert e["worker"] == "controller"
        kind = e["kind"]
        if kind == "test.start":
            assert owner is None and e["proof_id"] not in seen
            owner = e["proof_id"]
            seen.add(owner)
            phase = 0
            roots = 0.0
            spent = 0.0
        if kind not in ("step.start", "step.end", "test.phase", "test.end"):
            continue
        assert owner and e["proof_id"] == owner
        if kind == "step.start":
            key = (owner, e["step"])
            assert key not in keys and e["depth"] == len(stack) and phase < 3
            keys.add(key)
            stack.append([e, 0, 0.0])
        elif kind == "step.end":
            assert stack
            start, n, children = stack.pop()
            assert e["step"] == start["step"] and e["depth"] == len(stack) and n == e["children"]
            assert start["seq"] < e["seq"] and e["case_id"] == start["case_id"]
            total = duration(e)
            own = total - children
            assert own >= 0 and e["status"] in ("ok", "fail")
            if stack:
                stack[-1][1] += 1
                stack[-1][2] += total
            else:
                roots += total
            method = (e.get("operation") or {}).get("method")
            assert phase == 1 and not (method and n)
            key = "composite" if n else "typed" if method else "untyped"
            counts[key] += 1
            groups[key] += own
            steps[method or key, e["status"]] += own
            if n:
                per_parent[e["case_id"], e["step"]] = own
        elif kind == "test.phase":
            assert not stack and phase < 3 and e["phase"] == PHASES[phase]
            ms = duration(e)
            assert ms >= roots
            elapsed[e["phase"]] += ms
            balances[e["phase"]] += ms - roots
            spent += ms
            phase += 1
            roots = 0.0
        else:
            assert not stack and phase == 3 and duration(e) >= spent
            balances["inside_attempt"] += duration(e) - spent
            owner = None
    assert owner is None and not stack and len(seen) == 24
    assert counts == {"typed": 1783, "untyped": 527, "composite": 140}
    wall = duration(events[-1])
    assert abs(elapsed["call"] - balances["call"] - sum(groups.values())) < 0.001
    balances["outside_attempt"] = wall - sum(elapsed.values()) - balances["inside_attempt"]
    assert balances["outside_attempt"] >= 0
    assert abs(sum(balances.values()) + sum(groups.values()) - wall) < 0.001
    return elapsed, balances, groups, steps, per_parent


def mutations(events):
    start = next(i for i, e in enumerate(events) if e["kind"] == "step.start" and e["depth"] == 1)
    parent = next(i for i, e in enumerate(events) if e["kind"] == "step.end" and e["children"])
    i = next(i for i, e in enumerate(events) if e["kind"] == "test.phase" and e["phase"] == "call")
    cases = [
        (start, None),
        (start, dict(worker="gw1")),
        (start, dict(depth=0)),
        (start, dict(step="lost")),
        (start, dict(proof_id="other")),
        (parent, dict(children=0)),
        (parent, dict(duration_ms=0)),
        (i, dict(phase="setup")),
        (i, dict(duration_ms=float("nan"))),
        (i, dict(duration_ms=1)),
        (i, None),
        (-1, dict(duration_ms=1)),
    ]
    for pos, change in cases:
        damaged = events.copy()
        if change is None:
            del damaged[pos]
        else:
            damaged[pos] = dict(damaged[pos], **change)
        try:
            partition(damaged)
        except AssertionError:
            continue
        raise AssertionError("invalid input accepted")
    print("rejected", len(cases))


def compact(c):
    return {k: round(v / 1000, 3) for k, v in c.items()}


def main(suite):
    for tag in "nopqst":
        events = list(read_serial_ledger(suite / "runs" / f"s8295-ch{tag}-pairedcss"))
        summary = aggregate(events)
        assert not summary["issues"] and len(summary["workers"]) == 1
        elapsed, balance, groups, steps, parents = partition(events)
        for phase in PHASES:
            assert abs(elapsed[phase] - summary["phases_ms"][phase]) < 0.051
        assert abs(balance["inside_attempt"] - summary["attempt_overhead_ms"]) < 0.051
        assert abs(balance["outside_attempt"] - summary["outside_attempt_ms"]) < 0.051
        print(tag, round(summary["wall_ms"] / 1000, 3), compact(balance), compact(groups))
        print("steps", compact(dict(steps.most_common(7))))
        print("top composite", compact(dict(parents.most_common(3))))
        if tag == "s":
            mutations(events)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]))
