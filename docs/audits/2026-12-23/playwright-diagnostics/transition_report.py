"""Join the pairedcss menu click and enabled result. Page marks are timing hints only."""

import json
import sys
from math import ceil
from pathlib import Path
from statistics import median
from uuid import UUID

from dashboard_report import samples, targets

from testence.assurance import strict_step_edge
from testence.evidence import read_serial_ledger

OWNER = (
    "project_id",
    "case_id",
    "test",
    "variant_id",
    "attempt_id",
    "proof_id",
    "plan_digest",
    "test_digest",
    "policy_digest",
    "run",
    "run_id",
    "worker",
)


def steps(events, expected):
    by_seq = {e["seq"]: e for e in events}
    assert len(by_seq) == len(events)
    result = {}
    for seq, (case, kind) in expected.items():
        if kind != 2:
            continue
        a, b, c, d = (by_seq[seq + j] for j in (-1, 0, 1, 2))
        button = "Создать банкет" if case == 460 else "Новый шаблон"
        target = f"role='button' name='{button}'"
        step = 10 if case in (455, 460) else 8
        assert b["case_id"] == f"banquets.ru.core-{case}"
        assert all(type(b[k]) is str and b[k].strip() for k in OWNER)
        for i, event in enumerate((a, b, c, d)):
            assert type(event["seq"]) is int and strict_step_edge(event)
            assert all(event[k] == b[k] for k in OWNER)
            assert type(event["depth"]) is int and event["depth"] == int(case == 460)
            assert event["kind"] == ("step.end" if i % 2 else "step.start")
            assert event["step"] == f"s{step + i // 2}"
            if i % 2:
                assert (
                    event["status"] == "ok"
                    and type(event["children"]) is int
                    and event["children"] == 0
                )
                assert (
                    type(event["duration_ms"]) in (int, float) and 0 <= event["duration_ms"] < 1e8
                )
        assert a["target"] == "css='a[href=\"/banquets\"]'"
        operation = dict(
            method="click",
            producer="testence.dsl.steps.Actions.click",
            engine_type="testence.engine.playwright_cdp.PlaywrightCdpEngine",
        )
        if case == 463:
            context = a["operation"].get("browser_context")
            assert isinstance(context, str) and len(context) == 32
            token = UUID(context)
            assert token.version == 4 and token.hex == context
            operation["browser_context"] = context
        assert a["operation"] == dict(operation, dispatch="not_called")
        assert b["operation"] == dict(operation, dispatch="returned")
        assert c["target"] == target and c["intent"] == f"expect {target} enabled"
        assert c.get("operation") is None and d.get("operation") is None
        fp = d["fingerprint"]
        assert fp["role"] == fp["tag"] == "button" and fp["text"] == button
        result[seq] = (case, b["duration_ms"], d["duration_ms"])
    return result


def spans(data, dashboard, run, pairs):
    assert set(data) == {"run", "rows", "pending", "errors"} and data["run"] == run
    assert type(data["pending"]) is int and data["pending"] == 0 and data["errors"] == []
    assert type(data["rows"]) is list and len(data["rows"]) == len(pairs)
    menus = [r for r in dashboard["rows"] if r[3] == 2]
    clocks = {r[0]: r for r in menus}
    assert len(clocks) == len(menus)
    assert list(clocks) == list(pairs)
    result = []
    for (seq, (case, click, enabled)), row in zip(pairs.items(), data["rows"], strict=True):
        assert type(row) is list
        left, right, span, tail, hit, read, code, ready, matched = row
        assert all(type(v) is int and 0 < v < 2**63 for v in (left, right, span, tail, code))
        assert left == seq and right == seq + 2 and code == (2 if case == 460 else 1)
        assert all(type(v) in (float, int) for v in (hit, read, ready, matched))
        assert 0 <= hit <= ready <= read < 1e8
        key, owner, rtt, kind, begin, first, at, sampled, count = clocks[seq]
        assert all(type(v) is int for v in (key, owner, kind, count)) and count == 1
        assert all(type(v) in (float, int) for v in (begin, first, at, sampled))
        assert begin == 0 <= matched <= first <= at
        assert type(rtt) is int and 0 < rtt < 2**63
        assert owner == case and (hit, read) == (at, sampled)
        # 0.1 ms rounding of the two step durations. The span includes their gap.
        total = span / 1e6
        assert click + enabled - 0.101 <= total < 1e8
        # Both DOM marks are in one document. Host and DOM origins need not agree.
        # Allow 1 ms quantization per DOM timestamp, plus the full read trip.
        assert tail / 1e6 - 2 <= read - hit <= (tail + rtt + span) / 1e6 + 2
        upper = read - ready - tail / 1e6 + 2
        result.append(
            dict(
                host=total,
                click=click,
                enabled=enabled,
                link_to_input=hit - first,
                match_to_link=first - matched,
                match_to_input=hit - matched,
                input_to_button=ready - hit,
                link_to_button=ready - first,
                remaining_min=upper - rtt / 1e6 - 4,
                remaining_max=upper,
            )
        )
    return result


def report(suite, folder):
    run = folder.name
    events = list(read_serial_ledger(suite / "runs" / run))
    expected = targets(events, run)
    pairs = steps(events, expected)
    assert len(pairs) == 24
    dashboard = json.loads((folder / "dashboard-clock.json").read_bytes())
    samples(dashboard, run, expected)
    data = json.loads((folder / "transition-clock.json").read_bytes())
    rows = spans(data, dashboard, run, pairs)
    print(run, "first case", next(iter(pairs.values()))[0], "observations", len(rows))
    for field in rows[0]:
        later = sorted(r[field] for r in rows[1:])
        print(
            field,
            "first, remaining p50/p95 ms",
            *(
                round(x, 3)
                for x in (rows[0][field], median(later), later[ceil(len(later) * 0.95) - 1])
            ),
        )
    print("marker certainly after enabled step", sum(r["remaining_max"] < 0 for r in rows))
    print("uncertain order", sum(r["remaining_min"] <= 0 <= r["remaining_max"] for r in rows))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable validation")
    report(Path(sys.argv[1]), Path(sys.argv[2]))
