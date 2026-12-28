"""An earlier label must not cause a different value to be autosaved."""

import html
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from testence.dsl import Actions
from testence.engine import Target, playwright_wait
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

SLOT = Target("css", "select.slot")
VALUE = "synthetic-private-time"


class Binding:
    def __init__(self):
        self.selector = "iframe >> internal:control=enter-frame >> select.slot >> nth=1"
        self.send = Mock()
        self.frame_timeout = Mock()
        self._impl_obj = SimpleNamespace(
            _selector=self.selector,
            _frame=SimpleNamespace(
                _channel=SimpleNamespace(send=self.send), _timeout=self.frame_timeout
            ),
        )
        self._sync = Mock(return_value=[VALUE])
        self.select_option = Mock(return_value=[VALUE])


@pytest.fixture
def wire(monkeypatch):
    monkeypatch.setattr(playwright_wait, "Locator", Binding)
    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    locator = Binding()
    monkeypatch.setattr(engine, "_locate", lambda _: locator)
    return engine, locator


@pytest.mark.parametrize("value", ["", VALUE, "  15:00  ", 'кафе "А" >> 🥘'])
@pytest.mark.parametrize("trace", [True, False])
def test_one_exact_command_keeps_frame_selector_and_default_timeout(wire, value, trace):
    engine, locator = wire
    engine._tracing = trace
    locator._sync.return_value = [value]
    engine.select(SLOT, value)
    locator.send.assert_called_once_with(
        "selectOption",
        locator.frame_timeout,
        {"selector": locator.selector, "strict": True, "options": [{"value": value}]},
    )
    locator._sync.assert_called_once_with(locator.send.return_value)
    locator.select_option.assert_not_called()
    (entry,) = engine.wait_ledger()
    assert entry["op"] == "select" and entry["ok"] is True
    assert VALUE not in json.dumps(entry)


@pytest.mark.parametrize(
    "result", [None, [], ["other"], [VALUE, VALUE], {"values": [VALUE]}, VALUE]
)
def test_unexpected_wire_reply_never_uses_public_fallback(wire, result):
    engine, locator = wire
    locator._sync.return_value = result
    with pytest.raises(AssertionError, match="different option"):
        engine.select(SLOT, VALUE)
    locator.send.assert_called_once()
    locator.select_option.assert_not_called()
    (entry,) = engine.wait_ledger()
    assert entry["ok"] is False and VALUE not in json.dumps(entry)


@pytest.mark.parametrize("phase", ["send", "_sync"])
@pytest.mark.parametrize("error", [PlaywrightError, PlaywrightTimeoutError])
def test_channel_error_does_not_repeat_selection(wire, phase, error):
    engine, locator = wire
    exc = error("original failure")
    getattr(locator, phase).side_effect = exc
    with pytest.raises(error) as failure:
        engine.select(SLOT, VALUE)
    assert failure.value is exc
    locator.send.assert_called_once()
    locator.select_option.assert_not_called()


@pytest.mark.parametrize(
    "missing", ["version", "selector", "frame", "send", "timeout", "sync", "wrapper"]
)
def test_compatibility_is_decided_before_dispatch(wire, monkeypatch, missing):
    engine, locator = wire
    frame = locator._impl_obj._frame
    if missing == "version":
        monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.1")
    elif missing == "selector":
        locator._impl_obj._selector = None
    elif missing == "frame":
        del locator._impl_obj._frame
    elif missing == "send":
        frame._channel.send = None
    elif missing == "timeout":
        del frame._timeout
    elif missing == "sync":
        locator._sync = None
    else:

        class Wrapped(Binding):
            pass

        locator = Wrapped()
        monkeypatch.setattr(engine, "_locate", lambda _: locator)
    locator.select_option.return_value = ["other"]
    with pytest.raises(AssertionError, match="different option"):
        engine.select(SLOT, VALUE)
    locator.select_option.assert_called_once_with(VALUE)
    locator.send.assert_not_called()


def test_explicit_label_stays_a_label_on_the_pinned_binding(wire):
    engine, locator = wire
    engine.select_label(SLOT, VALUE)
    locator.select_option.assert_called_once_with(label=VALUE)
    locator.send.assert_not_called()


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=3000)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


def form(*, blocked="", shadow=True):
    label = VALUE if shadow else "Earlier"
    option = (
        ""
        if blocked == "missing"
        else f'<option value="{VALUE}" {"disabled" if blocked == "option" else ""}>Correct</option>'
    )
    attrs = {"hidden": "hidden", "control": "disabled"}.get(blocked, "")
    field = f"""<select class="slot" {attrs}>
      <option value="initial">Pick one</option><option value="other">{label}</option>
      {option}</select>"""
    return (
        field
        + (field if blocked == "duplicate" else "")
        + """
      <output>Pending</output><script>
      window.receipts = [];
      for (const select of document.querySelectorAll("select.slot")) {
        for (const type of ["input", "change"]) {
          select.addEventListener(type, () => {
            window.receipts.push([type, select.value]);
            if (type === "change")
              document.querySelector("output").textContent = select.selectedOptions[0].textContent;
          });
        }
      }
      </script>"""
    )


@pytest.mark.parametrize("frame", [True, False])
def test_selection_reaches_only_the_requested_handler(browser, tmp_path, frame):
    page = browser.native_page()
    markup = form(shadow=playwright_wait._driver_version == "1.62.0")
    if frame:
        page.set_content(form() + f'<iframe srcdoc="{html.escape(markup)}"></iframe>')
        scope = page.frame_locator("iframe")
    else:
        page.set_content(markup)
        scope = page
    with EvidenceWriter(tmp_path, worker="") as writer:
        ex = Actions(browser, writer, "case")
        if frame:
            with ex.frame(Target("css", "iframe")):
                ex.select(SLOT, VALUE)
            assert page.evaluate("window.receipts") == []
        else:
            ex.select(SLOT, VALUE)
    assert scope.locator("select.slot").input_value() == VALUE
    assert scope.locator("output").inner_text() == "Correct"
    assert scope.locator("select.slot").evaluate("() => window.receipts") == [
        ["input", VALUE],
        ["change", VALUE],
    ]
    text = writer.path.read_text(encoding="utf-8")
    assert VALUE not in text
    ends = [e for line in text.splitlines() if (e := json.loads(line))["kind"] == "step.end"]
    (action,) = [
        e["operation"] for e in ends if (e.get("operation") or {}).get("method") == "select"
    ]
    assert action["by"] == "value" and action["dispatch"] == "returned"


@pytest.mark.parametrize("blocked", ["missing", "option", "control", "hidden", "duplicate"])
def test_blocked_field_never_autosaves_an_earlier_label(browser, blocked):
    page = browser.native_page()
    page.set_content(form(blocked=blocked, shadow=playwright_wait._driver_version == "1.62.0"))
    page.set_default_timeout(600)
    try:
        if blocked == "duplicate":
            with pytest.raises(PlaywrightError, match="strict mode violation"):
                browser.select(SLOT, VALUE)
        else:
            with pytest.raises(PlaywrightTimeoutError):
                browser.select(SLOT, VALUE)
    finally:
        page.set_default_timeout(browser.timeout_ms)
    assert page.evaluate("window.receipts") == []
    assert page.locator("output").inner_text() == "Pending"
    assert page.locator("select.slot").first.input_value() == "initial"


def test_explicit_label_can_choose_the_other_option(browser):
    page = browser.native_page()
    page.set_content(form())
    browser.select_label(SLOT, VALUE)
    assert page.locator("select.slot").input_value() == "other"
    assert page.evaluate("window.receipts") == [["input", "other"], ["change", "other"]]
