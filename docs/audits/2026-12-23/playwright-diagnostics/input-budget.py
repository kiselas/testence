"""S8-341. Offline attribution for the two pinned synthetic captures. Aggregates only."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from fingerprint_compare import steps
from fingerprint_compare import validate as validate_fingerprint
from fingerprint_trace import verify as scan_results
from post_check import validate_status
from step_clock_check import validate as validate_clock

from testence.evidence import read_serial_ledger

FILES = ("step-clock.json", "fingerprints-cost.json", "scan-results.json", "run.jsonl")
PINS = {
    "u": (
        "fbafb1ee27948b67582139a9b59471c1e841ebc79e0143f46f2d8560e7b384b7",
        "26f4597cecb2db4bfbb1d2a0ecccb341c9913a7e10916f811433289132489b62",
        "f9f09ef5762a68b7b9c680db96f7936c13825f0f67f3e696b99661154164f339",
        "46d633d48d0d9ee8b913465072e3289548fd1a10d8948655fdeee508715eceb1",
    ),
    "v": (
        "36a7abcf50e93917164a5c9ffc018b77b387dcb2e0ed276dca9ad48fd67bf5a9",
        "0f2b577242b272c7c9ec04f48c010a8ccd2fefa79c07eaea219d3a08ecab49b5",
        "8ffc83d470c15766702ed379dcf855295d61dc0b1738b1fd09cd8756983dfb14",
        "451c53b666bc1f2f883ceb015affbdd4383e4c7f70008f62acbf36c259fb099f",
    ),
}
KNOWN = ("banquets.ru.core-465", "s182", 4835)


def checked(tag, files):
    assert tuple(hashlib.sha256(data).hexdigest() for data in files) == PINS[tag]


def rejected(test, *args):
    try:
        test(*args)
    except AssertionError:
        return
    raise AssertionError("control accepted")


def bounds(own, row, calls, ns):
    # The scan performs one synchronous input_value within element_fingerprint.
    # Any other input_value on the step is outside Actions._fingerprint.
    assert 0 < row["read"] <= row["ns"] <= own
    assert calls in (1, 2)
    if calls == 1:
        assert 0 < ns <= row["read"]
        return ns, ns
    low = max(1, ns - (own - row["ns"]))
    high = min(row["read"], ns - 1)
    assert low <= high
    return low, high


def index(events, costs, scans):
    assert len(costs["rows"]) == 2432 and costs["unmatched"] == 0
    by_seq = {}
    for (event, targeted), row in zip(steps(events), costs["rows"], strict=True):
        validate_fingerprint(row, event, targeted)
        seq = event["seq"]
        assert seq not in by_seq and not row["snapshot"]
        validate_status(event, scans[seq])
        if targeted:
            assert bool(event.get("fingerprint")) != bool(event.get("fingerprint_status"))
        by_seq[seq] = row
    assert by_seq.keys() == scans.keys()
    return by_seq


def auxiliary(events):
    # Assign native usage only to the innermost step, as in step_clock.observe.
    stack = []
    native = Counter()
    waits = Counter()
    passed = Counter()
    for e in events:
        kind = e["kind"]
        key = e.get("proof_id"), e.get("step")
        if kind == "step.start":
            stack.append(key)
        elif kind == "step.end":
            assert stack.pop() == key
        elif kind == "native.used" and stack:
            native[stack[-1]] += 1
        elif kind == "test.waits":
            assert e["proof_id"] not in waits
            waits[e["proof_id"]] = e["by_op"].get("expect_value", {}).get("n", 0)
        elif kind == "assertion" and e["oracle_kind"] == "ui" and e["outcome"] == "passed":
            passed[key] += 1
    assert not stack and len(waits) == 24
    return native, waits, passed


def analyze(events, records, costs, scans):
    lookup = index(events, costs, scans)
    native, waits, passed = auxiliary(events)
    expected = Counter()
    counts, spent, identities = Counter(), Counter(), {}
    for event, own, commands, *_ in records:
        seq = event["seq"]
        key = event["proof_id"], event["step"]
        method = (event.get("operation") or {}).get("method")
        calls, ns, errors = commands.get("input_value", (0, 0, 0))
        assert not errors
        state = scans.get(seq)
        row = lookup.get(seq)
        address = (event["case_id"], event["variant_id"], event["step"])
        assert address not in identities
        identities[address] = method, event["status"], calls, state
        if not calls:
            assert state in ("other", None)
            continue
        counts["all"] += calls
        spent["all"] += ns
        if state is None:
            assert event["status"] == "fail" and method == "expect_together" and calls == 1
            assert not row and not native[key]
            group = "failed-check"
        elif state == "other":
            assert method is None and native[key] and row["selector"] == "none"
            assert not row["read"] and event["status"] == "ok"
            group = "native"
        else:
            assert state in ("value", "empty") and row["present"] == (state == "value")
            low, high = bounds(own, row, calls, ns)
            spent["post-low"] += low
            spent["post-high"] += high
            counts["post"] += 1
            if calls == 2:
                assert method is None and not event["children"] and not native[key]
                assert state == "value" and set(commands) == {"input_value"}
                expected[event["proof_id"]] += 1
                group = "mixed"
            elif state == "empty":
                assert method in ("click", None)
                group = "empty-click" if method else "empty-other"
            elif method in ("fill", "click", "select"):
                group = "action"
            elif method and method.startswith("expect_"):
                group = "after-check"
                if method == "expect_value":
                    assert passed[key] == 1
                    expected[event["proof_id"]] += 1
                    counts["after-bound-value"] += 1
                    spent["after-bound-value"] += ns
            else:
                assert method is None
                group = "untyped"
        if (event["case_id"], event["step"], seq) == KNOWN:
            assert calls == 1 and method == "click"
            spent["known"] += ns
        counts[group] += calls
        spent[group] += ns
    assert waits == expected and sum(waits.values()) == 105
    assert counts["after-bound-value"] == 102 and counts["mixed"] == 6
    assert counts["post"] == 1647 and counts["all"] == 1707
    assert counts["native"] == 55 and counts["failed-check"] == 2
    groups = (
        "action",
        "after-check",
        "untyped",
        "empty-click",
        "empty-other",
        "mixed",
        "native",
        "failed-check",
    )
    assert sum(spent[key] for key in groups) == spent["all"] and spent["known"] > 0
    assert sum(counts[key] for key in groups) == counts["all"]
    return identities, counts, spent, groups


def profile(suite, z, tag):
    prefix = f"s8295-ch{tag}"
    name = prefix + "-pairedcss"
    folder = z / prefix / name
    ledger = suite / "runs" / name
    paths = [folder / f for f in FILES[:-1]] + [ledger / FILES[-1]]
    data = [path.read_bytes() for path in paths]
    checked(tag, data)
    # Reject foreign receipts even when run sizes, selectors and outcomes coincide.
    rejected(checked, "u" if tag == "v" else "v", data)
    for i in range(len(data)):
        altered = data.copy()
        altered[i] += b" "
        rejected(checked, tag, altered)
    events = list(read_serial_ledger(ledger))
    assert all(e["run_id"] == name for e in events)
    terminal = events[-1]
    assert terminal["kind"] == "run.end" and (terminal["passed"], terminal["failed"]) == (20, 4)
    scans = scan_results(folder, events)
    checked(tag, [path.read_bytes() for path in paths])
    records = validate_clock(events, json.loads(data[0]))
    costs = json.loads(data[1])
    ids, counts, spent, groups = analyze(events, records, costs, scans)
    # Structural controls independent of the pins.
    n = next(i for i, r in enumerate(records) if scans.get(r[0]["seq"]) == "empty")
    e, own, cmds, *_ = records[n]
    changed = scans.copy()
    changed[e["seq"]] = "value"
    rejected(analyze, events, records, costs, changed)
    for replacement in ([0, 0, 0], [1, own + 1, 0], [1, 1, 1]):
        modified = records.copy()
        modified[n] = (e, own, {**cmds, "input_value": replacement})
        rejected(analyze, events, modified, costs, scans)
    print(tag, "ms", terminal["duration_ms"], "controls", 9)
    for group in ("all", *groups, "after-bound-value", "known"):
        print(group, counts[group] if group != "known" else 1, round(spent[group] / 1e6, 4))
    for method, command in (
        ("expect_value", "evaluate_all" if tag == "v" else "other"),
        ("expect_value", "wait_for_timeout"),
        ("expect_together", "wait_for_timeout"),
    ):
        blocks = [
            commands.get(command, (0, 0, 0))
            for event, _, commands, *_ in records
            if (event.get("operation") or {}).get("method") == method and "input_value" in commands
        ]
        assert len(blocks) == (102 if method == "expect_value" else 2)
        assert all(not errors for _, _, errors in blocks)
        print(
            "outside input_value",
            method,
            command,
            sum(r[0] for r in blocks),
            sum(r[1] for r in blocks) / 1e6,
        )
    low, high = spent["post-low"], spent["post-high"]
    rest = spent["all"] - spent["native"] - spent["failed-check"]
    print(
        "diagnostic ms",
        low / 1e6,
        high / 1e6,
        "share %",
        100 * low / spent["all"],
        100 * high / spent["all"],
    )
    print("other in mixed ms", (rest - high) / 1e6, (rest - low) / 1e6)
    print(
        "run %",
        100 * low / 1e6 / terminal["duration_ms"],
        100 * high / 1e6 / terminal["duration_ms"],
    )
    print("all minus known ms", (spent["all"] - spent["known"]) / 1e6)
    print("hypothetical 10% saving ms", low / 1e7, high / 1e7)
    return ids


def compare(before, after):
    assert list(before) == list(after)
    differences = []
    for key, a in before.items():
        b = after[key]
        assert a[:3] == b[:3]
        if a[3] != b[3]:
            differences.append((key[0], key[2], a[3], b[3]))
    assert differences == [(*KNOWN[:2], "value", "empty")]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    try:
        first, second = (profile(Path(sys.argv[1]), Path(sys.argv[2]), tag) for tag in "uv")
        compare(first, second)
        rejected(compare, first, first)
        print("only known change, controls passed", 19)
    except Exception:
        raise SystemExit("Capture mismatch or invalid inputs") from None
