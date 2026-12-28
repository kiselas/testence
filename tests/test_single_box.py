"""One visible element must own both the readiness check and the returned box."""

from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest
from playwright.sync_api import ElementHandle, Error
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.dsl.steps import StepFailed
from testence.engine import Box, Target, playwright_cdp, playwright_wait
from tests.test_state_budget import FIELD, setup_clock
from tests.test_step_locator import actions
from tests.test_wait_deadlines import summarize

LOCAL = {"x": 1.0, "y": 2.0, "width": 120.0, "height": 40.0}
PAGE = dict(LOCAL, x=51.0, y=62.0)


@pytest.fixture
def pinned(monkeypatch):
    engine, clock, locator, page, _ = setup_clock(monkeypatch, 0, 250)
    engine._page = page
    monkeypatch.setattr(playwright_cdp, "page_selector", lambda owner, loc: "#field")
    handle = page.wait_for_selector.return_value
    handle.bounding_box.return_value = PAGE
    locator.evaluate_all.return_value = True
    return engine, clock, locator, page, handle


@pytest.mark.parametrize("settled", [False, True])
@pytest.mark.parametrize("answer", [True, False, None, 1, "true"])
def test_one_handle_and_strict_final_confirmation(pinned, settled, answer):
    engine, _, locator, page, handle = pinned
    ready = {"ok": True, "rect": LOCAL, "frames": 2}
    locator.evaluate_all.side_effect = [ready, answer] if settled else [answer]
    read = engine.settled_bounding_box if settled else engine.bounding_box
    if answer is True:
        assert read(FIELD) == PAGE
        assert summarize(engine.wait_ledger())["deadlines"]["box"]["measured"] == 1
    else:
        with pytest.raises(AssertionError, match="changed"):
            read(FIELD)
        assert not engine.wait_ledger()[-1]["ok"]
    page.wait_for_selector.assert_called_once_with(
        "#field", strict=True, state="visible", timeout=250
    )
    handle.bounding_box.assert_called_once_with()
    handle.dispose.assert_called_once_with()
    locator.bounding_box.assert_not_called()
    locator.wait_for.assert_not_called()
    expected = [call(playwright_cdp._SETTLED_MATCH_JS, [handle, 250])] if settled else []
    assert locator.evaluate_all.call_args_list == [
        *expected,
        call(playwright_cdp._CONFIRM_BOX_JS, [handle, LOCAL if settled else None]),
    ]


@pytest.mark.parametrize(
    "phase", ["missing", "strict", "late visibility", "late box", "closed", "cleanup"]
)
def test_native_failure_never_restarts_lookup(pinned, phase):
    engine, clock, locator, page, handle = pinned

    def late(*args, **kwargs):
        clock.now = 251
        return handle if phase == "late visibility" else PAGE

    failure = Error
    if phase == "missing":
        page.wait_for_selector.return_value = None
    elif phase == "strict":
        page.wait_for_selector.side_effect = Error("ambiguous")
    elif phase == "late visibility":
        page.wait_for_selector.side_effect = late
        failure = PlaywrightTimeout
    elif phase == "late box":
        handle.bounding_box.side_effect = late
        failure = PlaywrightTimeout
    elif phase == "closed":
        handle.bounding_box.side_effect = Error("closed")
    else:
        handle.dispose.side_effect = Error("dispose")
    with pytest.raises(failure):
        engine.bounding_box(FIELD)
    assert not engine.wait_ledger()[-1]["ok"]
    page.wait_for_selector.assert_called_once()
    locator.bounding_box.assert_not_called()
    assert handle.dispose.call_count == int(phase not in ("missing", "strict"))
    assert locator.evaluate_all.call_count == int(phase == "cleanup")


@pytest.mark.parametrize("ms", [250, 251])
def test_box_deadline_includes_identity_reply_but_not_cleanup(pinned, ms):
    engine, clock, locator, _, handle = pinned

    def reply(*args):
        clock.now = ms
        return True

    locator.evaluate_all.side_effect = reply
    handle.dispose.side_effect = lambda: setattr(clock, "now", 500)
    if ms == 250:
        assert engine.bounding_box(FIELD) == PAGE
        assert summarize(engine.wait_ledger())["deadlines"]["box"]["remaining_ms"] == 0
    else:
        with pytest.raises(PlaywrightTimeout, match="late box"):
            engine.bounding_box(FIELD)
        assert "deadlines" not in summarize(engine.wait_ledger())
    handle.dispose.assert_called_once_with()


@pytest.mark.parametrize(
    "box", [None, dict(PAGE, width=0), dict(PAGE, height=-1), dict(PAGE, x=float("inf"))]
)
def test_missing_or_invalid_box_is_a_failed_measurement(pinned, box):
    engine, _, _, _, handle = pinned
    handle.bounding_box.return_value = box
    with pytest.raises(AssertionError, match="box"):
        engine.bounding_box(FIELD)
    handle.dispose.assert_called_once_with()
    assert not engine.wait_ledger()[-1]["ok"]


def test_rewrite_error_during_handoff_still_releases_handle(pinned):
    engine, _, locator, _, handle = pinned
    locator.evaluate_all.return_value = {"ok": True, "rect": LOCAL}
    engine._response_rewrites = SimpleNamespace(check=Mock(side_effect=Error("rewrite")))
    with pytest.raises(Error, match="rewrite"):
        engine.settled_bounding_box(FIELD)
    handle.bounding_box.assert_not_called()
    handle.dispose.assert_called_once_with()
    assert not engine.wait_ledger()[-1]["ok"]


def test_unpinned_uses_remaining_time_without_private_calls(monkeypatch):
    engine, clock, locator, _, _ = setup_clock(monkeypatch, 125, 500)
    locator.wait_for.side_effect = lambda **kw: setattr(clock, "now", 250)
    locator.bounding_box.return_value = PAGE
    assert engine.bounding_box(FIELD) == PAGE
    locator.wait_for.assert_called_once_with(state="visible", timeout=375)
    locator.bounding_box.assert_called_once_with(timeout=250)
    locator.evaluate_all.assert_not_called()


def test_legacy_adapter_keeps_both_methods():
    methods = Mock()
    methods.bounding_box.return_value = PAGE
    adapter = SimpleNamespace(
        capabilities=lambda: frozenset({"browser.dom"}),
        expect_settled=methods.expect_settled,
        bounding_box=methods.bounding_box,
        element_fingerprint=lambda _: {},
    )
    ex, _ = actions(adapter)
    assert ex.box(FIELD, settled=True) == Box.of(PAGE)
    assert methods.method_calls == [
        call.expect_settled(FIELD, timeout_ms=None),
        call.bounding_box(FIELD),
    ]


@pytest.fixture(scope="module")
def browser():
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=3000)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.mark.parametrize("scope", ["document", "frame", "shadow"])
@pytest.mark.parametrize(
    "settled,change",
    [
        (False, "stable"),
        (True, "stable"),
        (False, "clone"),
        (True, "clone"),
        (False, "duplicate"),
        (True, "hide"),
        (True, "move"),
        (True, "remove"),
    ],
)
def test_live_native_coordinates_and_dom_changes(browser, monkeypatch, scope, settled, change):
    page = browser.native_page()
    markup = (
        '<button id=field style="width:120px;height:40px;transform:rotate(3deg)">Panel</button>'
    )
    if scope == "frame":
        page.set_content(f"""<iframe style="margin:32px" srcdoc='{markup}'></iframe>""")
    elif scope == "shadow":
        page.set_content("<section></section>")
        page.locator("section").evaluate(
            "(e, html) => e.attachShadow({mode:'open'}).innerHTML=html", markup
        )
    else:
        page.set_content(markup)
    with browser.frame(Target("css", "iframe")) if scope == "frame" else nullcontext():
        reference = browser._locate(FIELD).bounding_box()
        assert reference
        ex, _ = actions(browser)
        if playwright_wait._driver_version != "1.62.0":
            assert ex.box(FIELD, settled=settled) == Box.of(reference)
            return
        original = ElementHandle.bounding_box
        calls = []
        mutations = {
            "clone": "el => el.replaceWith(el.cloneNode(true))",
            "duplicate": "el => el.after(el.cloneNode(true))",
            "hide": "el => el.style.visibility='hidden'",
            "move": "el => el.style.marginLeft='15px'",
            "remove": "el => el.remove()",
        }

        def intercept(node):
            result = original(node)
            calls.append(node)
            if change != "stable":
                node.evaluate(mutations[change])
            return result

        monkeypatch.setattr(ElementHandle, "bounding_box", intercept)
        if change == "stable":
            assert ex.box(FIELD, settled=settled) == Box.of(reference)
        else:
            with pytest.raises(StepFailed, match="changed"):
                ex.box(FIELD, settled=settled)
        assert len(calls) == 1
