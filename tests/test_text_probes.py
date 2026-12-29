"""Report intermediate text timeouts without changing the observation or UI evidence."""

import json
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence import pytest_plugin, timing
from testence.engine import Target, playwright_cdp, secondary_waits
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.timing_aggregate import load_aggregate
from testence.timing_waits import render_waits, wait_row
from tests.test_text_wait_budget import Probe
from tests.test_visibility_probes import complete_wait_row, observed, payload


def combined(monkeypatch, ready, overhead=4) -> Probe:
    p = Probe(monkeypatch, ready=ready, overhead=overhead)
    monkeypatch.setattr(
        playwright_cdp, "text_collection", lambda scope, target, locator, text, exact: locator
    )
    return p


@pytest.mark.parametrize(
    "ready,trace,budget,calls,prefix",
    [
        (0, False, 1000, [15], (0, 0, 0)),
        (30, False, 1000, [15, 85], (1, 15, 19000)),
        (190, False, 1000, [15, 85, 100], (2, 100, 108000)),
        (230, False, 1000, [15, 85, 100, 100], (3, 200, 212000)),
        (380, False, 1000, [15, 85, 100, 100, 250], (4, 300, 316000)),
        (1990, False, 10000, [15, 85, 100, 100] + [250] * 6 + [2450], (10, 1800, 1840000)),
        (100, True, 1000, [1000], (0, 0, 0)),
        (120, False, 250, [250], (0, 0, 0)),
    ],
)
def test_one_confirmed_wait_counts_only_elapsed_prefix(
    monkeypatch, ready, trace, budget, calls, prefix
):
    p = combined(monkeypatch, ready)
    p.engine._tracing = trace
    p.check(budget)
    assert p.budgets == calls and not p.confirmations
    (entry,) = p.engine.wait_ledger()
    assert entry["text_probes"] == prefix and entry["ms"] == ready
    assert secondary_waits.summary(entry)["text_probes"] == prefix
    row = complete_wait_row([observed(payload(entry))])
    assert row["ok"] == dict(n=1, ms=ready) and row["failed"]["n"] == 0
    assert row["text_probes"] == dict(
        measured=1,
        unmeasured=0,
        repeated=int(len(calls) > 1),
        calls=len(calls),
        timeouts=len(calls) - 1,
        requested_ms=sum(calls[:-1]),
        elapsed_ms=prefix[2] / 1000,
    )
    assert ("expect_text repeated reads" in " ".join(render_waits(row))) == (len(calls) > 1)


@pytest.mark.parametrize("fixed,head", [(False, (100,)), (True, (15, 85)), (True, (100,))])
def test_instrumentation_accepts_supported_schedules(monkeypatch, fixed, head):
    p = combined(monkeypatch, 10100, 0)
    monkeypatch.setattr(playwright_cdp, "has_fixed_visibility_backoff", lambda locator: fixed)
    monkeypatch.setattr(playwright_cdp, "_EARLY_TEXT_WINDOWS", head)
    p.check(14000)
    windows = list(head) + [100] * 2 + [250] * 6 + ([375] * 21 if fixed else [2450] * 3)
    assert p.budgets[:-1] == windows
    (entry,) = p.engine.wait_ledger()
    assert secondary_waits.summary(entry)["text_probes"] == (
        len(windows),
        sum(windows),
        sum(windows) * 1000,
    )


@pytest.mark.parametrize("row", [False, True])
@pytest.mark.parametrize("fixed", [False, True])
def test_first_document_and_row_probes_survive_aggregation(monkeypatch, row, fixed):
    from testence.timing_visibility import sample

    p = combined(monkeypatch, 10100, 0)
    monkeypatch.setattr(playwright_cdp, "has_fixed_visibility_backoff", lambda _: fixed)
    probes = p.engine._wait_for_visibility(p, 14000, text=True, row_text=row, first_text=not row)
    head = [99, 240, 245] if row else [99, 99, 102, 250]
    windows = head + [250] * 5 + ([375] * 21 if fixed else [2450] * 3)
    assert p.budgets[:-1] == windows
    entry = dict(op="expect_text", ok=True, ms=10100.0, text_probes=probes)
    assert secondary_waits.summary(entry)["text_probes"] == probes
    assert probes == (len(windows), sum(windows), sum(windows) * 1000)
    invalid = dict(entry, text_probes=(len(windows), sum(windows) - 1, probes[2]))
    assert sample(invalid, key="text_probes") is None
    for repeats in (1, 2, 3):
        event = payload(*([entry] * repeats))
        result = complete_wait_row([observed(event)])["text_probes"]
        assert result["requested_ms"] == repeats * sum(windows)
        assert result["calls"] == repeats * (len(windows) + 1)


def test_separate_candidate_and_layout_are_unmeasured(monkeypatch):
    p = Probe(monkeypatch, ready=70)
    p.check()
    assert p.budgets == [15, 85] and len(p.confirmations) == 1
    (entry,) = p.engine.wait_ledger()
    assert "text_probes" not in entry and "confirmation" in entry
    assert "text_probes" not in complete_wait_row([observed(payload(entry))])


@pytest.mark.parametrize("reason", ["deadline", "late", "strict", "rewrite"])
def test_failed_operation_never_contributes_a_sample(monkeypatch, reason):
    p = combined(monkeypatch, 50)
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
                p.now = 16
                raise PlaywrightTimeout("pending")
            if reason == "strict":
                raise Error("strict mode violation")
            p.now = 1001

        monkeypatch.setattr(p, "wait_for", reply)
    with pytest.raises(Error if reason in {"rewrite", "strict"} else AssertionError):
        p.check()
    if reason != "deadline":
        assert p.budgets == [15, 85]
    (entry,) = p.engine.wait_ledger()
    assert not entry["ok"] and "text_probes" not in entry
    row = complete_wait_row([observed(payload(entry))])
    assert row["failed"]["n"] == 1 and "text_probes" not in row


def test_aggregate_and_per_test_keep_coverage_without_labels(monkeypatch, tmp_path):
    monkeypatch.setattr(pytest_plugin, "_RUN_WAITS", [])
    p = combined(monkeypatch, 190)
    p.check()
    (first,) = p.engine.wait_ledger()
    old = dict(op="expect_text", detail="private", ok=True, ms=8.0)
    slow = dict(op="goto", detail="private", ok=True, ms=500.0)
    other = secondary_waits.summary(first)
    quick = dict(old, text_probes=(0, 0, 0))
    with EvidenceWriter(tmp_path, run_id="text-probes", worker="") as writer:
        writer.emit("run.start")
        for label, ledger in (
            ("primary", [slow] * 6 + [first, quick]),
            ("secondary", [other, old]),
        ):
            writer.emit("test.start", test=label)
            pytest_plugin._emit_waits(writer, label, ledger, time.perf_counter())
            writer.emit("test.end", test=label, status="passed", duration_ms=4500)
        writer.emit("run.end", duration_ms=9000)
    full = timing.load(writer.run_dir)
    result = full["wait_outcomes"]
    assert result == load_aggregate(writer.run_dir)["wait_outcomes"]
    assert "private" not in json.dumps(result)
    assert result["text_probes"] == dict(
        measured=3,
        unmeasured=1,
        repeated=2,
        calls=7,
        timeouts=4,
        requested_ms=200,
        elapsed_ms=216.0,
    )
    assert result["by_op"]["expect_text"]["ok"] == dict(n=4, ms=396.0)
    assert "4 probe timeouts took 216.000 ms" in timing.render(full)
    assert all(t["wait_outcomes"]["text_probes"]["repeated"] == 1 for t in full["by_test"])


@pytest.mark.parametrize(
    "key,value",
    [
        ("measured", True),
        ("measured", 2),
        ("repeated", 0),
        ("repeated", -1),
        ("timeouts", 32),
        ("timeouts", 1.0),
        ("timeouts", 0),
        ("requested_ms", 85),
        ("requested_ms", 16),
        ("elapsed_us", 0),
        ("elapsed_us", 31000),
        ("elapsed_us", "private"),
        ("label", "private"),
    ],
)
def test_bad_text_group_does_not_affect_visibility_or_totals(monkeypatch, key, value):
    p = combined(monkeypatch, 30)
    p.check()
    (entry,) = p.engine.wait_ledger()
    visible = dict(op="expect_visible", ok=True, ms=120.0, visibility_probes=(1, 100, 100000))
    event = payload(entry, visible)
    good = observed(event)
    event["by_op"]["expect_text"]["text_probes"][key] = value
    bad = observed(event)
    for pair in ([good, bad], [bad, good]):
        row = complete_wait_row(pair)
        assert "text_probes" not in row and "private" not in json.dumps(row)
        assert row["visibility_probes"]["calls"] == 4 and "deadlines" in row
        assert row["ok"] == dict(n=4, ms=300.0)
    assert complete_wait_row([good])["text_probes"]["calls"] == 2
    assert wait_row([good], complete=False) is None


@pytest.mark.parametrize(
    "changes",
    [
        dict(op="expect_visible"),
        dict(ok=1),
        dict(ok=False),
        dict(text_probes=(True, 15, 19000)),
        dict(text_probes=(0, 0, 1)),
        dict(text_probes=(2, 15, 19000)),
        dict(text_probes=(1, 15, "private")),
    ],
)
def test_secondary_only_forwards_valid_text_samples(changes):
    entry = dict(op="expect_text", ms=22.0, ok=True, text_probes=(1, 15, 19000))
    entry.update(changes)
    assert "text_probes" not in secondary_waits.summary(entry)
    assert "text_probes" not in complete_wait_row([observed(payload(entry))])


@pytest.mark.parametrize(
    "second",
    [(1, 15, 16000), (1, 99, 99000), (1, 100, 101000), (2, 100, 103000), (2, 200, 202000)],
)
def test_mixed_schedules_use_only_successful_time(monkeypatch, second):
    p = combined(monkeypatch, 30)
    p.check()
    (first,) = p.engine.wait_ledger()
    successful = dict(op="expect_text", ok=True, ms=220.0, text_probes=second)
    failed = dict(op="expect_text", ok=False, ms=5000.0)
    event = payload(first, successful, failed)
    result = complete_wait_row([observed(event)])
    assert result["text_probes"] == dict(
        measured=2,
        unmeasured=0,
        repeated=2,
        calls=3 + second[0],
        timeouts=1 + second[0],
        requested_ms=15 + second[1],
        elapsed_ms=19 + second[2] / 1000,
    )
    assert result["failed"] == dict(n=1, ms=5000.0)
    group = event["by_op"]["expect_text"]["text_probes"]
    group["elapsed_us"] = 260000
    assert "text_probes" not in complete_wait_row([observed(event)])
    group["elapsed_us"] = 200000
    group["requested_ms"] = 500
    assert "text_probes" not in complete_wait_row([observed(event)])


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.mark.parametrize("unique", [False, True])
@pytest.mark.parametrize("budget", [350, 1500])
def test_live_text_still_needs_rendered_result(browser, unique, budget):
    page = browser.native_page()
    page.set_content("<p><b hidden>Saved</b></p>")
    check = browser.expect_unique_text if unique else browser.expect_text
    target = Target("css", "p")
    with pytest.raises(AssertionError, match="expected text"):
        check(target, "Saved", timeout_ms=budget)
    assert "text_probes" not in browser.wait_ledger()[-1]
    page.locator("b").evaluate("el=>el.hidden=false")
    check(target, "Saved", timeout_ms=budget)
    entry = browser.wait_ledger()[-1]
    assert entry["ok"] and entry["op"] == "expect_text"
    assert secondary_waits.summary(entry)["text_probes"] == entry["text_probes"]
    if budget < 500:
        assert entry["text_probes"] == (0, 0, 0)
