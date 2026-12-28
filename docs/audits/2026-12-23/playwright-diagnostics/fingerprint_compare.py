"""Cross-check the diagnostic timers with archived Testence and driver evidence."""

import json
import re
import sys
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path
from statistics import median
from uuid import UUID

from click_compare import receipts
from fingerprint_trace import verify

from testence.evidence import read_serial_ledger


def steps(events):
    result = []
    opened = {}
    for e in events:
        if e["kind"] not in ("step.start", "step.end"):
            continue
        key = (e["proof_id"], e["step"])
        if e["kind"] == "step.start":
            assert key not in opened
            opened[key] = e
        else:
            start = opened.pop(key)
            assert start["seq"] < e["seq"]
            if e["status"] == "ok":
                assert not e.get("fingerprint_kept")
                result.append((e, bool(start.get("target"))))
    assert not opened and result
    return result


def changes(before, after, *, report_delta=None):
    differences = Counter()
    identity = {}
    inverse = {}
    for (x, targeted), (y, other) in zip(before, after, strict=True):
        assert targeted == other
        assert all(x.get(k) == y.get(k) for k in ("case_id", "variant_id", "step", "status"))
        a, b = x.get("fingerprint"), y.get("fingerprint")
        if bool(a) != bool(b):
            differences["lost" if a else "gained"] += 1
            print("presence", x["seq"], y["seq"], bool(a), bool(b))
            continue
        if not a:
            assert a == b
            continue
        assert a.keys() == b.keys()
        if a["id"] != b["id"]:
            for name in (a["id"], b["id"]):
                assert name and re.fullmatch(r"[a-f0-9-]{36}", name[-36:])
                assert UUID(name[-36:]).version == 4
                assert str(UUID(name[-36:])) == name[-36:]
            assert a["id"][:-36] == b["id"][:-36]
            differences["id"] += 1
        assert identity.setdefault(a["id"], b["id"]) == b["id"]
        assert inverse.setdefault(b["id"], a["id"]) == a["id"]
        for k in a.keys() - {"id"}:
            if a[k] != b[k]:
                differences[k] += 1
                print(
                    "difference",
                    y["seq"],
                    k
                    if k in {"classes", "role", "text", "tag", "testid", "ariaLabel"}
                    else "other",
                )
    if report_delta is not None:
        report_delta(differences)
    assert not (differences["lost"] or differences["gained"]), "fingerprint presence changed"
    return differences


def validate(row, event, targeted):
    assert set(row) == {
        "seq",
        "selector",
        "scoped",
        "present",
        "store",
        "snapshot",
        "ns",
        "read",
        "record",
        "emit",
    }
    for k in ("seq", "ns", "read", "record", "emit"):
        assert type(row[k]) is int and row[k] >= 0
    assert row["seq"] == event["seq"] and row["emit"] > 0
    assert 0 < row["ns"] <= (event["duration_ms"] + 0.051) * 1e6
    assert row["ns"] >= row["read"] + row["record"]
    assert row["selector"] in {"none", "css", "role", "testid", "text", "label", "other"}
    for k in ("snapshot", "present", "store", "scoped"):
        assert type(row[k]) is bool
    assert row["present"] == bool(event.get("fingerprint"))
    assert (row["selector"] != "none") == targeted
    assert not row["scoped"] or targeted
    assert int(row["snapshot"]) + int(row["read"] > 0) == int(targeted)
    assert (row["record"] > 0) == (row["present"] and row["store"])


def report(label, rows):
    assert rows
    print(
        label,
        len(rows),
        "snap",
        sum(r["snapshot"] for r in rows),
        "read",
        sum(r["read"] > 0 for r in rows),
        "present",
        sum(r["present"] for r in rows),
        "recorded",
        sum(r["record"] > 0 for r in rows),
        "total read record emit ms",
        *[round(sum(r[k] for r in rows) / 1e6, 2) for k in ("ns", "read", "record", "emit")],
        "median ms",
        round(median(r["ns"] for r in rows) / 1e6, 3),
    )


def parse(events, data, folder):
    assert data["unmatched"] == 0
    rows = data["rows"]
    successful = steps(events)
    assert len(successful) == len(rows) == 2432
    assert len(set(r["seq"] for r in rows)) == len(rows)
    samples, clicks = receipts(folder, events)
    assert len(samples) == 618
    by_seq = {step["seq"]: costs.total() for (costs, _), step in zip(samples, clicks, strict=True)}
    outside = 0
    groups = defaultdict(list)
    for (event, targeted), row in zip(successful, rows, strict=True):
        validate(row, event, targeted)
        method = (event.get("operation") or {}).get("method") or "other"
        if method == "click":
            rest = event["duration_ms"] * 1e6 - by_seq.pop(event["seq"])
            assert rest + 51000 >= row["ns"]
            outside += rest
        groups[method].append(row)
        if row["read"]:
            groups["read." + row["selector"] + (".within" if row["scoped"] else "")].append(row)
    assert not by_seq
    print("outside click ms", round(outside / 1e6, 2))
    report("all", rows)
    for label, group in sorted(groups.items()):
        report(label, group)
    for dirty, ns in data["flushes"]:
        assert type(dirty) is bool and type(ns) is int and ns > 0
    print(
        "flushes",
        len(data["flushes"]),
        "dirty",
        sum(f[0] for f in data["flushes"]),
        "ms",
        round(sum(f[1] for f in data["flushes"]) / 1e6, 2),
    )


def controls():
    fp = dict(id="control", text="A")
    event = dict(seq=5, step="s1", duration_ms=1, fingerprint=fp)
    row = dict(
        seq=5,
        selector="role",
        store=True,
        present=True,
        scoped=False,
        snapshot=False,
        read=100,
        record=20,
        ns=130,
        emit=35,
    )
    validate(row, event, True)
    cases = dict(
        seq=6,
        selector="none",
        store=False,
        present=False,
        snapshot=True,
        read=0,
        record=True,
        ns=119,
        emit=0,
    )
    for k, v in cases.items():
        try:
            validate({**row, k: v}, event, True)
        except AssertionError:
            continue
        raise AssertionError(k)
    for bad in (dict(id="changed", text="A"), None):
        try:
            changes([(event, True)], [({**event, "fingerprint": bad}, True)])
        except AssertionError:
            continue
        raise AssertionError("altered identity")
    other = deepcopy(event)
    other["fingerprint"]["text"] = "B"
    assert changes([(event, True)], [(other, True)]) == {"text": 1}

    def example(n):
        tok = f"00000000-0000-4000-8000-{n:012d}"
        return ({**event, "fingerprint": {**fp, "id": "test-" + tok}}, True)

    left = [example(1), example(2), example(2)]
    right = [example(3), example(4), example(4)]
    assert changes(left, right) == {"id": 3}
    for modified in ([1, 4, 5], [4, 4, 4]):
        try:
            changes(left, [example(i) for i in modified])
        except AssertionError:
            continue
        raise AssertionError("altered identity mapping")
    print("controls", len(cases) + 5)


def main(suite, root, tags):
    controls()
    assert len(set(tags)) == len(tags) >= 1
    original = None
    pairs = []
    for tag in tags:
        assert re.fullmatch("[a-z]+", tag)
        name = f"s8295-ch{tag}-pairedcss"
        folder = root / f"s8295-ch{tag}" / name
        events = list(read_serial_ledger(suite / "runs" / name))
        now = steps(events)
        assert len(now) == 2432 and sum(t for _, t in now) == 1920
        print(name)
        scans = verify(folder, events) if (folder / "scan-results.json").exists() else {}
        if tag == "l":
            assert scans
        dialog = [
            e
            for e, _ in now
            if e["case_id"] == "banquets.ru.core-465" and e["step"] in {"s67", "s68", "s69"}
        ]
        assert [e["step"] for e in dialog] == ["s67", "s68", "s69"]
        print(
            "CORE-465",
            [
                (e["seq"], e["duration_ms"], bool(e.get("fingerprint")), scans.get(e["seq"]))
                for e in dialog
            ],
        )
        if original is None:
            original = now
        else:
            pairs.append((tag, now))
        path = folder / "fingerprints-cost.json"
        if tag in {"h", "i", "j"}:
            assert not path.exists()
        else:
            parse(events, json.loads(path.read_text(encoding="utf-8")), folder)
    failures = []
    for tag, now in pairs:
        print("compare", tags[0], tag)
        try:
            fields = changes(original, now, report_delta=lambda c: print("changed fields", dict(c)))
        except AssertionError:
            failures.append(tag)
            print("failed identity or presence check", tag)
        else:
            if fields:
                failures.append(tag)
    if failures:
        print("fingerprints differ", failures)
        return 1
    return 0


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    try:
        sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]))
    except Exception:
        import traceback

        traceback.print_exc()
        sys.exit(2)
