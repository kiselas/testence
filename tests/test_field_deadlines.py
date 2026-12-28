"""A successful readiness check must describe the reply delivered in time."""

from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest
from playwright.sync_api import Error, Locator
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.engine import Target, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.timing_waits import WaitOutcomes, summarize_operations, wait_row

FIELD = Target("css", "input")
ROWS = Target("css", "li")
VIEW = [{"css": "input", "value": "seed"}]


@pytest.fixture
def rig(monkeypatch):
    engine = PlaywrightCdpEngine(timeout_ms=500)
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now))
    locate = Mock()
    monkeypatch.setattr(engine, "_locate", locate)
    scope = Mock()
    monkeypatch.setattr(engine, "_require_js_scope", scope)
    expect = Mock()
    monkeypatch.setattr(playwright_cdp, "pw_expect", expect)
    return engine, clock, locate.return_value, scope.return_value, expect


def report(engine):
    (entry,) = engine.wait_ledger()
    waits = WaitOutcomes()
    waits.observe(dict(by_op=summarize_operations([entry]), ops=1, waited_ms=entry["ms"]))
    result = wait_row([waits], complete=True)
    assert result and entry["op"] in result["by_op"]
    return result


@pytest.mark.parametrize("value", ["0", " ", "private-value"])
def test_ready_input_is_one_strict_read(rig, value):
    engine, _, locator, _, expect = rig
    locator.input_value.side_effect = [value]
    assert engine.wait_for_value(FIELD) == value
    locator.input_value.assert_called_once_with(timeout=500)
    expect.assert_not_called()
    assert "private-value" not in repr(engine.wait_ledger())
    assert report(engine)["deadlines"]["wait_for_value"]["remaining_ms"] == 500


@pytest.mark.parametrize("final", ["", "ready"])
def test_wake_rechecks_the_current_field_with_only_the_remainder(rig, final):
    engine, clock, locator, _, expect = rig

    def read(*, timeout):
        if timeout == 500:
            clock.now = 0.125
            return ""
        return final

    locator.input_value.side_effect = read
    wake = expect.return_value.not_to_have_value
    wake.side_effect = lambda *a, **kw: setattr(clock, "now", 0.375)
    if final:
        assert engine.wait_for_value(FIELD) == final
        assert report(engine)["deadlines"]["wait_for_value"]["remaining_ms"] == 125
    else:
        with pytest.raises(AssertionError, match="empty"):
            engine.wait_for_value(FIELD)
        assert "deadlines" not in report(engine)
    expect.assert_called_once_with(locator)
    wake.assert_called_once_with("", timeout=375)
    assert locator.input_value.call_args_list == [call(timeout=500), call(timeout=125)]


def test_exhausted_budget_never_starts_an_unbounded_read(rig):
    engine, clock, locator, _, expect = rig
    locator.input_value.return_value = ""
    expect.return_value.not_to_have_value.side_effect = lambda *a, **kw: setattr(clock, "now", 0.25)
    with pytest.raises(AssertionError, match="250 ms"):
        engine.wait_for_value(FIELD, timeout_ms=250)
    locator.input_value.assert_called_once_with(timeout=250)
    assert report(engine)["failed"]["n"] == 1


@pytest.mark.parametrize("error", [PlaywrightTimeout("missing"), Error("page closed")])
def test_input_failure_never_falls_through_to_an_expectation(rig, error):
    engine, _, locator, _, expect = rig
    locator.input_value.side_effect = error
    with pytest.raises(AssertionError if isinstance(error, PlaywrightTimeout) else Error):
        engine.wait_for_value(FIELD)
    expect.assert_not_called()
    assert report(engine)["failed"]["n"] == 1


@pytest.mark.parametrize("op", ["wait_for_value", "wait_for_view", "wait_for_content"])
@pytest.mark.parametrize("seconds", [0.25, 0.251])
def test_confirmation_boundary_excludes_handle_cleanup(rig, op, seconds):
    engine, clock, locator, scope, _ = rig
    handle = Mock()
    handle.dispose.side_effect = lambda: setattr(clock, "now", 2)
    rows = locator.filter.return_value

    def reply(*args, **kwargs):
        clock.now = seconds
        return {"wait_for_value": "seed", "wait_for_view": handle, "wait_for_content": 2}[op]

    locator.input_value.side_effect = reply
    scope.wait_for_function.side_effect = reply
    rows.count.side_effect = reply
    target = {"wait_for_value": FIELD, "wait_for_view": VIEW, "wait_for_content": ROWS}[op]
    check = getattr(engine, op)
    if seconds > 0.25:
        with pytest.raises(PlaywrightTimeout if op == "wait_for_content" else AssertionError):
            check(target, timeout_ms=250)
        result = report(engine)
        assert result["failed"]["n"] == 1 and "deadlines" not in result
    else:
        check(target, timeout_ms=250)
        margin = report(engine)["deadlines"][op]
        assert margin["near"] == 1 and margin["remaining_ms"] == 0
    if op == "wait_for_view":
        handle.dispose.assert_called_once_with()
        assert scope.wait_for_function.call_args.kwargs["timeout"] == 250


@pytest.mark.parametrize("minimum,count", [(0, 0), (1, 0), (2, 1)])
def test_content_shrink_after_visibility_is_a_failure(rig, minimum, count):
    engine, _, locator, _, _ = rig
    rows = locator.filter.return_value
    rows.count.return_value = count
    with pytest.raises(AssertionError, match="elements with text"):
        engine.wait_for_content(ROWS, minimum)
    rows.nth.assert_called_once_with(max(0, minimum - 1))
    rows.nth.return_value.wait_for.assert_called_once_with(state="visible", timeout=500)
    rows.count.assert_called_once_with()
    assert report(engine)["failed"]["n"] == 1


def test_content_never_starts_count_after_timeout(rig):
    engine, clock, locator, _, _ = rig
    rows = locator.filter.return_value
    rows.nth.return_value.wait_for.side_effect = lambda **kw: setattr(clock, "now", 0.5)
    with pytest.raises(PlaywrightTimeout, match="content count"):
        engine.wait_for_content(ROWS)
    rows.count.assert_not_called()


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=3000)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


def test_live_duplicate_requires_explicit_choice(browser):
    browser.native_page().set_content('<input value="first"><input value="second">')
    with pytest.raises(Error, match="strict mode violation"):
        browser.wait_for_value(FIELD)
    assert browser.wait_for_value(Target("css", "input", nth=1)) == "second"


@pytest.mark.parametrize("reset", [False, True])
def test_live_input_changes_between_wake_and_read(browser, monkeypatch, reset):
    page = browser.native_page()
    page.set_content("<input>")
    original = Locator.input_value
    reads: list[str] = []

    def intercept(locator, *, timeout):
        if reads and reset:
            page.set_content("<input>")
        value = original(locator, timeout=timeout)
        reads.append(value)
        if len(reads) == 1:
            page.locator("input").fill("seed")
        return value

    monkeypatch.setattr(Locator, "input_value", intercept)
    if reset:
        with pytest.raises(AssertionError, match="empty"):
            browser.wait_for_value(FIELD)
    else:
        assert browser.wait_for_value(FIELD) == "seed"
    assert reads == ["", "" if reset else "seed"]


def test_live_content_excludes_skeletons_and_rejects_lost_row(browser, monkeypatch):
    page = browser.native_page()
    page.set_content("<ul><li>one</li><li> </li><li>two</li></ul>")
    assert browser.wait_for_content(ROWS, 2) == 2
    original = Locator.count

    def shrink(locator):
        page.locator("li").last.evaluate("row => row.remove()")
        return original(locator)

    monkeypatch.setattr(Locator, "count", shrink)
    with pytest.raises(AssertionError, match="read 1"):
        browser.wait_for_content(ROWS, 2)
