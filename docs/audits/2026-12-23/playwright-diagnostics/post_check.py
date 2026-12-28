"""Compare synthetic paired samples and verify status against independent scan output."""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from fingerprint_compare import steps, validate
from fingerprint_trace import verify

from testence.evidence import read_serial_ledger


def aggregate(output):
    for channel in ("chromium", "chromium-headless-shell"):
        print(channel)
        groups = defaultdict(list)
        for folder in ("post325", "post325b", "post325c"):
            series = json.loads((output / folder / f"{channel}.json").read_bytes())
            assert len(series) == 10
            for name, rows in series.items():
                assert len(rows) == 16 and all(min(x, y) > 0 for x, y in rows)
                groups[name].extend(rows)
        assert len(groups) == 10
        groups["all"] = [pair for rows in groups.values() for pair in rows]
        for name, rows in groups.items():
            a, b = zip(*rows, strict=True)
            print(
                name,
                "paired %",
                round(median(100 * (1 - y / x) for x, y in rows), 2),
                "wins",
                sum(x > y for x, y in rows),
                "of",
                len(rows),
                "aggregate %",
                round(100 * (1 - sum(b) / sum(a)), 2),
                "ms per read saved",
                round((sum(a) - sum(b)) / len(rows) / 6e6, 3),
            )


def validate_status(event, state):
    observed = event.get("fingerprint_status")
    if event.get("fingerprint"):
        assert state in ("value", "other") and "fingerprint_status" not in event
    elif state == "other":
        assert observed is None
    else:
        assert observed == {"raised": "error", "value": "invalid", "empty": "empty"}[state]


def controls():
    for record, state in (
        ({}, "empty"),
        ({"fingerprint_status": "empty"}, "raised"),
        ({"fingerprint_status": "error"}, "value"),
        ({"fingerprint_status": "empty", "fingerprint": {"tag": "div"}}, "value"),
        ({"fingerprint": {"tag": "div"}}, "empty"),
    ):
        try:
            validate_status(record, state)
        except AssertionError:
            continue
        raise AssertionError("Invalid status was accepted")


def audit(suite, output, tag, fresh):
    prefix = f"s8295-ch{tag}"
    name = f"{prefix}-pairedcss"
    folder = output / prefix / name
    events = list(read_serial_ledger(suite / "runs" / name))
    terminal = events[-1]
    assert terminal["kind"] == "run.end" and terminal["passed"] == 20 and terminal["failed"] == 4
    costs = json.loads((folder / "fingerprints-cost.json").read_bytes())
    assert len(costs["rows"]) == 2432 and costs["unmatched"] == 0
    scans = verify(folder, events) if fresh else {}
    stats = Counter()
    spans = {}
    identities = []
    for (event, targeted), row in zip(steps(events), costs["rows"], strict=True):
        validate(row, event, targeted)
        if fresh:
            validate_status(event, scans[event["seq"]])
            status = event.get("fingerprint_status")
            if status:
                stats[status] += 1
            if targeted:
                assert bool(status) != bool(event.get("fingerprint"))
        if not targeted:
            continue
        method = (event.get("operation") or {}).get("method")
        if fresh and method in ("fill", "select"):
            assert event["fingerprint"]["text"] == ""
        key = event["case_id"], event["step"], method
        assert key not in spans
        spans[key] = row["read"]
        identities.append((key, row["selector"], row["scoped"], row["present"]))
    print(name, "run ms", terminal["duration_ms"], "status", dict(stats))
    assert len(spans) == 1920
    return identities, spans, stats


def compare(suite, output, old, new):
    identities, before, _ = audit(suite, output, old, False)
    latest, after, stats = audit(suite, output, new, True)
    assert [r[:3] for r in identities] == [r[:3] for r in latest]
    for a, b in zip(identities, latest, strict=True):
        if a != b:
            print("presence", a[0], a[3], b[3], "ms", before[a[0]] / 1e6, after[b[0]] / 1e6)
    for op in ("click", "fill", "select", "actions", "all"):
        keys = [
            k
            for k in before
            if op == "all"
            or k[2] == op
            or (op == "actions" and k[2] in ("click", "fill", "select"))
        ]
        a, b = (sum(times[k] for k in keys) / 1e6 for times in (before, after))
        print(op, len(keys), "ms", round(a, 2), round(b, 2), "delta %", round(100 * (b / a - 1), 2))
    assert stats == {"empty": 139}
    assert identities == latest


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    suite, output = map(Path, sys.argv[1:3])
    controls()
    aggregate(output)
    for pair in sys.argv[3:]:
        assert len(pair) == 2 and pair.isalpha()
        compare(suite, output, *pair)
