"""Run as an isolated consumer, once per comparison arm."""

import os
from pathlib import Path

import pytest
from owner_page import BUTTON, SOURCE, STATUS, URL

import testence


@pytest.mark.parametrize("case", ["first", "broken", "last"])
def test_worker(ex, case):
    assert Path(testence.__file__).resolve().parent == Path(os.environ["S8300_PACKAGE"])
    browser = ex.engine._browser
    context = ex.engine._context
    page = ex.engine._page
    assert len(browser.contexts) == int(os.environ["S8300_CONTEXTS"])
    assert context.pages == [page] and not context.cookies()
    broken = case == "broken"
    html = SOURCE.replace("RESULT", "Error" if broken else "Saved")

    def serve(route):
        if route.request.url == URL:
            route.fulfill(status=200, content_type="text/html", body=html)
        else:
            route.abort()

    context.route("**/*", serve)
    ex.goto(URL)
    assert page.evaluate("!localStorage.length && !document.cookie")
    assert page.viewport_size == {"width": 980, "height": 720}
    assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
    ex.expect_text(STATUS, "Ready")
    ex.click(BUTTON)
    ex.engine.timeout_ms = 300
    try:
        ex.expect_text(STATUS, "Saved")
    finally:
        assert page.evaluate(
            "localStorage.state === 'changed' && document.cookie === 'state=changed'"
        )
        assert page.locator("output").inner_text() == ("Error" if broken else "Saved")
        Path(case + ".checked").touch(exist_ok=False)
