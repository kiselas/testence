"""Check the deadline of the entire Testence assertion and its individual probe."""

from unittest.mock import patch

from pilot import assertion, candidate, evaluate, wait_text_candidate
from playwright.sync_api import TimeoutError

from testence.engine import Target
from testence.engine import playwright_cdp as driver


def run():
    token = "if (token === 'start') {"
    assert driver.SELECTOR.count(token) == 1
    stall = """if (document.querySelector('[data-pause]')) {
        const deadline=performance.now()+680;
        while (performance.now()<deadline) {}
    }"""
    engine = driver.PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1800)
    try:
        with patch.object(driver, "SELECTOR", driver.SELECTOR.replace(token, token + stall)):
            engine.start()
        page = engine.native_page()
        page.set_content("<output>Saved</output>")
        target = Target("css", "output")
        for fn in (wait_text_candidate, assertion):
            calls = []

            def trace(locator, ms):
                calls.append(ms)
                fn(locator, ms)

            assert evaluate(fn, candidate(page), 500)[0] == "ok"
            page.evaluate("document.body.setAttribute('data-pause','')")
            with patch.object(driver, "wait_text_candidate", trace):
                try:
                    engine.expect_text(target, "Saved", timeout_ms=500)
                except AssertionError as exc:
                    cause = exc.__cause__
                    assert isinstance(cause, TimeoutError)
                    if fn is assertion:
                        assert "late rendered text" in str(cause)
                else:
                    raise AssertionError("late result passed the Testence deadline")
            page.evaluate("document.body.removeAttribute('data-pause')")
            last = engine.wait_ledger()[-1]
            assert last["op"] == "expect_text" and last["ok"] is False
            print(fn.__name__, calls, last["ms"], type(cause).__name__, str(cause).splitlines()[0])
    finally:
        engine.stop()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    run()
