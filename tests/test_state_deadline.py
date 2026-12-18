"""State assertions cannot use a native reply delivered after the deadline."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.engine import Target, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine

FIELD = Target("testid", "field")


@pytest.mark.parametrize(
    ("op", "native", "args", "kwargs"),
    [
        ("hidden", "to_be_hidden", (FIELD,), {}),
        ("value", "to_have_value", (FIELD, "saved"), {}),
        ("count", "to_have_count", (FIELD, 0), {}),
        ("checked", "to_be_checked", (FIELD,), {}),
        ("checked", "to_be_checked", (FIELD, False), {}),
        ("attribute", "to_have_attribute", (FIELD, "data-result", "saved"), {}),
        ("url", "to_have_url", (), {"contains": "/saved"}),
        ("url", "to_have_url", (), {"equals": "/saved"}),
        ("enabled", "to_be_enabled", (FIELD, False), {}),
    ],
)
@pytest.mark.parametrize("delay_ms", [250, 251])
def test_state_verdict_includes_driver_time(monkeypatch, op, native, args, kwargs, delay_ms):
    engine = PlaywrightCdpEngine(timeout_ms=3000)
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now))
    monkeypatch.setattr(engine, "_locate", Mock())
    monkeypatch.setattr(engine, "_require_page", Mock())
    expect = Mock()
    monkeypatch.setattr(playwright_cdp, "pw_expect", expect)

    def respond(*a, **kw):
        assert kw["timeout"] == 250
        clock.now += delay_ms / 1000

    call = getattr(expect.return_value, native)
    call.side_effect = respond
    check = getattr(engine, f"expect_{op}")
    if delay_ms > 250:
        with pytest.raises(AssertionError, match=r"expect_.*250 ms"):
            check(*args, **kwargs, timeout_ms=250)
    else:
        check(*args, **kwargs, timeout_ms=250)
    call.assert_called_once()
    assert len(engine._waits) == 1
    assert engine._waits[0]["ok"] is (delay_ms <= 250)


def test_late_driver_error_is_not_rewritten_as_a_timeout(monkeypatch):
    engine = PlaywrightCdpEngine(timeout_ms=250)
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now))
    monkeypatch.setattr(engine, "_locate", Mock())

    def disconnected(locator):
        clock.now += 1
        raise Error("page closed")

    monkeypatch.setattr(playwright_cdp, "pw_expect", disconnected)
    with pytest.raises(Error, match="page closed"):
        engine.expect_value(FIELD, "saved")
    assert len(engine._waits) == 1 and not engine._waits[0]["ok"]


def test_hidden_uses_one_budget_including_time_spent_in_driver(monkeypatch):
    engine = PlaywrightCdpEngine(timeout_ms=1000)
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now))
    budgets = []

    def wait_for(*, state, timeout):
        assert state == "hidden" and timeout > 0 and clock.now < 1
        budgets.append(timeout)
        clock.now += (timeout + 18) / 1000
        raise PlaywrightTimeout("still visible")

    locate = Mock(return_value=SimpleNamespace(wait_for=wait_for))
    monkeypatch.setattr(engine, "_locate", locate)
    with pytest.raises(AssertionError, match="expect_hidden.*within 1000 ms"):
        engine.expect_hidden(FIELD)
    locate.assert_called_once_with(FIELD)
    assert budgets[:-1] == [100, 100, 100, 250, 250] and budgets[-1] in (110, 111)
    assert len(engine._waits) == 1 and not engine._waits[0]["ok"]


def test_hidden_preserves_native_trace_and_propagates_transport_errors(monkeypatch):
    engine = PlaywrightCdpEngine()
    locator = Mock()
    monkeypatch.setattr(engine, "_locate", lambda t: locator)
    native = Mock()
    monkeypatch.setattr(playwright_cdp, "pw_expect", native)
    engine._tracing = True
    engine.expect_hidden(FIELD, timeout_ms=1000)
    native.return_value.to_be_hidden.assert_called_once_with(timeout=1000)
    locator.wait_for.assert_not_called()
    engine._tracing = False
    locator.wait_for.side_effect = Error("page closed")
    with pytest.raises(Error, match="page closed"):
        engine.expect_hidden(FIELD, timeout_ms=1000)
    locator.wait_for.assert_called_once_with(state="hidden", timeout=100)
    assert len(engine._waits) == 2 and not engine._waits[-1]["ok"]


def test_hidden_in_frame_requires_a_unique_match_and_accepts_removal():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        engine.eval_js("""() => {
            document.body.innerHTML='<input data-testid="field"><iframe></iframe>'
        }""")
        with engine.frame(Target("css", "iframe")):
            engine.expect_hidden(FIELD, timeout_ms=1000)
            engine.eval_js("""() => {
                document.body.innerHTML='<input data-testid="field"><input data-testid="field">'
            }""")
            with pytest.raises(AssertionError, match="strict mode violation"):
                engine.expect_hidden(FIELD, timeout_ms=1000)
            engine.eval_js("""() => {
                document.querySelector("input").remove()
            }""")
            with pytest.raises(AssertionError, match="expect_hidden"):
                engine.expect_hidden(FIELD, timeout_ms=550)
            engine.eval_js("""() => {
                setTimeout(()=>document.querySelector("input").remove(), 250)
            }""")
            engine.expect_hidden(FIELD, timeout_ms=3000)
        engine.expect_visible(FIELD, timeout_ms=1000)
    finally:
        engine.stop()
