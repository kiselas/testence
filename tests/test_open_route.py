"""``ex.open``: the app's router when it is mounted, a document load otherwise.

``ex.open(route)`` hands an in-app route to the application's own router when the
application is mounted on this origin and loads the document otherwise; the step
records which path it took.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler
from typing import Any

import pytest

from testence.dsl import Actions
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.loopback import LoopbackHTTPServer

#: A minimal client-side router: it renders the path, follows popstate and counts
#: document loads in sessionStorage, so a reload is visible.
ROUTER = """<!doctype html><html><body><div id="root"></div>
<script>
window.__loads = Number(sessionStorage.getItem('loads') || 0) + 1;
sessionStorage.setItem('loads', String(window.__loads));
const render = () => {
  const root = document.getElementById('root');
  root.textContent = 'route ' + location.pathname;
  root.dataset.loads = String(window.__loads);
};
window.addEventListener('popstate', render);
render();
</script></body></html>"""

BLANK = "<!doctype html><html><body><div id='root'></div></body></html>"
ROOT = Target("css", "#root")


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args: Any) -> None:
        pass

    def do_GET(self) -> None:  # noqa: N802
        if self.path.startswith("/blank"):
            body = BLANK.encode()
        elif self.path.startswith("/s/"):
            # Rendered on the server, no router: popstate changes nothing on the page.
            body = f"<!doctype html><div id='root'>static {self.path}</div>".encode()
        else:
            body = ROUTER.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture(scope="module")
def server() -> Iterator[str]:
    httpd = LoopbackHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()
        httpd.server_close()


@pytest.fixture(scope="module")
def browser(server) -> Iterator[PlaywrightCdpEngine]:
    engine = PlaywrightCdpEngine(base_url=server, headed=False)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.fixture
def ex(browser, tmp_path) -> Iterator[Actions]:
    browser.goto("about:blank")
    browser.reset_taps()
    writer = EvidenceWriter(tmp_path)
    try:
        yield Actions(browser, writer, "test_open.py::case")
    finally:
        writer.close()


def _step_ends(ex: Actions) -> list[dict[str, Any]]:
    lines = ex.writer.path.read_text(encoding="utf-8").splitlines()
    return [doc for doc in map(json.loads, lines) if doc["kind"] == "step.end"]


def test_open_loads_first_then_routes_client_side(ex, browser):
    assert ex.open("/r/a") == "goto"
    ex.expect_text(ROOT, "route /r/a")
    assert ex.open("/r/b") == "navigate"
    ex.expect_text(ROOT, "route /r/b")
    # The router answered: the document was loaded once.
    assert browser.eval_js("document.getElementById('root').dataset.loads") == "1"
    assert [e.get("navigation") for e in _step_ends(ex) if "navigation" in e] == [
        "goto",
        "navigate",
    ]


def test_open_loads_a_page_whose_app_is_not_mounted(ex):
    ex.goto("/blank")
    assert ex.open("/r/c") == "goto"
    ex.expect_text(ROOT, "route /r/c")


def test_open_loads_a_route_outside_the_app(ex, server):
    ex.open("/r/a")
    other = server.replace("127.0.0.1", "localhost") + "/r/x"
    assert ex.open(other) == "goto"


def test_open_loads_when_the_page_ignores_popstate(ex, browser):
    """A page whose router does not listen to popstate shows nothing new after a
    pushed route; open() notices that the document did not change and loads it."""
    ex.goto("/s/a")
    assert ex.open("/s/b") == "goto"
    ex.expect_text(ROOT, "static /s/b")


def test_router_probes_separate_fallback_from_initial_and_client_routes(ex, browser):
    assert ex.open("/s/invoice-1") == "goto"
    ex.expect_text(ROOT, "static /s/invoice-1")
    assert ex.open("/r/invoice-2") == "goto"
    ex.expect_text(ROOT, "route /r/invoice-2")
    assert ex.open("/r/invoice-3") == "navigate"
    ex.expect_text(ROOT, "route /r/invoice-3")
    waits = [w for w in browser.wait_ledger() if w["op"] in ("goto", "open(navigate)")]
    assert [(w["op"], w.get("router_probe")) for w in waits] == [
        ("goto", None),
        ("open(navigate)", "fallback"),
        ("goto", None),
        ("open(navigate)", "mutation"),
    ]


@pytest.mark.parametrize("operation", ["open", "navigate"])
@pytest.mark.parametrize("route", ["/next?id=2#tab", "?id=3", "", "//inner"])
def test_spa_route_keeps_the_application_prefix(ex, browser, server, monkeypatch, operation, route):
    base = server + "/app"
    monkeypatch.setattr(browser, "base_url", base)
    ex.goto("/first")
    ex.expect_text(ROOT, "route /app/first")
    loads = browser.eval_js("window.__loads")
    if operation == "open":
        assert ex.open(route) == "navigate"
    else:
        assert ex.navigate(route) is True
    expected = "/app" + route.partition("?")[0]
    ex.expect_text(ROOT, "route " + expected)
    assert browser.eval_js("document.getElementById('root').innerText") == "route " + expected
    assert browser.eval_js("location.href") == base + route
    assert browser.eval_js("window.__loads") == loads


@pytest.mark.parametrize("delay", [0, 501])
def test_mutation_must_arrive_inside_the_original_window(ex, browser, delay):
    ex.goto("/r/before")
    ex.expect_text(ROOT, "route /r/before")
    loads = browser.eval_js("window.__loads")
    # Advance only the in-page observation clock during the synchronous
    # handler. The real timer has no chance to run before this mutation.
    browser.eval_js(
        """() => {
            const now = performance.now.bind(performance);
            let extra = 0;
            performance.now = () => now() + extra;
            addEventListener('popstate', () => { extra = __DELAY__; }, {once: true});
        }""".replace("__DELAY__", str(delay))
    )
    assert ex.open("/r/after") == ("goto" if delay else "navigate")
    ex.expect_text(ROOT, "route /r/after")
    assert browser.eval_js("window.__loads") == loads + int(bool(delay))
    probes = [w["router_probe"] for w in browser.wait_ledger() if w["op"] == "open(navigate)"]
    assert probes == ["fallback" if delay else "mutation"]


def test_async_router_wakes_observer_once_and_releases_timer(ex, browser):
    ex.goto("/s/start")
    ex.expect_text(ROOT, "static /s/start")
    browser.eval_js(
        """() => {
            window.stats = {events: 0, disconnected: 0, cleared: 0};
            const later = window.setTimeout.bind(window);
            const cancel = window.clearTimeout.bind(window);
            let timer;
            window.setTimeout = (fn, delay) => {
                if (delay === 500) timer = later(fn, delay);
                else return later(fn, delay);
                return timer;
            };
            window.clearTimeout = id => {
                if (id === timer) stats.cleared++;
                cancel(id);
            };
            window.MutationObserver = class extends MutationObserver {
                disconnect() { stats.disconnected++; super.disconnect(); }
            };
            addEventListener('popstate', () => {
                stats.events++;
                later(() => { document.querySelector('#root').textContent = 'async ' + location.pathname; }, 8);
            });
        }"""
    )
    assert ex.open("/r/async") == "navigate"
    assert browser.eval_js("window.stats") == {"events": 1, "disconnected": 1, "cleared": 1}
    ex.expect_text(ROOT, "async /r/async")


def test_push_failure_disconnects_and_does_not_load_again(ex, browser):
    ex.goto("/r/start")
    ex.expect_text(ROOT, "route /r/start")
    browser.eval_js(
        """() => {
            window.stats = {push: 0, disconnected: 0};
            window.MutationObserver = class extends MutationObserver {
                disconnect() { stats.disconnected++; super.disconnect(); }
            };
            history.pushState = () => { stats.push++; throw new Error('push refused'); };
        }"""
    )
    with pytest.raises(AssertionError, match="push refused"):
        ex.open("/r/unreachable")
    assert browser.eval_js("window.stats") == {"push": 1, "disconnected": 1}
    ex.expect_text(ROOT, "route /r/start")
    assert [w["op"] for w in browser.wait_ledger()].count("goto") == 1
