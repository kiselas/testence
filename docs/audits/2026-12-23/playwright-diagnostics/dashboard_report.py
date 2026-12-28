"""Cross-check browser samples with the synthetic serial ledger and host clocks."""

import json
import sys
from math import ceil
from pathlib import Path
from statistics import median

from click_compare import receipts
from fingerprint_compare import steps as fingerprint_steps
from fingerprint_compare import validate as validate_fingerprint
from native_waits import breakdown, check_heading, native_waits, span
from step_clock import event_totals
from step_clock_check import validate

from testence.evidence import read_serial_ledger

CASES = {f"banquets.ru.core-{i}": i for i in range(442, 466)}
LABELS = {1: "role='heading' name='Аналитика'", 2: """css='a[href="/banquets"]'"""}


def targets(events, run):
    frames, expected = {}, {}
    attempts: dict[int, tuple[str, str, str]] = {}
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
        assert event["run"] == event["run_id"] == run and event["worker"] == "controller"
        assert event["variant_id"] == "default" and not event.get("weakenings")
        assert type(event["depth"]) is int and event["depth"] == int(kind == 2 and case == 460)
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


def lag_bounds(after_dom_ms, round_trip_ms, tail_ns):
    """Signed DOM observation to successful native return, assuming equal clock rates.

    The page sampled its own time somewhere between the host send and receipt.
    Subtract durations only. A negative upper bound flags an observer that saw
    the heading after the strict wait returned.
    """
    assert type(tail_ns) is int and tail_ns > 0
    assert 0 <= after_dom_ms < 1e8 and 0 < round_trip_ms < 1e8
    upper = after_dom_ms - tail_ns / 1e6
    return upper - round_trip_ms, upper


def lag_summary(data, rows):
    bounds = []
    for row in data["rows"]:
        _, after_dom, round_trip = rows[row[0]]
        bounds.append(lag_bounds(after_dom, round_trip, row[6]))
    assert len(bounds) == 24

    def quantiles(values):
        return [round(median(values), 3), round(sorted(values)[ceil(0.95 * len(values)) - 1], 3)]

    lower, upper = zip(*bounds, strict=True)
    return dict(
        p50_p95_lower_ms=quantiles(lower),
        p50_p95_upper_ms=quantiles(upper),
        observer_later=sum(hi < 0 for hi in upper),
        uncertain_order=sum(lo <= 0 <= hi for lo, hi in bounds),
        reached_second_window=sum(row[1] > 0 for row in data["rows"]),
    )


def post_wait(events, fingerprints):
    """Two independent intervals fully inside host return-to-evaluate time."""
    assert fingerprints["unmatched"] == 0
    tails = {}
    for (event, targeted), row in zip(fingerprint_steps(events), fingerprints["rows"], strict=True):
        validate_fingerprint(row, event, targeted)
        if event["step"] == "s6":
            assert row["selector"] == "role" and row["present"] and row["read"] > 0
            tails[event["seq"]] = row["ns"] + row["emit"]
    assert len(tails) == 24
    return tails


def heading_entry(group, native_ns):
    """Find the exact s6 call or account for a faster call outside the five."""
    from testence.timing_polling import measured_ms

    top = group["top"]
    assert type(group["ops"]) is int and group["ops"] > 0
    assert type(top) is list and len(top) == min(5, group["ops"])
    assert type(native_ns) is int and native_ns > 0
    previous = 1e15
    match = None
    for entry in top:
        assert isinstance(entry, dict) and not entry.get("nested_in")
        ms = measured_ms(entry["ms"])
        assert ms is not None and ms == round(ms, 1) and ms <= previous
        previous = ms
        if entry["op"] != "expect_visible" or entry.get("detail") != LABELS[1]:
            continue
        assert match is None and entry["ok"] is True
        assert type(entry["confirmation"]) is list and len(entry["confirmation"]) == 2
        timeout, left = entry["confirmation"]
        assert type(timeout) is type(left) is int and 0 < timeout < 10**12
        assert 0 <= left <= timeout * 1000
        # Confirmation encloses every native wait. The ledger surrounds it,
        # rounded to 0.1 ms, while the remaining budget is rounded to 1 us.
        elapsed_us = timeout * 1000 - left
        assert native_ns <= elapsed_us * 1000 + 500
        assert elapsed_us <= round(ms * 10) * 100 + 51
        match = entry
    if match is None:
        assert group["ops"] > 5 and native_ns <= round(previous * 10) * 100_000 + 50_000
    return match


def match_probes(entry, n, requested, elapsed):
    """The aggregate may include other waits. Match the heading itself when saved."""
    raw = entry["visibility_probes"]
    assert type(raw) is list and all(type(v) is int for v in raw)
    assert raw == [n, requested, elapsed]
    timeout, left = entry["confirmation"]
    assert elapsed <= timeout * 1000 - left + 1


def visibility(data, run, mode, expected, clocks, events, tails):
    from testence.timing_waits import WaitOutcomes, wait_row

    assert mode in ("split", "joined")
    schedule = ([100] * 3 if mode == "split" else [100, 200]) + [250] * 6 + [2450] * 3
    assert set(data) == {"run", "mode", "windows", "rows", "pending"}
    assert data["run"] == run and data["mode"] == mode and data["windows"] == schedule
    assert all(type(v) is int for v in data["windows"])
    assert type(data["pending"]) is int and data["pending"] == 0
    headings = [seq for seq, (_, kind) in expected.items() if kind == 1]
    assert len(headings) == 24
    starts = {
        e["case_id"]: e["seq"] for e in events if e["kind"] == "step.start" and e["step"] == "s6"
    }
    assert len(starts) == 24
    addressed = [
        e["seq"] for e in events if e["kind"] == "step.start" and e.get("target") == LABELS[1]
    ]
    assert addressed == list(starts.values())
    requests = expired = spent = 0
    for key, row in zip(headings, data["rows"], strict=True):
        seq, n, requested, elapsed, begin, windows, tail = row
        assert all(type(v) is int for v in (seq, n, requested, elapsed, begin, tail)) and seq == key
        case = expected[seq][0]
        assert begin == starts[f"banquets.ru.core-{case}"] and begin < seq
        assert tail >= tails[seq] > 0
        calls, ns, failed = clocks[seq]["wait_for"]
        assert n == failed == calls - 1 and 0 <= n <= len(schedule) and ns > 0
        assert type(windows) is list and len(windows) == calls
        assert all(type(w) is int and w > 0 for w in windows)
        assert windows[:-1] == schedule[:n]
        # A clipped final call is possible when the deadline runs out.
        # In this specific experiment we need the full early windows.
        if n < len(schedule):
            limit = schedule[n]
            assert windows[-1] == limit or (
                limit >= 250 and windows[-1] <= (2499 if limit == 2450 else limit)
            )
        assert requested == sum(schedule[:n]) and elapsed >= 0 and bool(n) == bool(elapsed)
        requests += requested
        expired += n
        spent += elapsed
    readings = [e for e in events if e["kind"] == "test.waits"]
    assert len(readings) == len({e["proof_id"] for e in readings}) == 24
    assert all(
        e["run_id"] == run and e["worker"] == "controller" and e["variant_id"] == "default"
        for e in readings
    )
    owners = {e["seq"]: e for e in events if e["kind"] == "step.end"}
    groups = {e["proof_id"]: e for e in readings}
    matched = 0
    for seq, n, requested, elapsed, *_ in data["rows"]:
        owner = owners[seq]
        group = groups[owner["proof_id"]]
        assert all(
            group[key] == owner[key]
            for key in ("run", "project_id", "case_id", "variant_id", "attempt_id")
        )
        outcome = WaitOutcomes()
        outcome.observe(group)
        row = wait_row([outcome], complete=True)
        assert row and "visibility_probes" in row
        summary = row["visibility_probes"]
        assert summary["unmeasured"] == 0
        assert summary["timeouts"] >= n and summary["requested_ms"] >= requested
        assert summary["elapsed_ms"] >= elapsed / 1000
        entry = heading_entry(group, clocks[seq]["wait_for"][1])
        if entry is None:
            assert elapsed <= round(group["top"][-1]["ms"] * 10) * 100 + 51
        else:
            match_probes(entry, n, requested, elapsed)
            matched += 1
    return dict(
        calls=expired + 24,
        timeouts=expired,
        requested_ms=requests,
        elapsed_ms=spent / 1000,
        heading_samples=matched,
        outside_top_five=len(headings) - matched,
    )


def heading_calls(events, expected, calls, probes=None):
    """Bind the host's ordered native calls to this exact heading and proof."""
    owners = {e["seq"]: e for e in events if e["kind"] == "step.end"}
    readings = [e for e in events if e["kind"] == "test.waits"]
    groups = {e["proof_id"]: e for e in readings}
    assert len(readings) == len(groups) == 24
    starts = [e for e in events if e["kind"] == "step.start" and e.get("target") == LABELS[1]]
    assert len(starts) == 24 and all(e["step"] == "s6" for e in starts)
    normal = [100] * 3 + [250] * 6 + [2450] * 3
    result = []
    for seq, (_, kind) in expected.items():
        if kind != 1:
            continue
        group = groups[owners[seq]["proof_id"]]
        series = calls[seq]
        # Include gaps inside expect_visible. A call outside the top five
        # still has to fit under the last retained duration.
        entry = heading_entry(group, span(series))
        elapsed = probes[seq] if probes is not None else None
        confirmation = None
        if entry is not None:
            timeout, left = entry["confirmation"]
            confirmation = timeout * 1000 - left
            recorded = entry["visibility_probes"]
            assert type(recorded) is list and len(recorded) == 3
            assert all(type(v) is int and v >= 0 for v in recorded)
            assert recorded[0] == len(series) - 1
            if elapsed is None:
                assert recorded[0] <= len(normal) and recorded[1] == sum(normal[: recorded[0]])
                elapsed = recorded[2]
            assert elapsed == recorded[2]
        check_heading(series, elapsed, confirmation)
        result.append(series)
    assert len(result) == 24
    return breakdown(result)


def main(suite, folder, mode=None):
    run = folder.name
    events = list(read_serial_ledger(suite / "runs" / run))
    expected = targets(events, run)
    raw = json.loads((folder / "step-clock.json").read_text(encoding="utf-8"))
    validate(events, raw)
    if mode is not None:
        from poll_context import read_steps

        assert mode in ("plain", "split", "joined")
        read_steps(events, raw, run, require_totals=True)
        native = native_waits(folder, raw)
    if mode is not None or (folder / "event-clock.json").exists():
        print("EventInfo.value by readiness [calls, ns, exceptions]", event_totals(folder, raw))
    else:
        print("EventInfo.value readiness unavailable in this archive")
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
    if mode == "plain":
        assert not (folder / "dashboard-clock.json").exists()
        assert not (folder / "visibility-clock.json").exists()
        print(mode, "heading wait_for", heading_calls(events, expected, native))
        return
    data = json.loads((folder / "dashboard-clock.json").read_text(encoding="utf-8"))
    rows = samples(data, run, expected)
    rejected = controls(data, run, expected, events)
    print(run, "matched", len(rows), "controls", rejected)
    if mode is not None:
        data = json.loads((folder / "visibility-clock.json").read_text(encoding="utf-8"))
        tails = post_wait(events, json.loads((folder / "fingerprints-cost.json").read_bytes()))
        totals = visibility(data, run, mode, expected, clocks, events, tails)
        rows_visibility = data["rows"]
        damaged: list[dict[str, object]] = [
            {"mode": "other"},
            {"run": "other"},
            {"pending": True},
            {"windows": [100]},
            {"rows": rows_visibility[:-1]},
            {"rows": rows_visibility[::-1]},
            {"rows": [rows_visibility[1], *rows_visibility[1:]]},
        ]
        for field in range(7):
            first = rows_visibility[0].copy()
            first[field] = [99, *first[field][1:]] if field == 5 else -1
            damaged.append({"rows": [first, *rows_visibility[1:]]})
        for change in damaged:
            try:
                visibility({**data, **change}, run, mode, expected, clocks, events, tails)
            except (AssertionError, ValueError):
                continue
            raise AssertionError("corrupt visibility receipt accepted")
        print(mode, totals, "rejected", len(damaged))
        probes = {row[0]: row[3] for row in rows_visibility}
        print(mode, "heading wait_for", heading_calls(events, expected, native, probes))
        print("all headings, signed wait return", lag_summary(data, rows))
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
    if len(sys.argv) not in (3, 4):
        raise ValueError("Expected suite, folder and optional visibility mode")
    main(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
