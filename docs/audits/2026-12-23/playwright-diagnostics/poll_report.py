"""Audit one serial worker's text polls. Never infer DOM changes from call counts."""

import json
import re
import sys
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import median


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def integer(value, minimum=0):
    assert type(value) is int and value >= minimum
    return value


def join(host, driver, run, mode, expected):
    assert host["run"] == run and host["mode"] == mode and mode in ("split", "paced")
    assert re.fullmatch("[a-f0-9]{32}", host["session"]) and driver["session"] == host["session"]
    assert host["configured"] is True and host["errors"] == [] and integer(host["pending"]) == 0
    by_id = {}
    for row in driver["rows"]:
        key = integer(row["id"], 1)
        assert key not in by_id
        by_id[key] = row
    previous = 0
    results = {}
    for (seq, outcome), (actual, calls) in zip(expected.items(), host["rows"], strict=True):
        assert integer(actual, 1) == seq and seq not in results and calls
        prefix = (15, 85, 100, 100) if mode == "split" else (100, 100, 100)
        totals = Counter()
        for i, (budget, ids, elapsed, status) in enumerate(calls):
            if i < len(prefix):
                assert budget == prefix[i]
            assert status == (outcome if i == len(calls) - 1 else "timeout")
            (key,) = ids
            assert integer(key, 1) > previous
            previous = key
            row = by_id[key]
            assert all(row[field] is True for field in ("strict", "visible", "omit"))
            assert integer(row["loops"]) == 1 and integer(row["late"]) == 0
            assert row["ok"] is (status == "ok")
            assert integer(row["budget"], 1) == integer(budget, 1)
            assert [integer(ms, 1) for ms in row["backoff"]] == [
                ms for ms in (20, 50, 100, 100, 500) if ms * 5 <= budget
            ]
            totals["calls"] += 1
            totals["errors"] += int(status != "ok")
            totals["host_ns"] += integer(elapsed, 1)
            totals["cpu_us"] += integer(row["cpuUs"])
            totals["polls"] += integer(row["polls"], 1)
            if not row["backoff"]:
                totals["extra_polls_without_timer"] += row["polls"] - 1
        results[seq] = totals
    return results


def describe(label, rows):
    assert rows
    totals = Counter()
    for item in rows:
        totals.update(item)
    times = sorted(r["host_ns"] / 1e6 for r in rows)
    print(
        label,
        len(rows),
        dict(totals),
        "p50/p95 ms",
        round(median(times), 3),
        round(times[ceil(0.95 * len(times)) - 1], 3),
    )


def series(suite, folder):
    events = suite / "runs" / folder.name / "run.jsonl"
    steps = {}
    clocks = load(folder / "step-clock.json")
    costs = {integer(seq, 1): (own, ops) for seq, _, own, ops in clocks}
    assert len(costs) == len(clocks) == 2450
    previous = None
    with events.open(encoding="utf-8") as file:
        for event in map(json.loads, file):
            if event["kind"] == "test.start":
                previous = None
            if event["kind"] != "step.end":
                continue
            method = event.get("operation", {}).get("method")
            if method == "expect_text":
                seq = integer(event["seq"], 1)
                assert event["run_id"] == folder.name
                assert event["status"] == "ok" and event["operation"]["dispatch"] == "returned"
                assert event["children"] == 0
                key = event["case_id"], event["variant_id"], event["step"]
                assert key not in steps
                own, ops = costs[seq]
                calls, ns, errors = ops["send"]
                assert integer(calls, 1) == integer(errors) + 1 and integer(ns, 1) <= integer(own)
                steps[key] = (seq, previous, calls, ns, own)
            previous = method
    assert len(steps) == len({row[0] for row in steps.values()}) == 475
    return steps


def field(suite, folder, mode):
    steps = series(suite, folder)
    history = []
    for tag in ("y", "z", "aa", "ab", "ac", "ad"):
        base = f"s8295-ch{tag}"
        old = series(suite, folder.parent.parent / base / (base + "-pairedcss"))
        assert old.keys() == steps.keys()
        assert all(old[k][1] == steps[k][1] for k in steps)
        history.append(old)
    # Derive membership exclusively from the six reference runs.
    baseline = {k: sum(old[k][2] > 1 for old in history) for k in steps}
    assert Counter(baseline.values()) == {6: 101, 0: 372, 1: 1, 2: 1}
    groups = (("repeated", (6,)), ("single", (0,)), ("variable", (1, 2)))
    for label, counts in groups:
        rows = [steps[k] for k, n in baseline.items() if n in counts]
        own = sorted(row[4] / 1e6 for row in rows)
        print(
            mode,
            label,
            len(rows),
            "send_ms",
            round(sum(r[3] for r in rows) / 1e6, 3),
            "step_sum_ms",
            round(sum(own), 3),
            "step_p95_ms",
            round(own[ceil(0.95 * len(rows)) - 1], 3),
        )
    if mode == "plain":
        assert not any(folder.glob("poll-*.json"))
        return
    expected = {item[0]: "ok" for item in steps.values()}
    records = join(
        load(folder / "poll-host.json"),
        load(folder / "poll-driver.json"),
        folder.name,
        mode,
        expected,
    )
    for seq, _, calls, ns, own in steps.values():
        values = records[seq]
        assert calls == values["calls"] and calls - 1 == values["errors"]
        assert ns <= values["host_ns"] <= own
    describe("all", list(records.values()))
    for label, counts in groups:
        describe(label, [records[steps[k][0]] for k, n in baseline.items() if n in counts])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    field(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
