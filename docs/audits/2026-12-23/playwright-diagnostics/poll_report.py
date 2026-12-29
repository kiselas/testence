"""Audit one serial worker's text polls. Never infer DOM changes from call counts."""

import json
import re
import sys
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import median

from poll_context import ARCHIVES, align, cohorts, history, series


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def integer(value, minimum=0):
    assert type(value) is int and value >= minimum
    return value


def phases(row, status, host_ns):
    """Partition driver wall time. Callback spans include prechecks and browser traffic."""
    duration = integer(row["elapsedNs"], 1)
    assert duration <= integer(host_ns, 1) and duration <= 2**53 - 1
    spans = row["spans"]
    assert type(spans) is list and len(spans) == integer(row["polls"], 1)
    assert status in ("ok", "timeout", "error")
    costs = Counter(driver_ns=duration, outside_driver_ns=host_ns - duration)
    abort = row["abortNs"]
    if abort is not None:
        assert status != "ok" and integer(abort) <= duration
        costs["aborts"] = 1
        costs["after_abort_ns"] = duration - abort
    else:
        assert status != "timeout"
    limit = duration if abort is None else abort
    previous = 0
    for i, span in enumerate(spans):
        assert type(span) is list and len(span) == 3
        begin, end, kind = span
        assert previous <= integer(begin) <= integer(end) <= limit
        last = i == len(spans) - 1
        assert kind in ("retry", "error", "return", "cut")
        if kind == "cut":
            assert last and end == abort
        if kind == "return":
            assert last and status == "ok"
        if last and status == "ok":
            assert kind == "return"
        if i == 0:
            costs["setup_ns"] = begin
        else:
            gap = begin - previous
            costs["gap_ns"] += gap
            if not row["backoff"]:
                costs["gap_without_timer_ns"] += gap
        costs["callback_ns"] += end - begin
        costs[kind + "_ns"] += end - begin
        costs[kind + "_polls"] += 1
        previous = end
    costs["tail_ns"] = duration - previous
    assert costs["after_abort_ns"] <= costs["tail_ns"]
    assert sum(costs[k] for k in ("setup_ns", "callback_ns", "gap_ns", "tail_ns")) == duration
    return costs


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
        totals: Counter[str] = Counter()
        for i, (budget, ids, elapsed, status) in enumerate(calls):
            if i < len(prefix):
                assert budget == prefix[i]
            assert status == (outcome if i == len(calls) - 1 else "timeout")
            (key,) = ids
            assert integer(key, 1) > previous
            previous = key
            assert key in by_id
            row = by_id.pop(key)
            assert all(row[field] is True for field in ("strict", "visible", "omit"))
            assert integer(row["loops"]) == 1 and integer(row["late"]) == 0
            assert row["ok"] is (status == "ok")
            assert integer(row["budget"], 1) == integer(budget, 1)
            assert [integer(ms, 1) for ms in row["backoff"]] == [
                ms for ms in (20, 50, 100, 100, 500) if ms * 5 <= budget
            ]
            totals["calls"] += 1
            totals["errors"] += int(status != "ok")
            if status == "timeout":
                totals["expired_ms"] += budget
                totals["expired_ns"] += integer(elapsed, 1)
            totals["host_ns"] += integer(elapsed, 1)
            totals["cpu_us"] += integer(row["cpuUs"])
            totals["polls"] += integer(row["polls"], 1)
            totals.update(phases(row, status, elapsed))
            if not row["backoff"]:
                totals["extra_polls_without_timer"] += row["polls"] - 1
        results[seq] = totals
    assert not by_id, "unmatched driver command"
    return results


def partition_ms(totals):
    """Five disjoint wall times. CPU and partial-poll counters overlap these."""
    assert totals["host_ns"] == totals["driver_ns"] + totals["outside_driver_ns"]
    assert totals["polls"] == sum(totals[k + "_polls"] for k in ("return", "retry", "cut", "error"))
    assert totals["callback_ns"] == sum(
        totals[k + "_ns"] for k in ("return", "retry", "cut", "error")
    )
    parts = ("setup", "callback", "gap", "tail", "outside_driver")
    assert sum(totals[k + "_ns"] for k in parts) == totals["host_ns"]
    assert totals["after_abort_ns"] <= totals["tail_ns"]
    return {k: round(totals[k + "_ns"] / 1e6, 3) for k in parts}


def describe(label, rows):
    assert rows
    totals: Counter[str] = Counter()
    for item in rows:
        totals.update(item)
    parts = partition_ms(totals)
    times = sorted(r["host_ns"] / 1e6 for r in rows)
    print(
        label,
        len(rows),
        "wall ms",
        parts,
        dict(totals),
        "p50/p95 ms",
        round(median(times), 3),
        round(times[ceil(0.95 * len(times)) - 1], 3),
    )


def reconcile_host(measurements, records):
    seen = set()
    for seqs, probes in measurements:
        calls: Counter[str] = Counter()
        for seq in seqs:
            assert seq not in seen
            seen.add(seq)
            calls.update(records[seq])
        assert calls["calls"] == probes["measured"] + probes["timeouts"]
        assert calls["expired_ms"] == probes["requested_ms"]
        # Prefix time includes Python between calls. It is rounded to the
        # nearest microsecond once per repeated wait, not once per probe.
        assert calls["expired_ns"] <= probes["elapsed_us"] * 1000 + 500 * probes["repeated"]
    assert seen == records.keys()


def field(suite, folder, mode):
    assert mode in ("plain", "split", "paced")
    measurements: list[tuple[tuple[int, ...], dict[str, int]]] = []
    steps = series(suite, folder, measurements=measurements)
    if measurements or mode != "plain" or folder.name not in ARCHIVES:
        assert len(measurements) == 24
    runs, baseline = history(suite, folder.parent.parent)
    align(runs[0], steps)
    groups = cohorts(runs[0], baseline)
    if mode == "plain":
        assert not any(folder.glob("poll-*.json"))
        records = None
    else:
        records = join(
            load(folder / "poll-host.json"),
            load(folder / "poll-driver.json"),
            folder.name,
            mode,
            {item.seq: "ok" for item in steps.values()},
        )
        for item in steps.values():
            values = records[item.seq]
            assert item.calls == values["calls"] and item.calls - 1 == values["errors"]
            assert item.send_ns <= values["host_ns"] <= item.own_ns
        reconcile_host(measurements, records)
        describe("all engine text waits", list(records.values()))
        describe("bound UI", [records[steps[k].seq] for k in baseline])
    for label, keys in groups.items():
        rows = [steps[k] for k in keys]
        own = sorted(row.own_ns / 1e6 for row in rows)
        print(
            mode,
            label,
            len(rows),
            "send_ms",
            round(sum(r.send_ns for r in rows) / 1e6, 3),
            "step_sum_ms",
            round(sum(own), 3),
            "step_p95_ms",
            round(own[ceil(0.95 * len(rows)) - 1], 3),
        )
        if records is not None:
            describe(label, [records[item.seq] for item in rows])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    field(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
