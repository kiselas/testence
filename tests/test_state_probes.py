"""State polling is diagnostic only. Preserve verdicts and the one host deadline."""

import json
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence import pytest_plugin, timing
from testence.engine import Target, playwright_cdp, secondary_waits
from testence.evidence import EvidenceWriter
from testence.timing_aggregate import load_aggregate
from testence.timing_waits import wait_row
from tests.test_text_wait_budget import Probe
from tests.test_visibility_probes import complete_wait_row, observed, payload


def meter(monkeypatch, answers):
    p = Probe(monkeypatch)
    pending = iter(answers)

    def read(*args, timeout):
        p.budgets.append(timeout)
        delay, value = next(pending)
        p.now += delay
        if isinstance(value, Exception):
            raise value
        return value

    def pause(ms):
        p.now += ms + 2

    target = SimpleNamespace(
        is_enabled=read, is_disabled=read, is_checked=read, input_value=read, get_attribute=read
    )
    monkeypatch.setattr(p.engine, "_locate", lambda _: target)
    monkeypatch.setattr(p.engine, "_require_page", lambda: SimpleNamespace(wait_for_timeout=pause))
    return p


@pytest.mark.parametrize(
    ("op", "args", "miss", "match"),
    [
        ("expect_enabled", (), False, True),
        ("expect_disabled", (False,), False, True),
        ("expect_checked", (), False, True),
        ("expect_unchecked", (False,), True, False),
        ("expect_attribute", ("key", "yes"), None, "yes"),
        ("expect_value", ("yes",), "no", "yes"),
    ],
)
def test_sample_measures_actual_pause_and_counts_misses_separately(
    monkeypatch, op, args, miss, match
):
    p = meter(monkeypatch, [(5, miss), (101, PlaywrightTimeout("pending")), (3, match)])
    method = {"expect_disabled": "expect_enabled", "expect_unchecked": "expect_checked"}.get(op, op)
    getattr(p.engine, method)(p.target, *args, timeout_ms=1000)
    assert p.budgets == [100] * 3
    (entry,) = p.engine.wait_ledger()
    assert entry["ms"] == 121 and entry["op"] == op
    assert entry["state_probes"] == (1, 1, 1, 12000, 0)
    row = complete_wait_row([observed(payload(entry))])
    assert row["state_probes"] == {
        op: dict(
            measured=1,
            unmeasured=0,
            repeated=1,
            mismatches=1,
            timeouts=1,
            pauses=1,
            pause_ms=12.0,
            native=0,
        )
    }
    assert row["ok"] == {"n": 1, "ms": 121.0}


@pytest.mark.parametrize(
    ("trace", "budget", "reads"), [(True, 10000, 0), (False, 200, 0), (False, 10000, 21)]
)
def test_native_expectation_counts_once_even_after_long_prefix(monkeypatch, trace, budget, reads):
    p = meter(monkeypatch, [(1, False)] * reads)
    p.engine._tracing = trace
    check = Mock()
    monkeypatch.setattr(playwright_cdp, "pw_expect", lambda _: check)
    p.engine.expect_enabled(p.target, timeout_ms=budget)
    check.to_be_enabled.assert_called_once()
    assert len(p.budgets) == reads
    (entry,) = p.engine.wait_ledger()
    row = complete_wait_row([observed(payload(entry))])["state_probes"]["expect_enabled"]
    assert row["native"] == 1 and row["mismatches"] == row["pauses"] == reads
    assert row["pause_ms"] == pytest.approx(p.now - reads)


@pytest.mark.parametrize("reason", ["strict", "late", "rewrite", "deadline"])
def test_failed_operation_does_not_contribute_a_confirmation(monkeypatch, reason):
    answer = {"strict": Error("strict mode violation"), "deadline": PlaywrightTimeout("late")}.get(
        reason, True
    )
    p = meter(monkeypatch, [(2, False), (1001 if reason in ("late", "deadline") else 1, answer)])
    if reason == "rewrite":
        monkeypatch.setattr(
            p.engine,
            "_response_rewrites",
            SimpleNamespace(check=Mock(side_effect=Error("rewrite"))),
        )
    with pytest.raises(Error if reason in ("rewrite", "strict") else AssertionError):
        p.engine.expect_enabled(p.target, timeout_ms=1000)
    (entry,) = p.engine.wait_ledger()
    assert not entry["ok"] and "state_probes" not in entry
    assert "state_probes" not in complete_wait_row([observed(payload(entry))])


def success():
    return dict(
        op="expect_enabled", detail="private", ok=True, ms=15.0, state_probes=(1, 0, 1, 12000, 0)
    )


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("native", 2),
        ("measured", True),
        ("measured", 2),
        ("repeated", 0),
        ("repeated", -1),
        ("pauses", 2),
        ("pauses", 0),
        ("pause_us", 15052),
        ("pause_us", -1),
        ("mismatches", 21),
        ("timeouts", 1.5),
        ("timeouts", -1),
        ("unexpected", "private"),
    ],
)
def test_corrupt_totals_withhold_only_the_state_breakdown_in_both_orders(key, value):
    raw = payload(success())
    raw["by_op"]["expect_enabled"]["state_probes"][key] = value
    bad = observed(raw)
    good = observed(payload(success()))
    for outcomes in ([good, bad], [bad, good]):
        row = complete_wait_row(outcomes)
        assert row["ok"] == dict(n=2, ms=30.0)
        assert "state_probes" not in row and "private" not in json.dumps(row)
    assert wait_row([good], complete=False) is None


@pytest.mark.parametrize(
    "change",
    [
        dict(op="click"),
        dict(ok=False),
        dict(state_probes=(False, 0, 0, 0, 0)),
        dict(state_probes=(0, 0, 1, 1, 0)),
        dict(state_probes=(1, 0, 1, 15052, 0)),
        dict(state_probes=(1, 0, 1, "private", 0)),
        dict(state_probes=(1, 0, 1, 0)),
    ],
)
def test_invalid_samples_do_not_cross_secondary_browser_boundary(change):
    entry = {**success(), **change}
    assert "state_probes" not in secondary_waits.summary(entry)
    assert "state_probes" not in complete_wait_row([observed(payload(entry))])


def test_serial_aggregate_and_secondary_preserve_all_successes(tmp_path, monkeypatch):
    monkeypatch.setattr(pytest_plugin, "_RUN_WAITS", [])
    legacy = dict(op="expect_enabled", detail="private", ok=True, ms=2.0)
    instant = dict(legacy, state_probes=(0, 0, 0, 0, 0))
    slow = dict(op="goto", detail="private", ok=True, ms=100.0)
    with EvidenceWriter(tmp_path, run_id="states", worker="") as writer:
        writer.emit("run.start")
        for label, ledger in (
            ("primary", [slow] * 6 + [instant, success()]),
            ("secondary", [secondary_waits.summary(success()), legacy]),
        ):
            writer.emit("test.start", test=label)
            pytest_plugin._emit_waits(writer, label, ledger, time.perf_counter())
            writer.emit("test.end", test=label, status="passed", duration_ms=1200)
        writer.emit("run.end", duration_ms=2500)
    report = timing.load(writer.run_dir)
    result = report["wait_outcomes"]
    assert result == load_aggregate(writer.run_dir)["wait_outcomes"]
    assert "private" not in json.dumps(result)
    assert result["state_probes"] == {
        "expect_enabled": dict(
            measured=3,
            unmeasured=1,
            repeated=2,
            mismatches=2,
            timeouts=0,
            pauses=2,
            pause_ms=24.0,
            native=0,
        )
    }
    assert "2 pauses took 24.000 ms" in timing.render(report)
    assert all(
        t["wait_outcomes"]["state_probes"]["expect_enabled"]["repeated"] == 1
        for t in report["by_test"]
    )
    assert "state_probes" not in complete_wait_row([observed(payload(legacy))])


def test_real_disabled_button_and_missing_target_have_different_verdicts():
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0)
    target = Target("role", "button", name="Save")
    try:
        engine.start()
        page = engine.native_page()
        page.set_content("<button disabled>Save</button>")
        engine.expect_enabled(target, False)
        with pytest.raises(AssertionError):
            engine.expect_enabled(target, timeout_ms=550)
        page.set_content("<p>Unavailable</p>")
        with pytest.raises(AssertionError):
            engine.expect_enabled(target, False, timeout_ms=550)
        entries = [
            e for e in engine.wait_ledger() if e["op"] in ("expect_enabled", "expect_disabled")
        ]
        assert [e["ok"] for e in entries] == [True, False, False]
        assert ["state_probes" in e for e in entries] == [True, False, False]
        summary = complete_wait_row([observed(payload(*entries))])
        assert summary["failed"]["n"] == 2
        assert set(summary["state_probes"]) == {"expect_disabled"}
        assert summary["state_probes"]["expect_disabled"]["measured"] == 1
    finally:
        engine.stop()
