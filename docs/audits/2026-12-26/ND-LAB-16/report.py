"""Reconcile each synthetic step and independent result before calculating savings."""

import json
import re
import sys
from collections import Counter
from copy import deepcopy
from itertools import groupby
from pathlib import Path
from statistics import median, quantiles


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def check(case, rows):
    match = re.fullmatch(r"([a-z-]+)-([0-9]+)-(-?[0-9]+)-[01]", case)
    assert match, case
    fault, size, i = match.groups()
    stopped = fault in ("duplicate", "renamed")
    methods = [None, "fill"] if stopped else [None, "fill", "expect_text", "click", "expect_text"]
    steps = [e for e in rows if e["kind"] in ("step.start", "step.end")]
    assert [(e["kind"], e["step"]) for e in steps] == [
        (kind, f"s{idx + 1}") for idx in range(len(methods)) for kind in ("step.start", "step.end")
    ], case
    for kind in ("step.start", "step.end"):
        events = [e for e in rows if e["kind"] == kind]
        assert [e["step"] for e in events] == [f"s{j + 1}" for j in range(len(methods))], case
        assert [(e.get("operation") or {}).get("method") for e in events] == methods, case
    failed = stopped or fault == "wrong-ui"
    assert [e["status"] for e in events] == ["ok"] * (len(events) - 1) + [
        "fail" if failed else "ok"
    ], case
    for event in events[1:]:
        assert event["children"] == 0 and not event.get("weakenings")
        if event["status"] == "ok":
            assert event["operation"]["dispatch"] == "returned", case
    expected = []
    if not stopped:
        n = int(size)
        pos = (0, n // 2, n - 1)[int(i) % 3]
        assert events[1]["fingerprint"]["id"] == f"unit{pos}", case
        expected.extend(
            [
                ("updated", "ui", "passed", "s3"),
                ("saved", "ui", "failed" if failed else "passed", "s5"),
            ]
        )
        if not failed:
            expected.append(("persisted", "api", "passed" if fault == "ok" else "failed", None))
    actual = []
    for r in rows:
        if r["kind"] == "assertion":
            assert r["claim_id"] == "unit"
            actual.append((r["assertion_id"], r["oracle_kind"], r["outcome"], r.get("step")))
    assert actual == expected, (case, actual, expected)
    oracles = [r for r in rows if r["kind"] == "oracle"]
    assert len(oracles) == int(len(expected) == 3)
    if oracles:
        assert oracles[0]["ok"] == (fault == "ok")
        if fault == "ok":
            assert oracles[0]["observation"]["attempts"] == 1


def challenge(case, rows):
    """Reject one mutation at a time in memory, leaving the measured files intact."""
    check(case, rows)
    for fault in ("omit", "api", "no-click", "stale", "duplicate", "reorder"):
        copy = deepcopy(rows)
        updated, saved, persisted = [r for r in copy if r["kind"] == "assertion"]
        if fault == "omit":
            copy.remove(persisted)
        elif fault == "api":
            saved["oracle_kind"] = "api"
        elif fault == "no-click":
            copy[:] = [r for r in copy if r.get("step") != "s4"]
        elif fault == "stale":
            next(r for r in copy if r["kind"] == "step.end" and r["step"] == "s2")["fingerprint"][
                "id"
            ] = "wrong"
        elif fault == "duplicate":
            copy.append(saved)
        else:
            a, b = copy.index(updated), copy.index(saved)
            copy[a], copy[b] = copy[b], copy[a]
        try:
            check(case, copy)
        except AssertionError:
            continue
        raise AssertionError(f"accepted {fault}")


def series(root, reverse):
    cases = [
        f"{fault}-3-1-{arm}"
        for fault in ("duplicate", "renamed", "neighbor", "lost", "wrong-ui")
        for arm in (0, 1)
    ]
    timings = lines(root / "pairs.jsonl")
    keys = []
    for size in (100, 2) if reverse else (2, 100):
        for i in range(-1, 18):
            first = (i + reverse) % 2
            cases.extend(f"ok-{size}-{i}-{arm}" for arm in (first, 1 - first))
            if i >= 0:
                keys.append((size, i, first))
    assert [(r["n"], r["i"], r["first"]) for r in timings] == keys
    log = lines(root / "forms/run.jsonl")
    for case, (key, group) in zip(cases, groupby(log, key=lambda e: e["test"]), strict=True):
        assert key == case
        verify = challenge if case == "ok-2-0-0" else check
        verify(case, list(group))
    print(root.name, len(cases), Counter(r["kind"] for r in log))
    return timings


def check_timings(folder):
    expected = []
    for n in (2, 100):
        for i in range(-1, 12):
            first = (i + i // 2) % 2
            expected.extend((n, i, arm, first) for arm in (first, 1 - first))
    times = lines(folder / "latency.jsonl")
    log = lines(folder / "forms/run.jsonl")
    groups = groupby(log, key=lambda row: row["test"])
    for spec, row, (case, events) in zip(expected, times, groups, strict=True):
        assert tuple(row[k] for k in ("n", "i", "arm", "first")) == spec
        assert case == f"ok-{spec[0]}-{spec[1]}-{spec[2]}"
        check(case, list(events))
    big = [r for r in times if r["n"] == 100 and r["i"] >= 0]
    long = [r for r in big if r["response"] >= 500]
    assert len(big) == 24
    print(
        folder.name,
        len(expected),
        "response >=500",
        len(long),
        "arms",
        Counter(r["arm"] for r in long),
    )
    if long:
        for key in ("response", "handler", "render", "saved"):
            if key in long[0]:
                print(key, *(round(f(r[key] for r in long), 3) for f in (min, median, max)))


def main(root):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    rows = series(root / "A", False) + series(root / "B", True)
    for n in (2, 100):
        pairs = [r["arms"] for r in rows if r["n"] == n]
        for key in ("goto", "fill", "updated", "click", "saved", "persisted", "edit", "cycle"):
            a, b = zip(*((left[key], right[key]) for left, right in pairs), strict=True)
            print(
                n,
                key,
                "median",
                *(round(median(t), 2) for t in (a, b)),
                "p95",
                *(round(quantiles(t, n=20, method="inclusive")[-1], 2) for t in (a, b)),
                "sum",
                *(round(sum(t), 2) for t in (a, b)),
                "saving",
                round(100 * (1 - sum(b) / sum(a)), 2),
                "wins",
                sum(x > y for x, y in zip(a, b, strict=True)),
            )


if __name__ == "__main__":
    root = Path(sys.argv[1])
    main(root)
    for folder in sys.argv[2:]:
        check_timings(root / folder)
