"""Condition synchronization and WebSocket block contracts."""

from unittest.mock import MagicMock

import pytest

from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Capability, Target, UnsupportedCapability
from testence.engine.conditions import validate_wait, wait_for
from testence.evidence import EvidenceWriter

from .kit_stand import open_stand, stand, stand_engine  # noqa: F401


@pytest.mark.parametrize("timeout", [0, -1, 30001, True, 1.5, None])
def test_invalid_timeout(timeout):
    with pytest.raises(ValueError):
        validate_wait(timeout_ms=timeout)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"state": "unknown"},
        {"state": "text"},
        {"state": "count"},
        {"state": "visible", "text": "x"},
        {"state": "hidden", "count": 0},
        {"state": "text", "text": "x", "count": 0},
        {"state": "count", "count": True},
        {"state": "count", "count": -1},
        {"state": "count", "count": 1.5},
    ],
)
def test_invalid_condition_combinations(kwargs):
    with pytest.raises(ValueError):
        validate_wait(**kwargs)


@pytest.mark.parametrize(
    ("kwargs", "method", "args", "extra"),
    [
        ({"state": "visible"}, "expect_visible", (), {}),
        ({"state": "hidden"}, "expect_hidden", (), {}),
        ({"state": "enabled"}, "expect_enabled", (), {"enabled": True}),
        ({"state": "disabled"}, "expect_enabled", (), {"enabled": False}),
        ({"state": "text", "text": ""}, "expect_text", ("",), {"exact": True}),
        ({"state": "count", "count": 0}, "expect_count", (0,), {}),
    ],
)
def test_condition_delegates_exactly(kwargs, method, args, extra):
    engine = MagicMock()
    target = Target("css", "#item")
    wait_for(engine, target, timeout_ms=123, **kwargs)
    getattr(engine, method).assert_called_once_with(target, *args, timeout_ms=123, **extra)


def actions(tmp_path):
    engine = MagicMock()
    engine.capabilities.return_value = {Capability.WEBSOCKET.value}
    engine.render_probe_due.return_value = False
    engine.element_fingerprint.return_value = None
    engine.wait_for_ws.return_value = {}
    engine.ws_mark.return_value = 7
    return Actions(engine, EvidenceWriter(tmp_path / "evidence"), "wait-test")


def test_ws_marks_before_action_and_waits_after(tmp_path):
    ex = actions(tmp_path)
    with ex.expect_ws(
        "secret", path="/private", fields={"id": 4}, event="changed", namespace="/chat"
    ):
        ex.engine.action()
    matcher = ex.engine.wait_for_ws.call_args.args[0]
    assert matcher.payload_contains == "secret"
    assert matcher.path == "/private"
    assert matcher.fields == {"id": 4}
    assert matcher.event == "changed"
    assert matcher.namespace == "/chat"
    assert ex.engine.wait_for_ws.call_args.kwargs == {"since": 7, "timeout_ms": 3000}
    calls = [call[0] for call in ex.engine.mock_calls]
    assert calls.index("ws_mark") < calls.index("action") < calls.index("wait_for_ws")


def test_ws_timeout_is_not_softened_and_does_not_expose_filter(tmp_path):
    ex = actions(tmp_path)
    ex.engine.wait_for_ws.return_value = None
    with pytest.raises(StepFailed) as err:
        with ex.soft("checks"):
            with ex.expect_ws("secret", path="/private"):
                pass
    assert "secret" not in str(err.value)
    assert "/private" not in str(err.value)


def test_ws_validates_before_action_and_requires_capability(tmp_path):
    ex = actions(tmp_path)
    with pytest.raises(ValueError):
        with ex.expect_ws("message", timeout_ms=True):
            pytest.fail("must not execute")
    ex.engine.capabilities.return_value = set()
    with pytest.raises(UnsupportedCapability):
        with ex.expect_ws("message"):
            pytest.fail("must not execute")
    ex.engine.ws_mark.assert_not_called()


@pytest.mark.parametrize("kind", ["request", "response", "ws"])
def test_network_timeout_counts_driver_overhead(monkeypatch, kind):
    from types import SimpleNamespace

    from testence.engine import playwright_cdp

    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0)
    elapsed = 0.0
    waits = []

    def poll(ms):
        nonlocal elapsed
        waits.append(ms)
        elapsed += ms + 7

    page = SimpleNamespace(wait_for_timeout=poll)
    monkeypatch.setattr(engine, "_require_page", lambda: page)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: elapsed / 1000))
    assert not getattr(engine, f"wait_for_{kind}")("/missing", timeout_ms=40)
    assert waits == pytest.approx([10, 10, 6])
    assert elapsed == pytest.approx(47)


def test_wait_live_conditions(stand_engine, tmp_path):  # noqa: F811
    ex = open_stand(stand_engine, tmp_path)
    ex.engine.evaluate("""() => {
      document.body.innerHTML = '<button id="item" disabled></button>';
      setTimeout(() => { const e = document.querySelector('#item');
        e.disabled = false; e.textContent = 'ready'; }, 100);
    }""")
    target = Target("css", "#item")
    ex.wait_for(target, state="visible")
    ex.wait_for(target, state="enabled")
    ex.wait_for(target, state="text", text="ready")
    ex.wait_for(target, state="count", count=1)
    ex.wait_for(Target("css", "#missing"), state="hidden")
    with pytest.raises(StepFailed):
        ex.wait_for(target, state="text", text="ead", timeout_ms=100)


def test_expect_ws_live(stand_engine, tmp_path):  # noqa: F811
    from .ws_app import WsApp

    with WsApp() as app:
        ex = open_stand(stand_engine, tmp_path)
        ex.goto(app.base_url + "/raw")
        app.wait_for_clients(1)
        with ex.expect_ws(path="/raw-ws", fields={"type": "updated", "id": 4}):
            app.push('{"type":"updated","id":40}')
            app.push('{"type":"updated","id":4}')
