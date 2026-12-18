"""Count and URL assertions must confirm the intended state within one budget."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.engine import Target, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine

ROWS = Target("css", "section")


@pytest.fixture
def wait(monkeypatch):
    engine = PlaywrightCdpEngine(timeout_ms=1000, base_url="https://app.test")
    page = Mock(url="https://app.test/before")
    locator = Mock()
    native = Mock()
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(engine, "_require_page", lambda: page)
    monkeypatch.setattr(engine, "_locate", lambda _: locator)
    monkeypatch.setattr(playwright_cdp, "pw_expect", native)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now))
    return engine, page, locator, native, clock


def test_count_matches_position_and_last_in_one_resolution(wait):
    engine, _, locator, native, _ = wait
    engine.expect_count(ROWS, 3)
    locator.nth.assert_called_once_with(2)
    locator.nth.return_value.and_.assert_called_once_with(locator.last)
    locator.nth.return_value.and_.return_value.get_attribute.assert_called_once_with(
        "", timeout=100
    )
    engine.expect_count(ROWS, 0)
    locator.first.wait_for.assert_called_once_with(state="detached", timeout=100)
    locator.count.assert_not_called()
    native.assert_not_called()


def test_count_ignores_attribute_payload_but_rejects_late_confirmation(wait):
    engine, _, locator, native, clock = wait
    read = locator.nth.return_value.and_.return_value.get_attribute
    read.return_value = None
    engine.expect_count(ROWS, 2)

    def late(*args, **kw):
        clock.now += 1.1
        return "present"

    read.side_effect = late
    with pytest.raises(AssertionError, match="expect_count.*1000 ms"):
        engine.expect_count(ROWS, 2)
    assert read.call_count == 2
    native.assert_not_called()


def test_count_pending_reply_cannot_extend_the_deadline(wait):
    engine, _, locator, native, clock = wait

    def busy(*args, **kw):
        clock.now += 0.6
        raise PlaywrightTimeout("still attached")

    locator.first.wait_for.side_effect = busy
    with pytest.raises(AssertionError, match="expect_count.*1000 ms"):
        engine.expect_count(ROWS, 0)
    assert locator.first.wait_for.call_count == 2
    native.assert_not_called()
    assert len(engine._waits) == 1 and not engine._waits[0]["ok"]


def test_count_preserves_transport_failures_even_with_selector_text(wait):
    engine, _, locator, _, _ = wait
    locator.first.wait_for.side_effect = Error(
        "Locator.wait_for: Target page has been closed\nCall log: Unexpected token x"
    )
    with pytest.raises(Error, match="closed"):
        engine.expect_count(ROWS, 0)


def test_current_url_is_only_a_hint(wait):
    engine, page, _, native, _ = wait
    native.return_value.to_have_url.side_effect = AssertionError("document changed")
    with pytest.raises(AssertionError, match="document changed"):
        engine.expect_url(equals="/before")
    page.wait_for_event.assert_not_called()
    native.return_value.to_have_url.assert_called_once_with("https://app.test/before", timeout=1000)


def test_url_navigation_is_top_level_and_cannot_replace_the_final_read(wait):
    engine, page, _, native, clock = wait

    def signal(name, *, predicate, timeout):
        assert name == "framenavigated" and timeout == 850
        assert not predicate(Mock(url="https://app.test/end.+"))
        page.main_frame.url = "https://app.test/end12"
        assert not predicate(page.main_frame)
        page.main_frame.url = "https://app.test/end.+"
        assert predicate(page.main_frame)
        clock.now = 0.75

    page.wait_for_event.side_effect = signal
    native.return_value.to_have_url.side_effect = AssertionError("redirected")
    with pytest.raises(AssertionError, match="redirected"):
        engine.expect_url(contains="end.+")
    assert native.return_value.to_have_url.call_args.kwargs["timeout"] == 250
    assert len(engine._waits) == 1 and not engine._waits[0]["ok"]


def test_url_missed_event_and_rootless_document_still_use_native_read(wait):
    engine, page, _, native, clock = wait

    def missed(*a, **kw):
        clock.now = 0.75
        raise PlaywrightTimeout("no event")

    page.wait_for_event.side_effect = missed
    root = page.locator.return_value.first
    root.get_attribute.side_effect = PlaywrightTimeout("no root")
    engine.expect_url(equals="/end")
    root.get_attribute.assert_called_once_with("", timeout=100)
    root.wait_for.assert_called_once_with(state="detached", timeout=100)
    native.return_value.to_have_url.assert_called_once_with("https://app.test/end", timeout=250)


def test_busy_document_exhausts_url_budget_before_unbounded_read(wait):
    engine, page, _, native, clock = wait

    def busy(*args, **kw):
        clock.now += 0.25
        raise PlaywrightTimeout("busy")

    root = page.locator.return_value.first
    root.get_attribute.side_effect = busy
    root.wait_for.side_effect = busy
    with pytest.raises(AssertionError, match="expect_url.*1000 ms"):
        engine.expect_url(equals="/before")
    native.assert_not_called()
    assert clock.now == 1.0


def test_url_event_transport_failure_is_not_a_timeout(wait):
    engine, page, _, native, _ = wait
    page.wait_for_event.side_effect = Error("page closed")
    with pytest.raises(Error, match="page closed"):
        engine.expect_url(contains="/next")
    native.assert_not_called()


def test_trace_keeps_single_native_calls_for_top_level_checks(wait):
    engine, page, locator, native, _ = wait
    engine._tracing = True
    engine.expect_count(ROWS, 2)
    engine.expect_url(equals="/end")
    native.return_value.to_have_count.assert_called_once_with(2, timeout=1000)
    native.return_value.to_have_url.assert_called_once_with("https://app.test/end", timeout=1000)
    locator.nth.assert_not_called()
    page.wait_for_event.assert_not_called()


def test_count_preserves_frame_scope_across_replacement_and_rejects_ambiguity():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        page = engine._require_page()
        page.set_content("<section>Outer</section><iframe></iframe>")
        with engine.frame(Target("css", "iframe")):
            engine.expect_count(ROWS, 0)
            engine.eval_js("""() => {
                document.body.innerHTML='<section hidden></section><section></section>'
            }""")
            engine.expect_count(ROWS, 2)
            with pytest.raises(AssertionError, match="expect_count"):
                engine.expect_count(ROWS, 1, timeout_ms=550)
            page.evaluate("""() => {
                const f = document.createElement('iframe')
                f.srcdoc = '<section>New</section>'
                document.querySelector('iframe').replaceWith(f)
            }""")
            engine.expect_count(ROWS, 1)
            page.evaluate("""() => {
                document.body.appendChild(document.querySelector('iframe').cloneNode(true))
            }""")
            for ms in (250, 550):
                with pytest.raises(AssertionError, match="strict mode violation"):
                    engine.expect_count(ROWS, 1, timeout_ms=ms)
            page.evaluate("()=>document.querySelector('iframe').remove()")
            engine.expect_count(ROWS, 1)
        engine.expect_count(ROWS, 1)
        with pytest.raises(AssertionError, match="expect_count"):
            engine.expect_count(Target("css", "[oops"), 1)
    finally:
        engine.stop()


def test_url_survives_app_eval_override_and_requires_literal_top_level_match():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        page = engine._require_page()
        page.evaluate("""() => {
            const root = document.documentElement
            root.remove()
            setTimeout(() => document.appendChild(root), 200)
        }""")
        engine.expect_url(equals="about:blank", timeout_ms=1000)
        page.set_content("<iframe></iframe>")
        with engine.frame(Target("css", "iframe")):
            engine.eval_js("()=>location.hash='child'")
            with pytest.raises(AssertionError, match="expect_url"):
                engine.expect_url(contains="child", timeout_ms=550)
        page.evaluate("""() => {
            window.eval = () => { throw new Error('application blocked eval') }
            setTimeout(() => { location.hash='saved.+' }, 100)
        }""")
        engine.expect_url(contains="saved.+", timeout_ms=3000)
        engine.expect_url(equals="about:blank#saved.+", timeout_ms=1000)
        with pytest.raises(AssertionError, match="expect_url"):
            engine.expect_url(contains="saved.*", timeout_ms=550)
    finally:
        engine.stop()
