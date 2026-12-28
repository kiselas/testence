"""Audit one synchronous click at a time. Never correlate driver and host timestamps."""

import json
import sys
from collections import Counter
from copy import deepcopy
from math import ceil
from pathlib import Path
from statistics import median

from row_time import profile

from testence.evidence import read_serial_ledger

# Each interval is named for the event that starts it, including any nested calls.
SPANS = dict(
    begin="seek",
    attempt="pre",
    retry="retry",
    check="states",
    ready="point",
    input="input",
    done="signals",
    settled="finish",
    disabled="reason",
    hidden="reason",
    moving="reason",
    covered="reason",
    outside="reason",
)
NEXT = {
    "begin": {"attempt"},
    "attempt": {"check"},
    "check": {"ready", "hidden", "disabled", "moving"},
    "ready": {"input", "covered", "outside", "hidden"},
    "input": {"done"},
    "done": {"settled"},
    "settled": {"end"},
    "hidden": {"retry"},
    "disabled": {"retry"},
    "moving": {"retry"},
    "covered": {"retry"},
    "outside": {"retry"},
    "retry": {"check"},
}


def split(row, host):
    assert set(host) == {"ok", "fast", "ns", "ids"} and host["fast"] is False
    assert type(host["ns"]) is int and host["ns"] > 0
    assert type(host["ok"]) is bool and type(row["id"]) is int and row["id"] > 0
    assert host["ids"] == [row["id"]] and type(host["ids"][0]) is int
    assert set(row) == {"id", "safe", "events"} and row["safe"] is True
    events = row["events"]
    assert events[0][0] == "begin" and events[-1][0] == ("end" if host["ok"] else "error")
    assert all(type(t) is int and t > 0 for _, t in events)
    costs = Counter()
    for (stage, start), (following, end) in zip(events, events[1:], strict=False):
        assert stage in SPANS and (following in NEXT[stage] or following == "error"), (
            stage,
            following,
        )
        assert end >= start
        costs[SPANS[stage]] += end - start
    driver = events[-1][1] - events[0][1]
    assert 0 < driver == costs.total() <= host["ns"]
    costs["host"] = host["ns"] - driver
    assert costs.total() == host["ns"]
    return costs


def join(driver, host, steps):
    assert host and len(host) == len(steps)
    ids = [r["id"] for r in driver]
    assert all(type(i) is int and i > 0 for i in ids) and ids == sorted(set(ids))
    by_id = {r["id"]: r for r in driver}
    previous = 0
    samples = []
    for call, step in zip(host, steps, strict=True):
        (key,) = call["ids"]
        assert key in by_id and key > previous
        previous = key
        row = by_id[key]
        costs = split(row, call)
        assert step["status"] == ("ok" if call["ok"] else "fail")
        assert step["operation"]["dispatch"] == ("returned" if call["ok"] else "raised")
        assert step["duration_ms"] + 0.051 >= call["ns"] / 1e6
        marks = Counter(k for k, _ in row["events"])
        assert marks["input"] == marks["done"] == int(call["ok"])
        samples.append((costs, marks))
    return samples


def receipts(folder, events):
    def load(name):
        return json.loads((folder / name).read_text(encoding="utf-8"))

    host = load("click-host.json")
    driver = load("click-driver.json")
    steps = [
        e
        for e in events
        if e["kind"] == "step.end" and (e.get("operation") or {}).get("method") == "click"
    ]
    print(folder.name, "engine", len(host), "frame", len(driver), "steps", len(steps))
    assert all(
        not e.get("weakenings")
        for e in events
        if e["kind"] == "step.start" and (e.get("operation") or {}).get("method") == "click"
    )
    samples = join(driver, host, steps)
    return samples, steps


def report(samples):
    assert samples
    marks = Counter()
    for _, m in samples:
        marks.update(m)
    print("events", dict(marks))
    total = sum(c.total() for c, _ in samples)
    print("total ms", round(total / 1e6, 2))
    for phase in sorted(set(SPANS.values()) | {"host"}):
        values = sorted(c[phase] for c, _ in samples)
        if sum(values):
            print(
                phase,
                round(sum(values) / 1e6, 2),
                round(sum(values) * 100 / total, 2),
                "median",
                round(median(values) / 1e6, 3),
                "p95",
                round(values[ceil(0.95 * len(values)) - 1] / 1e6, 3),
            )


def controls():
    keys = ["begin", "attempt", "check", "ready", "input", "done", "settled", "end"]
    driver = [dict(id=i, safe=True, events=[[k, j] for j, k in enumerate(keys, 1)]) for i in (2, 4)]
    host = [dict(ids=[i], ok=True, ns=10, fast=False) for i in (2, 4)]
    steps = [dict(status="ok", operation={"dispatch": "returned"}, duration_ms=0.1)] * 2
    assert len(join(driver, host, steps)) == 2
    for i in range(12):
        d, h, s = deepcopy((driver, host, steps))
        if i == 0:
            d[0]["events"].pop(2)
        elif i == 1:
            d[0]["events"][2][1] = 100
        elif i == 2:
            d[0]["events"].insert(4, ["input", 5])
        elif i == 3:
            d[1]["id"] = 2
        elif i == 4:
            h.reverse()
        elif i == 5:
            h[0]["fast"] = True
        elif i == 6:
            h[0]["ns"] = 5
        elif i == 7:
            d[0]["safe"] = False
        elif i == 8:
            h[0]["ids"].append(2)
        elif i == 9:
            s[0]["status"] = "fail"
        elif i == 10:
            d[0]["events"][2][0] = "forced"
        elif i == 11:
            d[0]["events"][-1][0] = "error"
        try:
            join(d, h, s)
        except (ValueError, AssertionError):
            continue
        raise AssertionError("alteration accepted")
    print("rejected", 12)


def field(suite, folders):
    controls()
    for folder in folders:
        events = list(read_serial_ledger(suite / "runs" / folder.name))
        samples, steps = receipts(folder, events)
        assert len(samples) == 618 and all(step["status"] == "ok" for step in steps)
        report(samples)
        outside = {"present": [], "absent": [], "kept": []}
        for (cost, _), step in zip(samples, steps, strict=True):
            key = "present" if step.get("fingerprint") else "absent"
            if step.get("fingerprint_kept"):
                key = "kept"
            outside[key].append(step["duration_ms"] - cost.total() / 1e6)
        for key, times in outside.items():
            if times:
                print(
                    "outside engine ms",
                    key,
                    len(times),
                    round(sum(times), 2),
                    "median",
                    round(median(times), 2),
                    "p95",
                    round(sorted(times)[ceil(0.95 * len(times)) - 1], 2),
                )
        _, groups = profile(events)
        menu = {seq for _, seq in groups["click", "ok", "banquets"]}
        assert len(menu) == 25
        links = [sample for sample, step in zip(samples, steps, strict=True) if step["seq"] in menu]
        assert len(links) == len(menu)
        print("menu", len(links), "over 200ms", sum(c.total() > 200e6 for c, _ in links))
        report(links)
        print(
            "other states ms",
            round(
                sum(
                    c["states"]
                    for (c, _), step in zip(samples, steps, strict=True)
                    if step["seq"] not in menu
                )
                / 1e6,
                2,
            ),
        )
        expensive = sorted(
            (
                (costs.total(), step["seq"], step["case_id"][-3:], max(costs, key=costs.get))
                for (costs, _), step in zip(samples, steps, strict=True)
            ),
            reverse=True,
        )
        print(
            "top ms/seq/core/phase",
            [(round(t / 1e6, 1), seq, cid, k) for t, seq, cid, k in expensive[:8]],
        )
        print(
            "over 200ms",
            sum(row[0] > 200e6 for row in expensive),
            round(sum(row[0] for row in expensive if row[0] > 200e6) / 1e6, 2),
        )


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) < 3:
        raise RuntimeError("Enable assertions and specify a suite and receipts")
    field(Path(sys.argv[1]), [Path(p) for p in sys.argv[2:]])
