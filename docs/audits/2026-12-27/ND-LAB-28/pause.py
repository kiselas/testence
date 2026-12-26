"""Pause the isolated synthetic selector to challenge the driver deadline."""

from unittest.mock import patch

from pilot import assertion, candidate, evaluate, wait_text_candidate

from testence.engine import playwright_cdp as driver


def run():
    token = "if (token === 'start') {"
    assert driver.SELECTOR.count(token) == 1
    stall = """if (document.querySelector('[data-pause]')) {
        const deadline=performance.now()+240;
        while (performance.now()<deadline) {}
    }"""
    engine = driver.PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1800)
    try:
        with patch.object(driver, "SELECTOR", driver.SELECTOR.replace(token, token + stall)):
            engine.start()
        page = engine.native_page()
        page.set_content("<output>Saved</output>")
        locator = candidate(page)
        for check in (wait_text_candidate, assertion, assertion, wait_text_candidate):
            assert evaluate(check, locator, 500)[0] == "ok"
            page.evaluate("document.body.setAttribute('data-pause','')")
            result, elapsed = evaluate(check, locator, 70)
            page.evaluate("document.body.removeAttribute('data-pause')")
            print(check.__name__, result, elapsed)
    finally:
        engine.stop()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    run()
