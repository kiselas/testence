"""Audit hidden waits by call ID. The page and driver do not share an epoch."""

import json
import re
from collections import Counter, defaultdict
from hashlib import sha256

from native_waits import check_heading, span
from poll_report import integer, phases

PREFIX = (100,) * 3 + (250,) * 6
PARTS = ("setup", "lookup", "other_callback", "gap", "tail", "outside_driver", "between_calls")


def command(row, status, duration, budget):
    assert row["hidden"] is row["strict"] is True
    assert row["visible"] is row["omit"] is False
    assert row["ok"] is (status == "ok")
    assert integer(row["loops"]) == 1 and integer(row["late"]) == 0
    assert integer(row["budget"], 1) == integer(budget, 1)
    assert type(row["backoff"]) is list and [integer(v, 1) for v in row["backoff"]] == [
        v for v in (20, 50, 100, 100, 500) if v * 5 <= budget
    ]
    costs = phases(row, status, duration)
    assert not costs["error_polls"]
    assert type(row["lookups"]) is list and len(row["lookups"]) == row["polls"]
    integer(row["cpuUs"])
    for (begin, end, kind), lookup in zip(row["spans"], row["lookups"], strict=True):
        if lookup is None:
            assert kind == "cut"
            continue
        assert type(lookup) is list and len(lookup) == 4
        a, b, result, strict = lookup
        assert strict is True and begin <= integer(a) <= integer(b) <= end
        assert result == "done" or (result == "cut" and kind == "cut" and b == end)
    return costs


def load_polls(folder, enabled, hidden, waits, probes):
    host, driver = (folder / f"hidden-{part}.json" for part in ("host", "driver"))
    if not enabled:
        assert not host.exists() and not driver.exists()
        return {}
    h, d = (json.loads(path.read_bytes()) for path in (host, driver))
    assert h["configured"] is True and integer(h["errors"]) == integer(h["pending"]) == 0
    assert (
        h["run"] == folder.name
        and h["clock"] == sha256((folder / "step-clock.json").read_bytes()).hexdigest()
    )
    assert re.fullmatch("[a-f0-9]{32}", h["session"]) and h["session"] == d["session"]
    assert type(h["rows"]) is type(d["rows"]) is list
    pending = iter(d["rows"])
    result = {}
    totals: defaultdict[str, Counter[str]] = defaultdict(Counter)
    last = 0
    for (seq, case), item in zip(hidden.items(), h["rows"], strict=True):
        assert type(item) is list and len(item) == 2 and integer(item[0], 1) == seq
        sent = item[1]
        calls = waits[seq]
        check_heading(calls)
        assert type(sent) is list and 1 <= len(sent) == len(calls) <= len(PREFIX) + 1
        rows = []
        for i, (entry, (_, duration, status)) in enumerate(zip(sent, calls, strict=True)):
            assert type(entry) is list and len(entry) == 3
            index, key, budget = entry
            assert integer(index) == i and integer(key, 1) > last
            last = key
            row = next(pending, None)
            assert type(row) is dict and integer(row["id"], 1) == key
            if status == "timeout":
                assert budget == PREFIX[i]
                totals[case]["requested_ms"] += budget
            elif i == 0:
                # Below 500 ms the engine uses a different assertion entirely.
                assert budget == PREFIX[0]
            elif i < len(PREFIX):
                assert budget <= PREFIX[i]
            rows.append((row, command(row, status, duration, budget)))
        result[seq] = rows
        totals[case].update(
            measured=1,
            calls=len(calls),
            timeouts=len(calls) - 1,
            repeated=int(len(calls) > 1),
            expired_ns=span(calls[:-1]) if len(calls) > 1 else 0,
        )
    assert not list(pending) and totals.keys() == probes.keys()
    for case, counts in totals.items():
        p = probes[case]
        assert all(
            counts[k] == p[k] for k in ("requested_ms", "calls", "timeouts", "repeated", "measured")
        )
        assert (
            counts["expired_ns"] <= round(p["elapsed_ms"] * 1000) * 1000 + 500 * counts["repeated"]
        )
    return result


def breakdown(calls, rows, window=None):
    """Report disjoint wall times and overlapping diagnostics, in ns except counts."""
    reply = calls[-1][0] + calls[-1][1]
    result: Counter[str] = Counter(dict.fromkeys(PARTS, 0))
    result["between_calls"] = span(calls) - sum(call[1] for call in calls)
    assert result["between_calls"] >= 0
    for (start, duration, _), (row, costs) in zip(calls, rows, strict=True):
        for part in ("setup", "gap", "tail", "outside_driver"):
            result[part] += costs[part + "_ns"]
        result["polls"] += row["polls"]
        result["cuts"] += costs["cut_polls"]
        result["node_cpu"] += row["cpuUs"] * 1000
        result["other_callback"] += costs["callback_ns"]
        result["gap_without_timer"] += costs["gap_without_timer_ns"]
        # The driver interval can slide by the host time outside it.
        # Keep signed lag until intersection with each observed interval.
        if window is not None:
            earliest = reply - window["lag_max"] - (start + duration - row["elapsedNs"])
            latest = reply - window["lag_min"] - start
            assert earliest <= latest
            for field in ("timed_gap", "lookup"):
                for suffix in ("min", "max"):
                    result[f"{field}_after_{suffix}"] += 0
        previous = None
        for (begin, end, _), lookup in zip(row["spans"], row["lookups"], strict=True):
            intervals = []
            if previous is not None and row["backoff"]:
                intervals.append(("timed_gap", previous, begin))
            if lookup:
                a, b = lookup[:2]
                result["lookup"] += b - a
                result["other_callback"] -= b - a
                intervals.append(("lookup", a, b))
            if window is not None:
                for name, a, b in intervals:
                    result[name + "_after_min"] += max(0, b - max(a, latest))
                    result[name + "_after_max"] += max(0, b - max(a, earliest))
            previous = end
    assert result["other_callback"] >= 0 and sum(result[k] for k in PARTS) == span(calls)
    return result
