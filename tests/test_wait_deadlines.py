"""Success close to a real engine deadline, independent of call and capture costs."""

import json
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from testence import pytest_plugin, timing
from testence.engine import Target, playwright_cdp, secondary_waits
from testence.evidence import EvidenceWriter
from testence.timing_aggregate import load_aggregate
from testence.timing_waits import WaitOutcomes, summarize_operations, wait_row

FIELD = Target("css", "#private-control")


def confirm(monkeypatch, seconds, *, limit=None, hidden=False):
    engine = playwright_cdp.PlaywrightCdpEngine(timeout_ms=1000)
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now))
    monkeypatch.setattr(engine, "_locate", Mock())

    def reply(*args, **kwargs):
        clock.now = seconds

    monkeypatch.setattr(engine, "_wait_for_visibility", reply)
    call = engine.expect_hidden if hidden else engine.expect_visible
    if seconds > (limit or 1000) / 1000:
        with pytest.raises(AssertionError, match="within"):
            call(FIELD, timeout_ms=limit)
    else:
        call(FIELD, timeout_ms=limit)
    (entry,) = engine.wait_ledger()
    return entry


def summarize(ledger):
    waits = WaitOutcomes()
    waits.observe(
        dict(
            by_op=summarize_operations(ledger),
            ops=len(ledger),
            waited_ms=round(sum(e["ms"] for e in ledger), 1),
        )
    )
    return wait_row([waits], complete=True)


@pytest.mark.parametrize("hidden", [True, False])
@pytest.mark.parametrize(
    "ms,limit,near",
    [(899.999, None, 0), (900, None, 1), (235, 250, 1), (250, 250, 1), (251, 250, None)],
)
def test_actual_limit_and_reply_boundary(monkeypatch, hidden, ms, limit, near):
    row = confirm(monkeypatch, ms / 1000, limit=limit, hidden=hidden)
    result = summarize([row])
    if near is None:
        assert result["failed"]["n"] == 1 and "deadlines" not in result
        return
    assert result["deadlines"][row["op"]] == dict(
        measured=1,
        near=near,
        timeout_ms=limit or 1000,
        remaining_ms=round((limit or 1000) - ms, 3),
        confirmation_ms=ms,
        unmeasured=0,
    )


def test_late_cleanup_does_not_change_success_margin(monkeypatch):
    engine = playwright_cdp.PlaywrightCdpEngine(timeout_ms=1000)
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now))
    monkeypatch.setattr(engine, "_locate", Mock())
    monkeypatch.setattr(engine, "_wait_for_visibility", lambda *a: setattr(clock, "now", 0.125))
    engine._response_rewrites = SimpleNamespace(check=lambda: setattr(clock, "now", 4))
    engine.expect_visible(FIELD)
    (entry,) = engine.wait_ledger()
    assert entry["ms"] == 4000
    data = summarize([entry])["deadlines"]["expect_visible"]
    assert data["near"] == 0 and data["remaining_ms"] == 875 and data["confirmation_ms"] == 125


def test_secondary_browser_and_legacy_mixture(monkeypatch):
    entry = secondary_waits.summary(confirm(monkeypatch, 0.96))
    assert "private" not in json.dumps(entry)
    old = dict(op="expect_visible", ms=1000, ok=True)
    data = summarize([old, entry, dict(old, ok=False)])["deadlines"]["expect_visible"]
    assert data == dict(
        measured=1, near=1, timeout_ms=1000, remaining_ms=40, confirmation_ms=960, unmeasured=1
    )
    assert "deadlines" not in summarize([old])


def test_run_aggregate_terminal_and_top_five(monkeypatch, tmp_path):
    monkeypatch.setattr(pytest_plugin, "_RUN_WAITS", [])
    cost = dict(op="click", ms=6000, ok=True)
    with EvidenceWriter(tmp_path, run_id="margin", worker="") as writer:
        writer.emit("run.start")
        for name, delay, limit in (("slow", 0.245, 250), ("close", 0.99, 1000)):
            writer.emit("test.start", test=name)
            entry = confirm(monkeypatch, delay, limit=limit)
            pytest_plugin._emit_waits(writer, name, [cost] * 6 + [entry], time.perf_counter())
            writer.emit("test.end", test=name, status="passed", duration_ms=38000)
        writer.emit("run.end", duration_ms=76000)
    report = timing.load(writer.run_dir)
    split = report["wait_outcomes"]
    assert split == load_aggregate(writer.run_dir)["wait_outcomes"]
    assert split["deadlines"]["expect_visible"] == dict(
        measured=2, near=2, timeout_ms=1000, remaining_ms=10, confirmation_ms=990, unmeasured=0
    )
    assert all(
        r["wait_outcomes"]["deadlines"]["expect_visible"]["near"] == 1 for r in report["by_test"]
    )
    assert "private" not in json.dumps(split)
    lines = []
    pytest_plugin.pytest_terminal_summary(SimpleNamespace(write_line=lines.append))
    for text in (
        timing.render(report),
        timing.render(timing.compare(report, report)),
        "\n".join(lines),
    ):
        assert "10.000 ms left of 1000 ms" in text
    ranked = [
        line.strip() for line in timing.render(report, top=1).splitlines() if "ms left" in line
    ]
    assert len(ranked) == 2 and ranked[1].startswith("close  expect_visible")


@pytest.mark.parametrize(
    "key,bad",
    [
        ("near", 2),
        ("near", True),
        ("near", 0),
        ("measured", -1),
        ("measured", 2),
        ("timeout_ms", 0),
        ("timeout_ms", "secret"),
        ("remaining_us", -1),
        ("remaining_us", 1.23),
        ("remaining_us", 2000000),
        ("remaining_us", 0),
    ],
)
def test_invalid_deadline_never_supplies_a_margin(monkeypatch, key, bad):
    groups = summarize_operations([confirm(monkeypatch, 0.95)])
    groups["expect_visible"]["deadlines"][key] = bad
    waits = WaitOutcomes()
    waits.observe(dict(by_op=groups, ops=1, waited_ms=950))
    result = wait_row([waits], complete=True)
    assert result is not None and "deadlines" not in result
    assert wait_row([waits], complete=False) is None


def test_untrusted_or_failed_measurement_cannot_claim_success(monkeypatch):
    row = confirm(monkeypatch, 0.94)
    for changed in (
        dict(row, op="private-operation"),
        dict(row, ok=1),
        dict(row, ok=False),
        dict(row, confirmation=(True, 1)),
        dict(row, confirmation=(1000, "private-value")),
    ):
        assert "confirmation" not in secondary_waits.summary(changed)
        assert "deadlines" not in summarize([changed])


def test_unknown_or_mixed_clock_does_not_leave_partial_report(monkeypatch):
    row = confirm(monkeypatch, 0.94)
    good, bad = WaitOutcomes(), WaitOutcomes()
    payload = dict(by_op=summarize_operations([row]), ops=1, waited_ms=940)
    good.observe(payload)
    payload["by_op"]["expect_visible"]["deadlines"]["detail"] = "private-control"
    bad.observe(payload)
    assert "deadlines" not in wait_row([good, bad], complete=True)
    assert "deadlines" not in wait_row([bad, good], complete=True)
    assert wait_row([good], complete=True)["deadlines"]["expect_visible"]["near"] == 1
