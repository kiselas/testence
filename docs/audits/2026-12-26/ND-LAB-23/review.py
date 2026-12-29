"""Audit the phase measurements against the scenario, independent of the logs' claims."""

import json
import sys
from copy import deepcopy
from itertools import groupby
from pathlib import Path
from statistics import median, quantiles
from unittest.mock import patch

import clocks
import connections
import ownership
from ownership import wire
from report import challenge, check

RUNS = (
    "control",
    "attached",
    "detached",
    "reverse-detached",
    "reverse-attached",
    "return",
    "close",
    "keep",
    "sync",
)


def receipt(row, events):
    n, i = row["n"], row["i"]
    case = f"ok-{n}-{i}-{row['arm']}"
    check(case, events)
    assert all(e["test"] == case and e["run_id"] == "forms" for e in events)
    assert len({(e["attempt_id"], e["case_id"], e["proof_id"]) for e in events}) == 1
    assert len(events) == 14
    assert [r["kind"] for r in events] == [
        "step.start",
        "step.end",
        "step.start",
        "step.end",
        "step.start",
        "assertion",
        "step.end",
        "step.start",
        "step.end",
        "step.start",
        "assertion",
        "step.end",
        "oracle",
        "assertion",
    ]
    assert events[7]["target"] == "role='button' name='Сохранить'"
    assert events[8]["fingerprint"]["role"] == "button"
    key = f"unit{(0, n // 2, n - 1)[i % 3]}"
    value = f"порция {i + 1}"
    expected = {f"unit{k}": "шт" for k in range(n)}
    expected[key] = value
    assert row["length"] == len(
        json.dumps(expected, ensure_ascii=False, separators=(",", ":")).encode()
    )
    for slot, pos, text in (
        ("unit", 5, f"{key} {value}"),
        ("result", 10, f"Сохранено {key} {value}"),
    ):
        target = f"css='#{slot}'"
        assert events[pos - 1]["target"] == target
        assert events[pos]["expected"] == {"target": target, "text": text, "exact": True}
        assert events[pos]["actual"] == {"target": target, "matched": True}
        assert events[pos + 1]["fingerprint"]["id"] == slot
        assert events[pos + 1]["fingerprint"]["text"] == text
    read, proof = events[-2:]
    assert read["oracle_kind"] == "api" and read["observation"]["outcome"] == "passed"
    assert (
        read["expected"]
        == proof["expected"]
        == {"description": "Все единицы сохранены", "fields": expected}
    )
    assert read["actual"] == proof["actual"] == expected


def reject(fn, *args):
    try:
        fn(*args)
    except AssertionError:
        return
    raise AssertionError(f"invalid data accepted by {fn.__name__}")


def defects(row, events):
    challenge(events[0]["test"], events)
    for missing in (10, 12):
        reject(receipt, row, events[:missing] + events[missing + 1 :])
    for index, key, value in (
        (10, "attempt_id", "another-attempt"),
        (10, "actual", events[5]["actual"]),
        (8, "fingerprint", events[3]["fingerprint"]),
        (12, "actual", {}),
        (13, "actual", {}),
    ):
        changed = deepcopy(events)
        changed[index][key] = value
        reject(receipt, row, changed)


def audit(path):
    wire.check_timings(path)
    rows = wire.lines(path / "first.jsonl")
    log = wire.lines(path / "forms/run.jsonl")
    groups = groupby(log, key=lambda e: e["test"])
    assert [e["seq"] for e in log] == list(range(1, 729))
    stages = [wire.lines(path / f"{name}.jsonl") for name in ("latency", "wire", "sender")]
    for j, (initial, server, cdp, row, (_, events)) in enumerate(
        zip(*stages, rows, groups, strict=True)
    ):
        for a, b in ((initial, server), (server, cdp), (cdp, row)):
            assert all(b[k] == v for k, v in a.items())
        assert abs(row["line"] - row["reading"] - row["peek"] - row["before"] - row["rest"]) < 1e-5
        events = list(events)
        receipt(row, events)
        if j == 29:
            defects(row, events)
        if path.name.endswith(("attached", "detached")):
            detached = path.name.endswith("detached")
            ownership.verify(row, detached)
            if j == 29:
                reject(ownership.verify, row, not detached)
                reject(ownership.verify, {**row, "focusLog": []}, detached)
    if path.name in ("close", "keep"):
        connections.reconcile(path, path.name == "close")
    if path.name == "sync":
        clocks.reconcile(path)
        clockfile = path / "clocks.json"
        marks, records = json.loads(clockfile.read_text())
        bounds = [clocks.interval(mark) for pair in marks.values() for mark in pair]
        lo, hi = max(b[0] for b in bounds), min(b[1] for b in bounds)
        assert lo <= hi
        print("common offset ms", lo, hi)
        marks["ok-2--1-0"][0][1] += 1
        original = Path.read_text

        def shifted(self, *args, **kwargs):
            if self == clockfile:
                return json.dumps([marks, records])
            return original(self, *args, **kwargs)

        with patch.object(Path, "read_text", shifted):
            reject(clocks.reconcile, path)
    return rows


def review(root):
    batches = {name: audit(root / name) for name in RUNS}
    for group in zip(*batches.values(), strict=True):
        assert len({(r["n"], r["i"], r["arm"], r["first"], r["length"]) for r in group}) == 1
        assert len({r["geometry"] for r in group[1:5]}) == 1
    for name, rows in batches.items():
        if name == "return":
            print(
                "exception ok-100-0-1",
                {k: rows[29][k] for k in ("sent", "response", "peek", "line")},
            )
        for n in (2, 100):
            batch = [r for r in rows if r["n"] == n and r["i"] >= 0]
            assert len(batch) == 24
            slow = [r for r in batch if r["response"] >= 500]
            times = [r["cycle"] for r in batch]
            stats = [median(times), quantiles(times, n=20, method="inclusive")[-1], sum(times)]
            print(
                name,
                n,
                "p50/p95/total",
                *[round(t, 2) for t in stats],
                "slow",
                [(r["i"], r["arm"]) for r in slow],
                "median response",
                round(median(r["response"] for r in slow or batch), 2),
            )
    print("verified", len(batches) * 52, "cycles", len(batches) * 13 + 4 * 2 + 1, "mutations")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    review(Path(sys.argv[1]))
