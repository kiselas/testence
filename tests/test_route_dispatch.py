"""Protocol boundaries of a single in-page navigation attempt."""

from unittest.mock import Mock

import pytest

from testence.engine import playwright_cdp, secondary_waits
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.timing_navigation import summarize_probes

BASE = "https://app.test/admin"


def mounted(monkeypatch, result):
    engine = PlaywrightCdpEngine(base_url=BASE)
    engine.defer_render_probe = True
    page = Mock(url=BASE + "/first")
    page.evaluate.return_value = result
    monkeypatch.setattr(engine, "_page", page)
    return engine, page


@pytest.mark.parametrize("result", ["unmounted", "mutation", "fallback"])
def test_open_uses_one_evaluation_and_keeps_fallback_separate(monkeypatch, result):
    engine, page = mounted(monkeypatch, result)
    route = "/invoice?view=local#detail"
    expected = "navigate" if result == "mutation" else "goto"
    assert engine.open(route) == expected
    page.evaluate.assert_called_once_with(playwright_cdp._PUSH_ROUTE_JS, [BASE + route, 500])
    if expected == "goto":
        page.goto.assert_called_once_with(BASE + route, wait_until="domcontentloaded")
    else:
        page.goto.assert_not_called()
    waits = engine.wait_ledger()
    assert len(waits) == 1 + int(expected == "goto")
    if result == "unmounted":
        assert waits[0]["op"] == "open(unmounted)"
        assert summarize_probes(waits) == {}
        assert secondary_waits.summary(waits[0])["op"] == "open(unmounted)"
    else:
        assert waits[0]["op"] == "open(navigate)"
        assert summarize_probes(waits) == {result: {"n": 1, "ms": waits[0]["ms"]}}


@pytest.mark.parametrize("result", [None, False, True, 1, [], {}, "unknown"])
def test_unknown_observation_cannot_prove_or_repeat_the_navigation(monkeypatch, result):
    engine, page = mounted(monkeypatch, result)
    with pytest.raises(RuntimeError, match="invalid router observation"):
        engine.open("/next")
    page.evaluate.assert_called_once()
    page.goto.assert_not_called()
    assert summarize_probes(engine.wait_ledger())["error"]["n"] == 1


def test_transport_failure_may_have_dispatched_already(monkeypatch):
    engine, page = mounted(monkeypatch, None)
    page.evaluate.side_effect = RuntimeError("context gone")
    with pytest.raises(RuntimeError, match="context gone"):
        engine.open("/next")
    page.evaluate.assert_called_once()
    page.goto.assert_not_called()
    assert summarize_probes(engine.wait_ledger())["error"]["n"] == 1


@pytest.mark.parametrize("operation", ["open", "navigate"])
@pytest.mark.parametrize(
    "route",
    ["/../x", "/%2E./x", "/%2e%2E/x", "/..\\x", BASE + "s/list", "https://other.test/admin/next"],
)
def test_destination_outside_application_uses_document(monkeypatch, operation, route):
    engine, page = mounted(monkeypatch, "mutation")
    if operation == "open":
        assert engine.open(route) == "goto"
    else:
        assert engine.navigate(route) is False
    page.evaluate.assert_not_called()
    full = route if route.startswith("https:") else BASE + route
    page.goto.assert_called_once_with(full, wait_until="domcontentloaded")


@pytest.mark.parametrize("operation", ["open", "navigate"])
def test_deferred_render_can_finish_on_a_different_origin(monkeypatch, operation):
    engine, page = mounted(monkeypatch, "mutation")
    engine._render_due = True
    page.wait_for_function.side_effect = lambda *a, **k: setattr(page, "url", "https://else.test/")
    if operation == "open":
        assert engine.open("/next") == "goto"
    else:
        assert engine.navigate("/next") is False
    page.wait_for_function.assert_called_once()
    page.evaluate.assert_not_called()
    page.goto.assert_called_once_with(BASE + "/next", wait_until="domcontentloaded")


def test_hard_navigation_never_pushes_history(monkeypatch):
    engine, page = mounted(monkeypatch, "mutation")
    assert engine.navigate("/next", hard=True) is False
    page.goto.assert_called_once_with(BASE + "/next", wait_until="domcontentloaded")
    page.evaluate.assert_not_called()
