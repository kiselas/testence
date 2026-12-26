"""Cross-check browser samples with the synthetic serial ledger and host clocks."""

import json
import sys
from math import ceil
from pathlib import Path
from statistics import median

from click_compare import receipts

from testence.evidence import read_serial_ledger

CASES = {f"banquets.ru.core-{i}": i for i in range(442, 466)}
LABELS = {1: "role='heading' name='Аналитика'", 2: """css='a[href="/banquets"]'"""}


def targets(events, run):
    frames, attempts, expected = {}, {}, {}
    for event in events:
        if event["kind"] not in ("step.start", "step.end"):
            continue
        case = CASES[event["case_id"]]
        step = event["step"]
        if step not in ("s6", "s10" if case in (455, 460) else "s8"):
            continue
        kind = 1 if step == "s6" else 2
        seq = event["seq"]
        assert type(seq) is int and seq > 0
        assert event["run_id"] == run and event["worker"] == "controller"
        assert event["variant_id"] == "default" and not event.get("weakenings")
        assert event["depth"] == int(kind == 2 and case == 460)
        identity = event["attempt_id"], event["proof_id"], event["test"]
        assert all(type(v) is str and v for v in identity)
        assert attempts.setdefault(case, identity) == identity
        if event["kind"] == "step.start":
            assert case not in frames
            assert event["target"] == LABELS[kind]
            frames[case] = (step, seq)
            continue
        name, start = frames.pop(case)
        assert name == step and start < seq and seq not in expected
        assert event["status"] == "ok" and event["children"] == 0
        if kind == 2:
            op = event["operation"]
            assert op["method"] == "click" and op["dispatch"] == "returned"
        expected[seq] = (case, kind)
    assert not frames and len({v[1] for v in attempts.values()}) == 24
    assert len(expected) == 48
    assert set(expected.values()) == {(c, k) for c in CASES.values() for k in (1, 2)}
    assert list(expected) == sorted(expected)
    pairs = list(expected.values())
    assert all(a == b and x == 1 and y == 2 for (a, x), (b, y) in zip(pairs[::2], pairs[1::2]))
    return expected


def samples(data, run, expected):
    assert set(data) == {"run", "errors", "pending", "rows"} and data["run"] == run
    assert data["errors"] == [] and type(data["pending"]) is int and data["pending"] == 0
    assert len(data["rows"]) == len(expected)
    result = {}
    for key, row in zip(expected, data["rows"], strict=True):
        seq, case, elapsed, kind, begin, first, end, read, count = row
        assert all(type(v) is int for v in (seq, case, elapsed, kind, count))
        assert seq == key and (case, kind) == expected[key] and count == 1 and elapsed > 0
        assert all(type(v) in (float, int) for v in (begin, first, end, read))
        assert 0 <= begin <= first <= end <= read < 1e8
        if kind == 1:
            assert begin > 0 and end == read
        else:
            assert begin == 0
        result[key] = (first - begin, end - first, elapsed / 1e6)
    return result


def controls(data, run, expected, events):
    from copy import deepcopy

    rejected = 0

    def reject(check, *args):
        nonlocal rejected
        try:
            check(*args)
        except (AssertionError, KeyError, ValueError):
            rejected += 1
            return
        raise AssertionError("corruption accepted")

    rows = data["rows"]
    reject(samples, dict(data, rows=rows[:-1]), run, expected)
    reject(samples, dict(data, rows=[rows[0], *rows[:-1]]), run, expected)
    reject(samples, dict(data, run="other"), run, expected)
    reject(samples, dict(data, errors=[1]), run, expected)
    reject(samples, dict(data, pending=1), run, expected)
    for index, field, value in (
        (0, 0, True),
        (0, 1, -1),
        (0, 2, 0),
        (0, 3, 2),
        (0, 4, 0),
        (0, 5, float("nan")),
        (0, 6, rows[0][7] + 1),
        (1, 4, 1),
        (1, 5, rows[1][6] + 1),
        (1, 8, 2),
        (1, 8, True),
    ):
        changed = deepcopy(rows)
        changed[index][field] = value
        reject(samples, dict(data, rows=changed), run, expected)
    i = next(i for i, e in enumerate(events) if e["seq"] == rows[1][0])
    for key, value in (("variant_id", "wrong"), ("proof_id", "wrong"), ("status", "fail")):
        changed = events.copy()
        changed[i] = {**events[i], key: value}
        reject(targets, changed, run)
    j = next(i for i, e in enumerate(events) if e["kind"] == "step.start" and e["step"] == "s6")
    for key, value in (("weakenings", ["force"]), ("target", LABELS[1] + " substring")):
        changed = events.copy()
        changed[j] = {**events[j], key: value}
        reject(targets, changed, run)
    assert rejected == 21
    return rejected


def main(suite, folder):
    run = folder.name
    events = list(read_serial_ledger(suite / "runs" / run))
    expected = targets(events, run)
    data = json.loads((folder / "dashboard-clock.json").read_text(encoding="utf-8"))
    rows = samples(data, run, expected)
    rejected = controls(data, run, expected, events)
    raw = json.loads((folder / "step-clock.json").read_text(encoding="utf-8"))
    clocks = {seq: ops for seq, _, _, ops in raw}
    assert len(clocks) == len(raw) == 2450
    assert list(clocks) == [e["seq"] for e in events if e["kind"] == "step.end"]
    calls, steps = receipts(folder, events)
    clicks = {e["seq"]: marks for e, (_, marks) in zip(steps, calls, strict=True)}
    for seq, (_, kind) in expected.items():
        n, ns, failed = clocks[seq]["wait_for" if kind == 1 else "click"]
        assert type(n) is type(ns) is type(failed) is int and n >= 1 and ns > 0 and failed == n - 1
        if kind == 2:
            assert n == 1 and clicks[seq]["input"] == clicks[seq]["done"] == 1
    print(run, "matched", len(rows), "controls", rejected)
    for kind in (1, 2):
        group = [rows[k] for k, (_, what) in expected.items() if what == kind]
        print("heading" if kind == 1 else "link", "first case", next(iter(expected.values()))[0])
        for label, values in zip(
            ("to DOM", "after DOM", "read round trip"), zip(*group), strict=True
        ):
            rest = sorted(values[1:])
            print(
                label,
                "first, remaining p50/p95 ms",
                *(round(v, 2) for v in (values[0], median(rest), rest[ceil(0.95 * len(rest)) - 1])),
            )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable validation")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
