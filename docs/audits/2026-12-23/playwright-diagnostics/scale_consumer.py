"""Parametrized local UI case with a visible per-variant seed and a known defect."""

import os
from pathlib import Path

import pytest

from testence.engine import Target

COUNT = int(os.environ["S8306_COUNT"])
URL = "http://127.0.0.1:15166/"
PAGE = """<!doctype html><button>Record</button><output data-testid="message">Ready NUMBER</output>
<script>
document.querySelector("button").onclick = () => {
    localStorage.setItem("state", "changed");
    document.cookie = "state=changed; Path=/";
    document.querySelector("output").textContent = "RESULT";
};
</script>"""


@pytest.mark.parametrize("index", range(COUNT), ids=[f"v{i}" for i in range(COUNT)])
@pytest.mark.testence(plan="plan.json", case_id="save", claims=["visible"])
def test_worker(ex, index):
    browser = ex.engine._browser
    context = ex.engine._context
    page = ex.engine._page
    assert ex.engine.browser_channel == os.environ["TESTENCE_BROWSER_CHANNEL"]
    assert len(browser.contexts) == 1 and context.pages == [page] and not context.cookies()
    broken = index % 250 == 17
    html = PAGE.replace("NUMBER", str(index)).replace("RESULT", "Error" if broken else "Saved")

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
    status = Target("testid", "message")
    ex.expect_text(status, f"Ready {index}")
    ex.click(Target("role", "button", name="Record"))
    try:
        ex.expect_text(status, "Saved", claim_id="visible", assertion_id="a.visible")
    finally:
        assert page.evaluate("localStorage.state==='changed' && document.cookie==='state=changed'")
        assert page.locator("output").inner_text() == ("Error" if broken else "Saved")
        Path(f"checks/{index}").touch(exist_ok=False)
