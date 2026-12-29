"""Private native timeouts stay inside one successful public observation."""

import json
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence import pytest_plugin, timing
from testence.engine import playwright_cdp, secondary_waits
from testence.evidence import EvidenceWriter
from testence.timing_aggregate import load_aggregate
from testence.timing_waits import WaitOutcomes, render_waits, summarize_operations, wait_row
from tests.test_text_wait_budget import Probe


def measure(monkeypatch, ready=230, overhead=4, budget=1000, trace=False):
    p = Probe(monkeypatch, ready=ready, overhead=overhead)
    p.engine._tracing = trace
    p.engine.expect_visible(p.target, timeout_ms=budget)
    (entry,) = p.engine.wait_ledger()
    assert entry["ok"] and entry["ms"] == ready
    return p.budgets, entry


def payload(*entries):
    return dict(
        by_op=summarize_operations(list(entries)),
        ops=len(entries),
        waited_ms=round(sum(e["ms"] for e in entries), 1),
    )


def complete_wait_row(outcomes: list[WaitOutcomes]) -> dict[str, Any]:
    row = wait_row(outcomes, complete=True)
    assert row is not None, "A complete wait ledger must retain its totals"
    return row


def observed(event):
    result = WaitOutcomes()
    result.observe(event)
    return result


@pytest.mark.parametrize(
    ("ready", "trace", "budget", "calls", "prefix"),
    [
        (0, False, 1000, [100], (0, 0, 0)),
        (230, True, 1000, [1000], (0, 0, 0)),
        (120, False, 250, [250], (0, 0, 0)),
        (140, False, 1000, [100, 100], (1, 100, 104000)),
        (230, False, 1000, [100, 100, 100], (2, 200, 208000)),
        (380, False, 1000, [100, 100, 100, 250], (3, 300, 312000)),
        (1990, False, 10000, [100] * 3 + [250] * 6 + [2450], (9, 1800, 1836000)),
    ],
)
def test_probe_count_and_elapsed_host_time(monkeypatch, ready, trace, budget, calls, prefix):
    actual, entry = measure(monkeypatch, ready, budget=budget, trace=trace)
    assert actual == calls
    assert entry["visibility_probes"] == prefix
    assert secondary_waits.summary(entry)["visibility_probes"] == prefix
    summary = complete_wait_row([observed(payload(entry))])
    assert summary["ok"] == {"n": 1, "ms": ready} and summary["failed"]["n"] == 0
    probes = summary["visibility_probes"]
    assert probes["calls"] == len(calls) and probes["timeouts"] == len(calls) - 1
    assert probes["elapsed_ms"] == prefix[-1] / 1000
    assert ("probe timeouts" in " ".join(render_waits(summary))) == (len(calls) > 1)


def test_final_remaining_budget_is_still_dispatched(monkeypatch):
    calls, entry = measure(monkeypatch, ready=995)
    assert calls[:-1] == [100] * 3 + [250] * 2 and calls[-1] in (180, 181)
    assert entry["visibility_probes"] == (5, 800, 820000)


@pytest.mark.parametrize("reason", ["deadline", "late", "strict", "rewrite"])
def test_error_cannot_supply_a_successful_measurement(monkeypatch, reason):
    p = Probe(monkeypatch, ready=130)
    errors = (AssertionError, Error)
    if reason == "rewrite":
        monkeypatch.setattr(
            p.engine,
            "_response_rewrites",
            SimpleNamespace(check=Mock(side_effect=Error("rewrite"))),
        )
    elif reason == "deadline":
        p.ready = None
    else:

        def reply(*, state, timeout):
            p.budgets.append(timeout)
            if len(p.budgets) == 1:
                p.now = 102
                raise PlaywrightTimeout("pending")
            if reason == "strict":
                raise Error("strict mode violation")
            p.now = 1001

        monkeypatch.setattr(p, "wait_for", reply)
    with pytest.raises(errors):
        p.engine.expect_visible(p.target, timeout_ms=1000)
    if reason != "deadline":
        assert p.budgets == [100, 100]
    (entry,) = p.engine.wait_ledger()
    assert not entry["ok"] and "visibility_probes" not in entry
    summary = complete_wait_row([observed(payload(entry))])
    assert "visibility_probes" not in summary and summary["failed"]["n"] == 1


def test_reports_include_non_top_calls_secondary_browsers_and_legacy_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(pytest_plugin, "_RUN_WAITS", [])
    _, first = measure(monkeypatch)
    _, immediate = measure(monkeypatch, ready=10)
    other = secondary_waits.summary(first)
    old = {"op": "expect_visible", "ms": 17.0, "ok": True, "detail": "private-value"}
    slow = {"op": "goto", "ms": 450.0, "ok": True, "detail": "private-value"}
    with EvidenceWriter(tmp_path, run_id="windows", worker="") as writer:
        writer.emit("run.start")
        for label, ledger in (
            ("primary", [slow] * 6 + [first, immediate]),
            ("secondary", [other, old]),
        ):
            writer.emit("test.start", test=label)
            pytest_plugin._emit_waits(writer, label, ledger, time.perf_counter())
            writer.emit("test.end", test=label, status="passed", duration_ms=4500)
        writer.emit("run.end", duration_ms=9000)
    report = timing.load(writer.run_dir)
    result = report["wait_outcomes"]
    assert result == load_aggregate(writer.run_dir)["wait_outcomes"]
    assert "private-value" not in json.dumps(result)
    assert result["visibility_probes"] == dict(
        measured=3,
        unmeasured=1,
        repeated=2,
        calls=7,
        timeouts=4,
        requested_ms=400,
        elapsed_ms=416.0,
    )
    assert result["by_op"]["expect_visible"]["ok"] == dict(n=4, ms=487.0)
    assert "4 probe timeouts took 416.000 ms" in timing.render(report)
    assert all(t["wait_outcomes"]["visibility_probes"]["repeated"] == 1 for t in report["by_test"])


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("measured", True),
        ("measured", 2),
        ("repeated", -1),
        ("repeated", 0),
        ("timeouts", 1.5),
        ("timeouts", 31),
        ("timeouts", 0),
        ("requested_ms", 199),
        ("requested_ms", 3000),
        ("elapsed_us", 0),
        ("elapsed_us", 231000),
        ("elapsed_us", "private"),
        ("label", "private"),
    ],
)
def test_corrupt_group_does_not_leak_or_supply_a_partial_breakdown(monkeypatch, key, value):
    _, entry = measure(monkeypatch)
    event = payload(entry)
    good = observed(event)
    event["by_op"]["expect_visible"]["visibility_probes"][key] = value
    bad = observed(event)
    for pair in ([good, bad], [bad, good]):
        row = complete_wait_row(pair)
        assert "visibility_probes" not in row and "private" not in json.dumps(row)
        assert row["ok"] == dict(n=2, ms=460.0) and "deadlines" in row
    assert complete_wait_row([good])["visibility_probes"]["calls"] == 3
    assert wait_row([good], complete=False) is None


@pytest.mark.parametrize(
    "changes",
    [
        dict(op="click"),
        dict(ok=1),
        dict(ok=False),
        dict(visibility_probes=(True, 100, 100000)),
        dict(visibility_probes=(0, 0, 1)),
        dict(visibility_probes=(1, 100, "private")),
    ],
)
def test_secondary_waits_only_carry_trusted_fields(monkeypatch, changes):
    _, entry = measure(monkeypatch)
    changed = {**entry, **changes}
    assert "visibility_probes" not in secondary_waits.summary(changed)
    assert "visibility_probes" not in complete_wait_row([observed(payload(changed))])


def test_experimental_pair_keeps_total_budget_and_first_read(monkeypatch):
    monkeypatch.setattr(
        playwright_cdp, "_VISIBILITY_WINDOWS", (100, 200, *playwright_cdp._VISIBILITY_WINDOWS[3:])
    )
    calls, entry = measure(monkeypatch)
    assert calls == [100, 200] and entry["visibility_probes"] == (1, 100, 104000)
    calls, entry = measure(monkeypatch, ready=998)
    assert calls[:-1] == [100, 200, 250, 250] and calls[-1] in (184, 185)
    assert entry["visibility_probes"] == (4, 800, 816000)
