"""Audit host wall time inside steps against independent DSL boundaries."""

import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median

from post_check import audit
from step_budget import partition
from step_clock import ALL_KINDS

from testence.evidence import read_serial_ledger

LIFE = ("launch", "context", "cookies", "route", "page", "close")
TARGETS = {
    ("banquets.ru.core-465", "s44"),
    ("banquets.ru.core-458", "s74"),
    ("banquets.ru.core-453", "s44"),
}


def ms(n):
    return round(n / 1e6, 3)


def validate(events, rows):
    stack = []
    result = []
    samples = iter(rows)
    for e in events:
        if e["kind"] == "step.start":
            stack.append([e, 0, 0])
        if e["kind"] != "step.end":
            continue
        row = next(samples, None)
        assert type(row) is list and len(row) == 4
        seq, elapsed, own, costs = row
        assert type(seq) is int and seq == e["seq"]
        assert type(elapsed) is type(own) is int and 0 <= own <= elapsed
        assert type(costs) is dict and costs.keys() <= ALL_KINDS
        start, children, n = stack.pop()
        assert start["proof_id"] == e["proof_id"] and start["step"] == e["step"]
        assert own == elapsed - children and n == e["children"]
        if stack:
            stack[-1][1] += elapsed
            stack[-1][2] += 1
        for calls, duration, errors in costs.values():
            assert all(type(v) is int for v in (calls, duration, errors))
            assert duration > 0 and calls >= 1 and 0 <= errors <= calls
        total = sum(v[1] for v in costs.values())
        assert total <= own
        delta = elapsed / 1e6 - e["duration_ms"]
        assert -0.051 <= delta <= 5, (seq, delta)
        result.append((e, own, costs, own - total, delta))
    assert next(samples, None) is None and not stack and len(rows) == len(result) == 2450
    return result


def controls(events, rows):
    pos = next(i for i, row in enumerate(rows) if row[2] < row[1])
    seq, elapsed, own, costs = rows[pos]
    for replacement in (
        None,
        [seq + 1, elapsed, own, costs],
        [seq, elapsed, own + 1, costs],
        [seq, elapsed, own, {"invalid": [1, 1, 0]}],
        [seq, elapsed, own, {"db": [1, own + 1, 0]}],
        [seq, elapsed, own, {"db": [1, 1, 2]}],
        [seq, elapsed + 10000000, own + 10000000, costs],
    ):
        broken = rows.copy()
        if replacement is None:
            del broken[pos]
        else:
            broken[pos] = replacement
        try:
            validate(events, broken)
        except AssertionError:
            continue
        raise AssertionError("invalid span passed")


def show(label, group):
    counts = Counter()
    values = Counter()
    errors = Counter()
    for _, _, costs, rest, _ in group:
        values["remaining"] += rest
        for key, (n, duration, failed) in costs.items():
            counts[key] += n
            values[key] += duration
            errors[key] += failed
    print(
        label,
        len(group),
        "ms",
        ms(sum(values.values())),
        [(k, counts[k], ms(v)) for k, v in values.most_common()],
        "errors",
        dict(+errors),
    )
    assert sum(values.values()) == sum(r[1] for r in group)
    return counts


def focus(events, records, folder, tag):
    registration = {
        (e["proof_id"], e["step"])
        for e in events
        if e["kind"] == "step.start"
        and e["intent"] == "Зарегистрировать значение до передачи ответа странице"
    }
    qr = [r for r in records if (r[0]["proof_id"], r[0]["step"]) in registration]
    assert len(qr) == len(registration) == 14
    for event, _, costs, _, _ in qr:
        assert event["status"] == "ok" and event["children"] == 3
        assert costs["input_value"][0] == 1
        (proof,) = [
            e
            for e in events
            if e.get("proof_id") == event["proof_id"]
            and e["kind"] == "assertion"
            and e["assertion_id"].endswith(".invitation")
        ]
        assert proof["seq"] > event["seq"] and proof["outcome"] == "passed"
    show("invitation", qr)
    for case, steps, status in (
        ("443", ("s48", "s52"), "ok"),
        ("463", ("s45", "s92"), "fail"),
    ):
        selected = [
            r
            for r in records
            if r[0]["case_id"] == f"banquets.ru.core-{case}" and r[0]["step"] in steps
        ]
        assert [r[0]["step"] for r in selected] == list(steps)
        assert all(r[0]["status"] == status for r in selected)
        show(case, selected)
    if tag != "v":
        return
    outside = json.loads((folder / "outside-clock.json").read_bytes())
    assert outside.keys() == {"db", "api"}
    for key, n in (("db", 57), ("api", 63)):
        count, duration, failed = outside[key]
        assert count == n and type(duration) is int and duration > 0 and failed == 0
        inside = [r[2][key] for r in records if key in r[2]]
        print(
            key,
            "outside",
            count,
            ms(duration),
            "combined",
            count + sum(v[0] for v in inside),
            ms(duration + sum(v[1] for v in inside)),
        )
    (click,) = [r[0] for r in records if r[0]["seq"] == 4835]
    assert click["case_id"] == "banquets.ru.core-465" and click["step"] == "s182"
    assert click["operation"]["dispatch"] == "returned" and click["status"] == "ok"
    assert not click.get("fingerprint") and click["fingerprint_status"] == "empty"
    for suffix in ("edit.saved", "edit.name1", "edit.name2", "edited", "final"):
        (proof,) = [
            e
            for e in events
            if e["kind"] == "assertion"
            and e["proof_id"] == click["proof_id"]
            and e["assertion_id"] == click["case_id"] + "." + suffix
        ]
        assert proof["seq"] > click["seq"] and proof["outcome"] == "passed"
        assert proof["oracle_kind"] == ("ui" if suffix.startswith("edit.") else "custom")


def check(suite, z, tag):
    name = f"s8295-ch{tag}-pairedcss"
    folder = z / f"s8295-ch{tag}" / name
    events = list(read_serial_ledger(suite / "runs" / name))
    _, _, groups, _, _ = partition(events)
    rows = json.loads((folder / "step-clock.json").read_bytes())
    records = validate(events, rows)
    controls(events, rows)
    errors = [abs(r[-1]) for r in records]
    print(tag, "median abs delta ms", median(errors), "max", max(errors))
    counts = show("all", records)
    parents = [r for r in records if r[0]["children"]]
    show("composite", parents)
    print("ledger parents ms", groups["composite"])
    for key in sorted(TARGETS):
        group = [r for r in parents if (r[0]["case_id"], r[0]["step"]) == key]
        assert len(group) == 1
        show(key, group)
    print("launches", counts["launch"], "closed", counts["close"])
    assert counts["launch"] == counts["close"] == 13
    focus(events, records, folder, tag)
    audit(suite, z, tag, True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for tag in sys.argv[3:]:
        assert 1 <= len(tag) <= 2 and tag.isascii() and tag.islower() and tag.isalpha()
        check(Path(sys.argv[1]), Path(sys.argv[2]), tag)
