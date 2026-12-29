"""A stable rectangle from another or hidden node cannot satisfy expect_settled."""

from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from playwright.sync_api import ElementHandle, Error, Locator, Page
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.engine import Target, playwright_cdp, playwright_wait
from tests.test_state_budget import FIELD, setup_clock

PATH = "iframe >> internal:control=enter-frame >> #field >> nth=1"


@pytest.fixture
def pinned(monkeypatch):
    engine, clock, locator, page, _ = setup_clock(monkeypatch, 125, 1000)
    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    monkeypatch.setattr(playwright_wait, "Locator", type(locator))
    monkeypatch.setattr(playwright_wait, "Page", type(page))
    engine._page = page
    page.main_frame = SimpleNamespace(_impl_obj=object())
    locator._impl_obj = SimpleNamespace(_selector=PATH, _frame=page.main_frame._impl_obj)
    return engine, clock, locator, page


@pytest.mark.parametrize("reason", ["version", "frame", "empty", "missing", "wrapped", "page"])
def test_guard_keeps_compatibility_before_any_command(pinned, monkeypatch, reason):
    engine, _, locator, page = pinned
    if reason == "version":
        monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.1")
    elif reason == "frame":
        locator._impl_obj._frame = object()
    elif reason == "empty":
        locator._impl_obj._selector = ""
    elif reason == "missing":
        del locator._impl_obj._selector
    elif reason == "wrapped":
        monkeypatch.setattr(playwright_wait, "Locator", Locator)
    else:
        monkeypatch.setattr(playwright_wait, "Page", Page)
    locator.element_handle.return_value.evaluate.return_value = {"ok": True, "frames": 2}
    engine.expect_settled(FIELD)
    locator.wait_for.assert_called_once_with(state="visible", timeout=875)
    page.wait_for_selector.assert_not_called()
    locator.element_handle.assert_called_once_with(timeout=875)
    locator.element_handle.return_value.dispose.assert_called_once_with()
    locator.evaluate_all.assert_not_called()


@pytest.mark.parametrize(
    "phase",
    [
        "ok",
        "missing",
        "timeout",
        "strict",
        "expired",
        "replaced",
        "ambiguous",
        "error",
        "late",
        "dispose",
    ],
)
def test_one_visible_handle_and_one_deadline(pinned, phase):
    engine, clock, locator, page = pinned
    handle = Mock()

    def visible(selector, *, state, strict, timeout):
        assert (selector, state, strict, timeout) == (PATH, "visible", True, 875)
        if phase == "missing":
            return None
        if phase == "timeout":
            raise PlaywrightTimeout("missing")
        if phase == "strict":
            raise Error("strict mode violation")
        clock.now = 1000 if phase == "expired" else 500
        return handle

    def observe(expression, arg):
        assert expression == playwright_cdp._SETTLED_MATCH_JS and arg == [handle, 500]
        if phase == "error":
            raise Error("context destroyed")
        clock.now = 1001 if phase == "late" else 1000
        return {"ok": phase not in ("ambiguous", "replaced"), "reason": phase, "frames": 2}

    def dispose():
        clock.now = 1025
        if phase == "dispose":
            raise PlaywrightTimeout("cleanup timeout")

    handle.dispose.side_effect = dispose
    page.wait_for_selector.side_effect = visible
    locator.evaluate_all.side_effect = observe
    failures = {
        "missing": (Error, "no element"),
        "timeout": (AssertionError, "did not become visible"),
        "strict": (Error, "strict mode violation"),
        "expired": (AssertionError, "did not settle"),
        "replaced": (AssertionError, "changed after visibility"),
        "ambiguous": (AssertionError, "multiple elements"),
        "error": (Error, "context destroyed"),
        "late": (AssertionError, "did not settle"),
        "dispose": (PlaywrightTimeout, "cleanup timeout"),
    }
    if phase == "ok":
        engine.expect_settled(FIELD)
    else:
        exc, message = failures[phase]
        with pytest.raises(exc, match=message):
            engine.expect_settled(FIELD)
    page.wait_for_selector.assert_called_once()
    locator.wait_for.assert_not_called()
    locator.element_handle.assert_not_called()
    handle.evaluate.assert_not_called()
    acquired = phase not in ("missing", "timeout", "strict")
    assert locator.evaluate_all.call_count == int(acquired and phase != "expired")
    assert handle.dispose.call_count == int(acquired)
    (row,) = engine.wait_ledger()
    assert row["ok"] is (phase == "ok")
    if phase == "ok":
        assert row["confirmation"] == (1000, 0) and row["ms"] == 1025


@pytest.fixture(scope="module")
def browser():
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.mark.parametrize("frame", [False, True])
@pytest.mark.parametrize("change", ["stable", "duplicate", "remove", "clone", "rename"])
def test_visible_node_is_checked_again_before_measuring(browser, monkeypatch, frame, change):
    # Exercise the actual installed locator on every supported version.
    page = browser.native_page()
    page.set_content(
        """<div id=field style="position:fixed;top:5000px">outer</div>
      <iframe srcdoc="<button id=field>Measure</button>"></iframe>"""
        if frame
        else "<button id=field>Measure</button>"
    )
    original = Page.wait_for_selector
    captured = []
    disposed = []
    release = ElementHandle.dispose

    def dispose(node):
        release(node)
        disposed.append(node)

    mutations = {
        "stable": "() => {}",
        "duplicate": "el => el.after(el.cloneNode(true))",
        "remove": "el => el.remove()",
        "clone": "el => el.replaceWith(el.cloneNode(true))",
        "rename": "el => el.id = 'gone'",
    }

    def intercept(self, selector, **kwargs):
        node = original(self, selector, **kwargs)
        assert node and node.inner_text() == "Measure"
        captured.append(node)
        node.evaluate(mutations[change])
        return node

    monkeypatch.setattr(Page, "wait_for_selector", intercept)
    monkeypatch.setattr(ElementHandle, "dispose", dispose)
    with browser.frame(Target("css", "iframe")) if frame else nullcontext():
        if playwright_wait._driver_version != "1.62.0":
            # Other versions retain the separate lookup. Exercise the same
            # identity predicate directly against real browser nodes.
            locator = browser._locate(FIELD)
            node = locator.element_handle()
            try:
                node.evaluate(mutations[change])
                result = locator.evaluate_all(playwright_cdp._SETTLED_MATCH_JS, [node, 1500])
                assert result["ok"] is (change == "stable")
                if change != "stable":
                    assert result["reason"] == (
                        "ambiguous" if change == "duplicate" else "replaced"
                    )
            finally:
                node.dispose()
            return
        if change == "stable":
            browser.expect_settled(FIELD, timeout_ms=1500)
        else:
            reason = "multiple elements" if change == "duplicate" else "changed after visibility"
            with pytest.raises(AssertionError, match=reason):
                browser.expect_settled(FIELD, timeout_ms=1500)
    assert len(captured) == 1
    assert disposed == captured


@pytest.mark.parametrize("path", ["native", "compatibility"])
@pytest.mark.parametrize("change", ["hidden", "gap", "outside", "opacity", "error"])
def test_both_painted_boxes_must_qualify(browser, monkeypatch, path, change):
    if path == "compatibility":
        monkeypatch.setattr(playwright_wait, "_driver_version", "")
    page = browser.native_page()
    page.set_content("""<div id=field style="position:fixed;left:0;top:0;width:40px;height:40px">
      Panel</div>""")
    # Change layout at the callback boundary. No sleep or dependency on host speed.
    page.evaluate(
        """change => {
      const field = document.getElementById('field');
      const raf = window.__realRaf ??= requestAnimationFrame.bind(window);
      window.count = 0;
      window.requestAnimationFrame = fn => raf(time => {
        ++window.count;
        if (change === 'hidden') field.style.visibility = 'hidden';
        if (change === 'gap') field.style.visibility = count === 2 ? 'hidden' : 'visible';
        if (change === 'outside')
          field.style.transform = count === 1 ? 'translateX(-0.505px)' : 'translateX(-0.5px)';
        if (change === 'opacity') field.style.opacity = '0';
        if (change === 'error') window.getComputedStyle = () => { throw Error('style failed'); };
        fn(time);
      });
    }""",
        change,
    )
    try:
        if change == "hidden":
            with pytest.raises(AssertionError, match="it was hidden.*last box"):
                browser.expect_settled(FIELD, timeout_ms=750)
        elif change == "error":
            with pytest.raises(Error, match="style failed"):
                browser.expect_settled(FIELD, timeout_ms=1500)
        else:
            browser.expect_settled(FIELD, timeout_ms=1500)
            assert page.evaluate("window.count") == {"gap": 4, "outside": 3, "opacity": 2}[change]
    finally:
        page.goto("about:blank")
