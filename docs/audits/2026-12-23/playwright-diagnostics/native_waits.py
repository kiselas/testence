"""Laboratory timings for individual synchronous Playwright wait_for calls."""

import json
from hashlib import sha256
from math import ceil
from statistics import median


def native_waits(folder, steps):
    """Match every wait-bearing step before selecting any login heading."""
    clock = (folder / "step-clock.json").read_bytes()
    receipt = json.loads((folder / "native-waits.json").read_bytes())
    if not __debug__:
        raise RuntimeError("Enable validation")
    assert json.loads(clock) == steps
    assert type(receipt) is dict and set(receipt) == {"run", "clock", "waits"}
    assert receipt["run"] == folder.name and receipt["clock"] == sha256(clock).hexdigest()
    assert type(receipt["waits"]) is list
    pending = iter(receipt["waits"])
    result = {}
    last = 0
    for seq, total, own, costs in steps:
        assert type(seq) is int and seq > last
        last = seq
        if "wait_for" not in costs:
            continue
        row = next(pending, None)
        assert type(row) is list and len(row) == 2 and type(row[0]) is int and row[0] == seq
        calls = row[1]
        assert type(calls) is list and calls
        expected = costs["wait_for"]
        assert type(expected) is list and all(type(v) is int for v in expected)
        assert type(total) is type(own) is int and 0 < own <= total
        end = spent = failed = 0
        for call in calls:
            assert type(call) is list and len(call) == 3
            offset, duration, outcome = call
            assert type(offset) is type(duration) is int and offset >= end and duration > 0
            assert outcome in ("ok", "timeout", "error")
            end = offset + duration
            spent += duration
            failed += outcome != "ok"
        assert end <= total and spent <= own and expected == [len(calls), spent, failed]
        result[seq] = calls
    assert len(result) == len(receipt["waits"])
    return result


def span(calls):
    """Nanoseconds from start of the first call to return of the last one."""
    return calls[-1][0] + calls[-1][1] - calls[0][0]


def check_heading(calls, elapsed_us=None, confirmation_us=None):
    """Only native timeouts may precede the single successful return."""
    assert calls[-1][2] == "ok" and all(c[2] == "timeout" for c in calls[:-1])
    if confirmation_us is not None:
        assert type(confirmation_us) is int and span(calls) <= confirmation_us * 1000 + 500
    if elapsed_us is not None:
        assert type(elapsed_us) is int and elapsed_us >= 0
        if len(calls) == 1:
            assert elapsed_us == 0
        else:
            # The engine times from the start of probing to the last timeout,
            # including any host gaps. The ledger rounds to microseconds.
            assert span(calls[:-1]) <= elapsed_us * 1000 + 500
            if confirmation_us is not None:
                # The last successful call starts after the measured prefix.
                assert elapsed_us * 1000 + calls[-1][1] <= confirmation_us * 1000 + 1000


def distribution(values):
    ordered = sorted(values)
    return {
        "n": len(ordered),
        "sum_ms": round(sum(ordered) / 1e6, 3),
        "median_ms": round(median(ordered) / 1e6, 3),
        "p95_ms": round(ordered[ceil(len(ordered) * 0.95) - 1] / 1e6, 3),
    }


def breakdown(headings):
    """Keep the first login visible and group all steps by actual call count."""
    assert headings
    for calls in headings:
        check_heading(calls)
    groups = {}
    for count in sorted({len(calls) for calls in headings}):
        rows = [calls for calls in headings if len(calls) == count]
        groups[count] = {
            "by_position": [
                distribution(call[1] for call in col) for col in zip(*rows, strict=True)
            ],
            "expired": distribution(sum(c[1] for c in calls[:-1]) for calls in rows),
            "between": distribution(span(calls) - sum(c[1] for c in calls) for calls in rows),
            "native": distribution(sum(c[1] for c in calls) for calls in rows),
        }
    return {
        "logins": len(headings),
        "first_ms": [round(call[1] / 1e6, 3) for call in headings[0]],
        "all_native": distribution(sum(c[1] for c in calls) for calls in headings),
        "remaining_native": distribution(sum(c[1] for c in calls) for calls in headings[1:])
        if len(headings) > 1
        else None,
        "including_first_by_count": groups,
    }
