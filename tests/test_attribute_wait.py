"""Fields and attributes must match on the intended element, within one budget."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.engine import Target, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine

FIELD = Target("testid", "field")


@pytest.fixture
def setup_wait(monkeypatch):
    engine = PlaywrightCdpEngine(timeout_ms=1000)
    locator = Mock()
    monkeypatch.setattr(engine, "_locate", Mock(return_value=locator))
    page = Mock()
    monkeypatch.setattr(engine, "_require_page", Mock(return_value=page))
    native = Mock()
    monkeypatch.setattr(playwright_cdp, "pw_expect", native)
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now))
    page.wait_for_timeout.side_effect = lambda ms: setattr(clock, "now", clock.now + ms / 1000)
    return engine, locator.get_attribute, native, clock


def test_attribute_absent_and_empty_are_distinct(setup_wait):
    engine, read, native, _ = setup_wait
    read.side_effect = [None, " ", ""]
    engine.expect_attribute(FIELD, "title", "")
    assert read.call_count == 3
    read.assert_called_with("title", timeout=100)
    native.assert_not_called()
    assert len(engine._waits) == 1 and engine._waits[0]["ok"]


@pytest.mark.parametrize("delay", [1.0, 1.001])
def test_attribute_includes_read_time(setup_wait, delay):
    engine, read, native, clock = setup_wait

    def busy(name, *, timeout):
        clock.now += delay
        return "done"

    read.side_effect = busy
    if delay == 1.0:
        engine.expect_attribute(FIELD, "title", "done")
    else:
        with pytest.raises(AssertionError, match="1000 ms"):
            engine.expect_attribute(FIELD, "title", "done")
    assert read.call_count == 1
    native.assert_not_called()


def test_attribute_charges_timeouts_to_one_budget(setup_wait):
    engine, read, native, clock = setup_wait

    def pending(name, *, timeout):
        assert 0 < timeout <= 100 and clock.now < 0.55
        clock.now += (timeout + 2) / 1000
        raise PlaywrightTimeout("pending")

    read.side_effect = pending
    with pytest.raises(AssertionError, match="550 ms"):
        engine.expect_attribute(FIELD, "title", "done", timeout_ms=550)
    assert 0.55 <= clock.now < 0.56
    native.assert_not_called()


def test_attribute_preserves_native_diagnostics_on_long_tail(setup_wait):
    engine, read, native, clock = setup_wait
    read.return_value = None
    tail = native.return_value.to_have_attribute
    tail.side_effect = AssertionError("still waiting")
    with pytest.raises(AssertionError, match="still waiting"):
        engine.expect_attribute(FIELD, "title", "done", timeout_ms=3000)
    assert 1.49 < clock.now < 1.51
    assert 1499 <= tail.call_args.kwargs["timeout"] <= 1501
    assert tail.call_count == 1 and not engine._waits[0]["ok"]


def test_attribute_trace_is_native_and_transport_failures_propagate(setup_wait):
    engine, read, native, _ = setup_wait
    engine._tracing = True
    engine.expect_attribute(FIELD, "title", "done")
    native.return_value.to_have_attribute.assert_called_once_with("title", "done", timeout=1000)
    read.assert_not_called()
    engine._tracing = False
    read.side_effect = Error("page closed")
    with pytest.raises(Error, match="page closed"):
        engine.expect_attribute(FIELD, "title", "done")
    assert not engine._waits[-1]["ok"]


def test_attribute_live_frame_strictness_and_late_attachment():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        engine.eval_js("""() => {
            document.body.innerHTML='<input data-testid="field" title="new"><iframe></iframe>'
        }""")
        with engine.frame(Target("css", "iframe")):
            with pytest.raises(AssertionError, match="expect_attribute"):
                engine.expect_attribute(FIELD, "title", "new", timeout_ms=550)
            engine.eval_js("""() => {
                setTimeout(()=>document.body.innerHTML='<input data-testid="field" title="new">',250)
            }""")
            engine.expect_attribute(FIELD, "title", "new", timeout_ms=1200)
            for wrong in ("NEW", "new ", ""):
                with pytest.raises(AssertionError, match="expect_attribute"):
                    engine.expect_attribute(FIELD, "title", wrong, timeout_ms=550)
            engine.eval_js("""() => {
                document.body.insertAdjacentHTML('beforeend','<input data-testid="field" title="new">')
            }""")
            with pytest.raises(AssertionError, match="strict mode violation"):
                engine.expect_attribute(FIELD, "title", "new", timeout_ms=1000)
    finally:
        engine.stop()


@pytest.mark.parametrize(
    ("method", "args", "reader", "values"),
    [
        ("expect_value", ("saved",), "input_value", ["Saved", " saved ", "saved"]),
        ("expect_checked", (True,), "is_checked", [False, False, True]),
        ("expect_checked", (False,), "is_checked", [True, True, False]),
    ],
)
def test_field_accepts_only_positive_timely_confirmation(setup_wait, method, args, reader, values):
    engine, _, native, clock = setup_wait
    read = getattr(engine._locate.return_value, reader)
    check = getattr(engine, method)
    read.side_effect = [PlaywrightTimeout("missing"), *values]
    check(FIELD, *args)
    assert read.call_count == 4 and len(engine._waits) == 1

    def late(*, timeout):
        clock.now += 1.01
        return values[-1]

    read.side_effect = late
    with pytest.raises(AssertionError, match="1000 ms"):
        check(FIELD, *args)
    assert read.call_count == 5 and not engine._waits[-1]["ok"]
    read.side_effect = Error("page closed\nCall log: strict mode violation: target")
    with pytest.raises(Error, match="page closed"):
        check(FIELD, *args)
    native.assert_not_called()


def test_live_field_errors_and_disabled_checkbox():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        engine.eval_js("""() => {
            document.body.innerHTML='<div data-testid="field"></div>'
        }""")
        for check, want in ((engine.expect_value, ""), (engine.expect_checked, False)):
            with pytest.raises(AssertionError, match="expect_"):
                check(FIELD, want, timeout_ms=550)
        engine.eval_js("""() => {
            document.body.innerHTML='<input type="checkbox" disabled checked data-testid="field">'
        }""")
        engine.expect_checked(FIELD, True, timeout_ms=550)
        with pytest.raises(AssertionError, match="expect_unchecked"):
            engine.expect_checked(FIELD, False, timeout_ms=550)
        engine.eval_js("""() => {
            document.querySelector("input").remove()
        }""")
        with pytest.raises(AssertionError, match="expect_unchecked"):
            engine.expect_checked(FIELD, False, timeout_ms=550)
        engine.eval_js("""() => {
            document.body.innerHTML='<label data-testid="field"><textarea>Exact</textarea></label>'
        }""")
        engine.expect_value(FIELD, "Exact", timeout_ms=550)
        with pytest.raises(AssertionError, match="expect_value"):
            engine.expect_value(FIELD, "exact", timeout_ms=550)
    finally:
        engine.stop()
