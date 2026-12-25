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
    if delay_ms == 250:
        assert engine._waits[0]["confirmation"] == (250, 0)
    else:
        assert "confirmation" not in engine._waits[0]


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


@pytest.mark.parametrize("budget,trace", [(250, False), (1000, False), (1000, True)])
@pytest.mark.parametrize("overrun", [0, 1])
def test_visible_counts_delivery_time(monkeypatch, budget, trace, overrun):
    engine = PlaywrightCdpEngine(timeout_ms=budget)
    engine._tracing = trace
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now))
    locator = Mock()
    monkeypatch.setattr(engine, "_locate", lambda _: locator)

    def reply(*, state, timeout):
        assert state == "visible" and 0 < timeout <= budget
        if timeout < budget and not clock.now:
            clock.now = timeout / 1000
            raise PlaywrightTimeout("pending")
        clock.now = (budget + overrun) / 1000

    locator.wait_for.side_effect = reply
    if overrun:
        with pytest.raises(AssertionError, match=f"expect_visible .*within {budget} ms") as exc:
            engine.expect_visible(FIELD)
        assert isinstance(exc.value.__cause__, PlaywrightTimeout)
    else:
        engine.expect_visible(FIELD)
    assert locator.wait_for.call_count == (1 if trace or budget < 500 else 2)
    assert len(engine._waits) == 1 and engine._waits[0]["ok"] is (not overrun)


@pytest.mark.parametrize("lookup_ms", [125, 250, 300])
def test_visible_deducts_lookup_without_sending_zero_timeout(monkeypatch, lookup_ms):
    engine = PlaywrightCdpEngine(timeout_ms=250)
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now))
    locator = Mock()

    def locate(target):
        clock.now = lookup_ms / 1000
        return locator

    monkeypatch.setattr(engine, "_locate", locate)
    if lookup_ms >= 250:
        with pytest.raises(AssertionError, match="visible") as exc:
            engine.expect_visible(FIELD)
        assert isinstance(exc.value.__cause__, PlaywrightTimeout)
        locator.wait_for.assert_not_called()
    else:
        engine.expect_visible(FIELD)
        locator.wait_for.assert_called_once_with(state="visible", timeout=125)
    assert len(engine._waits) == 1 and engine._waits[0]["ok"] is (lookup_ms < 250)


@pytest.mark.parametrize("detail", ["strict mode violation", "page closed"])
def test_visible_never_retries_or_rewrites_a_late_driver_error(monkeypatch, detail):
    engine = PlaywrightCdpEngine(timeout_ms=1000)
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now))
    locator = Mock()
    monkeypatch.setattr(engine, "_locate", lambda _: locator)

    def fail(*, state, timeout):
        if not clock.now:
            clock.now = timeout / 1000
            raise PlaywrightTimeout("pending")
        clock.now = 1.1
        raise Error(detail)

    locator.wait_for.side_effect = fail
    with pytest.raises(Error, match=detail):
        engine.expect_visible(FIELD)
    assert locator.wait_for.call_count == 2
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
