"""An unavailable observation cannot establish presence or absence."""

from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import quote

import pytest

from testence.engine import Target, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine, PlaywrightTimeoutError
from testence.kits import _support
from tests.test_kits_support import _Ex


@pytest.fixture
def observation(monkeypatch):
    clock = SimpleNamespace(now=10.0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now))
    engine = PlaywrightCdpEngine(timeout_ms=1000)
    scope = Mock()
    scope.evaluate.return_value = ["document", False]
    engine._js_scope = scope
    return _Ex(engine), scope, clock


@pytest.mark.parametrize("arrived", [10.5, 11.0, 11.001])
def test_positive_uses_reply_before_disposal_and_never_rescues_a_late_result(observation, arrived):
    ex, scope, clock = observation
    handle = Mock()
    handle.dispose.side_effect = lambda: setattr(clock, "now", 12.0)

    def reply(expression, *, timeout):
        assert timeout == 1000
        clock.now = arrived
        return handle

    scope.wait_for_function.side_effect = reply
    if arrived <= 11:
        _support.wait_until(ex, "ready", "() => true")
    else:
        with pytest.raises(AssertionError, match="no timely confirmation"):
            _support.wait_until(ex, "ready", "() => true")
    handle.dispose.assert_called_once_with()
    scope.evaluate.assert_not_called()


def test_timeout_followed_by_a_true_diagnostic_read_still_fails(observation):
    ex, scope, _ = observation
    scope.wait_for_function.side_effect = PlaywrightTimeoutError("timeout")
    scope.evaluate.return_value = True
    with pytest.raises(AssertionError, match="no timely confirmation"):
        _support.wait_until(ex, "ready", "() => true", timeout_ms=35)
    scope.evaluate.assert_called_once_with("(() => true)()")


@pytest.mark.parametrize("negative", [False, True])
def test_transient_script_error_cannot_be_hidden_by_a_later_read(observation, negative):
    ex, scope, _ = observation
    scope.wait_for_function.side_effect = RuntimeError("destroyed")
    with pytest.raises(RuntimeError, match="destroyed"):
        if negative:
            _support.stays_false(ex, "nothing", "() => false", within_ms=50)
        else:
            _support.wait_until(ex, "ready", "() => true")
    assert scope.evaluate.call_count == int(negative)


def test_driver_timeout_is_not_observation_of_absence(observation):
    ex, scope, clock = observation

    def timeout(*args, **kwargs):
        clock.now = 12.0
        raise PlaywrightTimeoutError("renderer blocked")

    scope.wait_for_function.side_effect = timeout
    with pytest.raises(RuntimeError, match="did not complete"):
        _support.stays_false(ex, "nothing", "() => false", within_ms=1000)


@pytest.mark.parametrize(
    "result,elapsed,error",
    [
        ("held", 0.1, AssertionError),
        ("navigated", 1.0, RuntimeError),
        ("elapsed", 0.999, RuntimeError),
        ("unknown", 1.0, RuntimeError),
        ("elapsed", 1.0, None),
    ],
)
def test_negative_needs_a_full_window_in_the_same_document(observation, result, elapsed, error):
    ex, scope, clock = observation
    handle = scope.wait_for_function.return_value

    def observation_end(expression, origin):
        assert origin == "document"
        clock.now += elapsed
        return result

    handle.evaluate.side_effect = observation_end
    if error:
        with pytest.raises(error):
            _support.stays_false(ex, "nothing", "() => false", within_ms=1000)
    else:
        _support.stays_false(ex, "nothing", "() => false", within_ms=1000)
    handle.dispose.assert_called_once_with()
    scope.evaluate.assert_called_once()


def test_immediate_violation_never_waits_for_a_second_poll(observation):
    ex, scope, _ = observation
    scope.evaluate.return_value = ["document", True]
    with pytest.raises(AssertionError, match="condition held"):
        _support.stays_false(ex, "nothing", "() => true", within_ms=50)
    scope.wait_for_function.assert_not_called()


def test_time_spent_reading_initial_document_cannot_complete_window(observation):
    ex, scope, clock = observation

    def delayed_initial(expression):
        clock.now += 2
        return ["document", False]

    scope.evaluate.side_effect = delayed_initial
    handle = scope.wait_for_function.return_value
    handle.evaluate.return_value = "elapsed"
    with pytest.raises(RuntimeError, match="incomplete kit observation"):
        _support.stays_false(ex, "nothing", "() => false", within_ms=1000)
    handle.dispose.assert_called_once_with()


def test_general_readiness_probe_releases_its_handle_and_keeps_boolean_contract(observation):
    ex, scope, _ = observation
    assert ex.engine.wait_for_predicate_js("() => true", 100) is True
    scope.wait_for_function.return_value.dispose.assert_called_once_with()
    scope.wait_for_function.side_effect = RuntimeError("unavailable")
    assert ex.engine.wait_for_predicate_js("() => false", 100) is False


def test_active_frame_uses_live_list_and_frame_sampled_kit_observation():
    engine = PlaywrightCdpEngine(headed=False)
    try:
        engine.start()
        page = """<li>outside</li><iframe srcdoc="<ul><li>A</li><li>B</li></ul>"></iframe>"""
        engine.goto("data:text/html," + quote(page))
        with engine.frame(Target("css", "iframe")):
            target = Target("css", "li")
            assert engine.read_texts_at_least(target, 2) == ["A", "B"]
            ex = _Ex(engine)
            _support.wait_until(
                ex, "inside", "() => document.querySelector('li')?.innerText === 'A'"
            )
            _support.stays_false(
                ex, "no toast", "() => !!document.querySelector('aside')", within_ms=80
            )
            # A one-sample violation must survive even if the next read is false.
            engine.eval_js("window.samples = 0")
            with pytest.raises(AssertionError, match="condition held"):
                _support.stays_false(ex, "transient", "() => ++window.samples === 2", within_ms=300)
            assert engine.eval_js("window.samples") == 2
            assert engine.eval_js("++window.samples === 2") is False
    finally:
        engine.stop()
