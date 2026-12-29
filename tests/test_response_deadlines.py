"""Only an on-time response to the original click can open a persistence read."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from testence.dsl.steps import Actions
from testence.engine import NetRecord, NetworkCaptureError, playwright_cdp
from testence.oracle import RequestExpectation
from testence.persistence import PersistenceTracker, Rule
from testence.timing_waits import summarize_operations

BASE = "https://app.test"
PATH = "/api/widgets"


def write(status=None):
    return NetRecord("POST", BASE + PATH, status, 0, None)


@pytest.fixture
def tap(monkeypatch):
    clock = SimpleNamespace(ms=0)
    engine = playwright_cdp.PlaywrightCdpEngine()
    monkeypatch.setattr(
        engine, "_page", SimpleNamespace(wait_for_timeout=Mock(side_effect=AssertionError))
    )
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.ms / 1000))
    return engine, clock


def check_wait(engine, ok, ms):
    (wait,) = engine.wait_ledger()
    assert wait["ok"] is ok and wait["ms"] == ms
    part = summarize_operations([wait])["wait_for_response"]
    assert part["outcomes"] == {"ok" if ok else "failed": {"n": 1, "ms": ms}}


@pytest.mark.parametrize("delay", [4, 5, 6])
@pytest.mark.parametrize("when", ["buffered_filter", "arrival", "new", "filter_after_arrival"])
def test_deadline_includes_the_first_and_last_filter(tap, delay, when):
    engine, clock = tap
    engine._net.append(write(201))
    mark = engine.net_mark()
    target = write(201 if when == "buffered_filter" else None)
    if when != "new":
        engine._net.append(target)

    def advance(ms):
        assert ms == 5
        clock.ms = 3 if when == "filter_after_arrival" else delay
        if when == "new":
            engine._net.append(target)
        target.status = 201

    def match(entry):
        assert entry is target
        if entry.status and when in {"buffered_filter", "filter_after_arrival"}:
            clock.ms = delay
        return entry.status == 201

    engine._page.wait_for_timeout = Mock(side_effect=advance)
    predicate = match if "filter" in when else None
    result = engine.wait_for_response(PATH, since=mark, timeout_ms=5, predicate=predicate)
    assert result is (target if delay <= 5 else None)
    assert engine._page.wait_for_timeout.call_count == int(when != "buffered_filter")
    check_wait(engine, delay <= 5, delay)


def test_deferred_page_preparation_spends_the_same_budget(tap, monkeypatch):
    engine, clock = tap
    engine._net.append(write(201))
    engine._render_due = True
    monkeypatch.setattr(engine, "flush_render_probe", lambda: setattr(clock, "ms", 6))
    assert engine.wait_for_response(PATH, timeout_ms=5) is None
    engine._page.wait_for_timeout.assert_not_called()
    check_wait(engine, False, 6)


def test_expired_filter_cannot_invoke_the_next_candidate(tap):
    engine, clock = tap
    engine._net.extend([write(201), write(201)])

    def slow_miss(record):
        assert record is engine._net[0]
        clock.ms = 7
        return False

    assert engine.wait_for_response(PATH, timeout_ms=5, predicate=slow_miss) is None
    engine._page.wait_for_timeout.assert_not_called()
    check_wait(engine, False, 7)


def test_late_answer_with_a_gap_is_unknown(tap):
    engine, clock = tap

    def advance(ms):
        clock.ms = 7
        engine._net.append(write(201))
        engine._last_network_drop = 1

    engine._page.wait_for_timeout = advance
    with pytest.raises(NetworkCaptureError, match="lost requests"):
        engine.wait_for_response(PATH, timeout_ms=5)
    check_wait(engine, False, 7)


def test_addition_in_predicate_cannot_extend_the_current_scan(tap):
    engine, clock = tap
    first, target = write(), write(201)
    engine._net.append(first)
    seen: list[NetRecord] = []

    def eligible(record):
        if not seen:
            engine._net.append(target)
        seen.append(record)
        return record is target

    engine._page.wait_for_timeout = Mock(side_effect=lambda ms: setattr(clock, "ms", ms))
    assert engine.wait_for_response(PATH, timeout_ms=50, predicate=eligible) is target
    assert seen == [first, first, target]
    engine._page.wait_for_timeout.assert_called_once_with(10)
    check_wait(engine, True, 10)


def test_late_response_cannot_escape_through_the_action_block(tap):
    engine, clock = tap
    target = write()

    def advance(ms):
        target.status = 201
        clock.ms = 8

    engine._page.wait_for_timeout = Mock(side_effect=advance)
    action = Mock(side_effect=lambda: engine._net.append(target))
    with pytest.raises(AssertionError, match="sent but no response"):
        with Actions(engine, Mock(), "case").expect_request(
            RequestExpectation(PATH, "POST"), timeout_ms=5
        ) as sent:
            action()
    action.assert_called_once()
    engine._page.wait_for_timeout.assert_called_once()
    assert sent.record is None
    check_wait(engine, False, 8)


def begin(engine, mark, stop):
    writer = Mock()
    rule = Rule("visible", "button", "POST", PATH, PATH + "/7", "a" * 64)
    tracker = PersistenceTracker({"saved": rule}, BASE)
    tracker.clicked("s1", "button", mark, stop, engine=engine)
    guard = tracker.begin("saved", engine, writer, "case", pending_ms=5)
    assert guard is not None
    return guard, writer


@pytest.mark.parametrize("mark,stop", [(-1, 1), (False, 1), (0, True), (0, 0), (1, 0), (0, 2)])
def test_bad_click_window_never_publishes_a_write(tap, mark, stop):
    engine, _ = tap
    engine._net.append(write(201))
    guard, writer = begin(engine, mark, stop)
    assert guard.error
    writer.emit.assert_not_called()


@pytest.mark.parametrize(
    "change",
    [
        "none",
        "copy",
        "replaced",
        "moved",
        "gone",
        "method",
        "url",
        "duplicate",
        "mocked",
        "aborted",
        "float",
        "empty_failure",
        "unmarked",
        "shrink",
        "ok",
    ],
)
def test_pending_write_needs_the_same_confirmed_object_in_the_same_position(tap, change):
    engine, _ = tap
    target = write()
    noise = replace(write(200), method="GET")
    engine._net.extend([write(201), target, noise])

    def finish(*args, **kwargs):
        assert kwargs["predicate"](target)
        target.status = 201
        if change == "none":
            return None
        if change == "copy":
            return replace(target)
        if change == "replaced":
            engine._net[1] = replace(target)
        if change == "moved":
            engine._net[1:] = [noise, target]
        if change == "gone":
            engine._net.clear()
        if change == "method":
            target.method = "PATCH"
        if change == "url":
            target.url += "/other"
        if change == "duplicate":
            engine._net.append(replace(target))
        if change == "mocked":
            target.mocked = True
        if change == "aborted":
            target.failure = "aborted"
        if change == "float":
            setattr(target, "status", 201.0)
        if change == "empty_failure":
            target.failure = ""
        if change == "unmarked":
            setattr(target, "mocked", None)
        if change == "shrink":
            engine._net.pop()
        return target

    engine.wait_for_response = Mock(side_effect=finish)
    guard, writer = begin(engine, 1, 3)
    engine.wait_for_response.assert_called_once()
    assert bool(guard.error) == (change != "ok")
    assert writer.emit.call_count == int(change == "ok")


def test_actual_wait_timeout_cannot_be_rescued_by_a_late_status(tap):
    engine, clock = tap
    target = write()
    engine._net.append(target)

    def advance(ms):
        clock.ms = 6
        target.status = 201

    engine._page.wait_for_timeout = advance
    guard, writer = begin(engine, 0, 1)
    assert guard.error and target.status == 201
    writer.emit.assert_not_called()
    check_wait(engine, False, 6)
