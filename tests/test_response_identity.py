"""One response wait, one ledger entry and one deadline including driver callbacks."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from testence.engine import NetRecord, playwright_cdp


@pytest.fixture
def tap(monkeypatch):
    engine = playwright_cdp.PlaywrightCdpEngine()
    clock = SimpleNamespace(ms=0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.ms / 1000))
    engine._page = SimpleNamespace(wait_for_timeout=Mock(side_effect=AssertionError))
    return engine, clock


def request(status=None):
    return NetRecord("POST", "http://127.0.0.1/save", status, 0, None)


@pytest.mark.parametrize("stage", ["prepare", "body", "filter", "arrival"])
@pytest.mark.parametrize("elapsed", [4, 5, 6])
def test_response_budget_covers_buffer_and_driver_turn(tap, stage, elapsed):
    engine, clock = tap
    engine._net.append(request(200))
    target = request(201 if stage in ("prepare", "filter") else None)
    if stage != "arrival":
        engine._net.append(target)

    def advance(delay):
        assert delay == 5
        clock.ms = elapsed
        if stage == "arrival":
            engine._net.append(target)
        target.status = 201

    def match(record):
        assert record is target
        if stage == "filter":
            clock.ms = elapsed
        return True

    if stage == "prepare":
        engine._render_due = True
        engine.flush_render_probe = lambda: setattr(clock, "ms", elapsed)
    engine._page.wait_for_timeout = Mock(side_effect=advance)
    result = engine.wait_for_response("/save", since=1, timeout_ms=5, predicate=match)
    assert result is (target if elapsed <= 5 else None)
    assert engine._page.wait_for_timeout.call_count == int(stage in ("body", "arrival"))
    (row,) = engine.wait_ledger()
    assert row["ok"] is (elapsed <= 5) and row["ms"] == elapsed


@pytest.mark.parametrize("fault", ["abort", "timeout", "late_miss", "reset"])
def test_failed_response_wait_has_one_measured_failure(tap, fault):
    engine, clock = tap
    target = request()
    engine._net.extend([target, request()])

    def match(record):
        if fault == "late_miss":
            assert record is target
            clock.ms = 9
            return False
        return record is target

    def advance(delay):
        assert delay == 8
        clock.ms = 8
        if fault == "abort":
            target.failure = "net::ERR_ABORTED"
        elif fault == "reset":
            engine.reset_taps()
            engine._net.append(request(201))

    engine._page.wait_for_timeout = advance
    result = engine.wait_for_response(
        "/save", timeout_ms=8, predicate=None if fault == "reset" else match
    )
    assert result is None
    (row,) = engine.wait_ledger()
    assert row["ok"] is False and row["ms"] == clock.ms
    assert ("aborted" in row["detail"]) == (fault == "abort")


@pytest.mark.parametrize("since", [-1, True, 2, 0.1])
def test_invalid_mark_cannot_consume_existing_response(tap, since):
    engine, _ = tap
    engine._net.append(request(201))
    with pytest.raises(ValueError, match="capture position"):
        engine.wait_for_response("/save", since=since, timeout_ms=1)


def test_late_status_does_not_skip_other_live_filters(tap):
    engine, clock = tap
    first, second = request(), request()
    engine._net.extend([first, second])
    visited = []

    def advance(delay):
        clock.ms += delay
        second.status = 201

    def match(record):
        visited.append((record is first, record.status))
        return record.status == 201

    engine._page.wait_for_timeout = advance
    assert engine.wait_for_response("/save", timeout_ms=25, predicate=match) is second
    assert visited == [(True, None), (False, None), (True, None), (False, 201)]
