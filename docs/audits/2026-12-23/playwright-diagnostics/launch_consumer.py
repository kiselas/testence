"""Private, plan-bound browser-reuse workload for the channel/port experiment."""

import json
import os
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

import pytest
from owner_page import SOURCE, URL

import testence
from testence.engine import Target


def confirm(browser, port):
    session = browser.new_browser_cdp_session()
    try:
        version = session.send("Browser.getVersion")
    finally:
        session.detach()
    arm = os.environ["S8305_ARM"]
    assert browser.version in version["product"]
    if arm.endswith("port") and os.environ["S8305_PROBE"] == "1":
        assert 0 < port <= 65535
        opener = build_opener(ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{port}/json/version", timeout=3) as reply:
            assert reply.status == 200 and browser.version in json.load(reply)["Browser"]
    with Path("process.json").open("x", encoding="utf-8") as file:
        json.dump(dict(version=browser.version), file)


@pytest.mark.parametrize("case", ["first", "broken", "last"])
@pytest.mark.testence(plan="plan.json", case_id="save", claims=["visible"])
def test_worker(ex, case):
    assert Path(testence.__file__).resolve().parent == Path(os.environ["S8300_PACKAGE"])
    browser = ex.engine._browser
    context = ex.engine._context
    page = ex.engine._page
    assert len(browser.contexts) == 1 and context.pages == [page] and not context.cookies()
    if case == "first":
        confirm(browser, ex.engine.debug_port)
    html = SOURCE.replace("<output>", '<output data-testid="message">').replace(
        "RESULT", "Error" if case == "broken" else "Saved"
    )

    def serve(route):
        if route.request.url == URL:
            route.fulfill(status=200, content_type="text/html", body=html)
        else:
            route.abort()

    context.route("**/*", serve)
    ex.goto(URL)
    assert page.evaluate("!localStorage.length && !document.cookie")
    assert page.viewport_size == {"width": 980, "height": 720}
    if os.environ["S8305_RECORD"] == "1":
        assert page.evaluate("navigator.language") == "ru-RU"
        assert page.evaluate("Intl.DateTimeFormat().resolvedOptions().timeZone") == "Europe/Moscow"
        assert page.evaluate("devicePixelRatio") == 2
    assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
    status = Target("testid", "message")
    ex.expect_text(status, "Ready")
    ex.click(Target("role", "button", name="Record"))
    ex.engine.timeout_ms = 300
    try:
        ex.expect_text(status, "Saved", claim_id="visible", assertion_id="a.visible")
    finally:
        assert page.evaluate("localStorage.state==='changed' && document.cookie==='state=changed'")
        assert page.locator("output").inner_text() == ("Error" if case == "broken" else "Saved")
        Path(case + ".checked").touch(exist_ok=False)
