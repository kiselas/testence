"""Check synthetic HTTP response bytes and Chromium DOM before local benchmarks."""

from __future__ import annotations

import argparse
import json
import sys
import threading
from contextlib import closing, contextmanager
from dataclasses import dataclass
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from testence.loopback import LoopbackHTTPServer  # noqa: E402

SIZES = (3, 1000)
CHANNELS = ("chromium", "chromium-headless-shell")


def document(size: int) -> bytes:
    # Canonical serialization makes an exact DOM comparison possible without
    # deriving the expected page from what the browser received.
    return (
        '<!DOCTYPE html><html><head><meta charset="utf-8"><link rel="icon" href="data:,">'
        "<title>Local probe</title></head><body><main>"
        + "".join(f'<button type="button">Item {i}</button>' for i in range(size))
        + "</main></body></html>"
    ).encode()


@dataclass
class Traffic:
    served: int = 0
    allowed: int = 0
    blocked: int = 0
    unexpected: int = 0


@contextmanager
def serve(body: bytes, traffic: Traffic):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path != "/probe":
                traffic.unexpected += 1
                self.send_error(404)
                return
            traffic.served += 1
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

    class Server(LoopbackHTTPServer):
        def handle_error(self, request, client_address):
            # Do not log request details on a broken connection.
            traffic.unexpected += 1

    with Server(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def guard(route, url, traffic):
    request = route.request
    if (
        traffic.allowed == 0
        and request.url == url
        and request.method == "GET"
        and request.resource_type == "document"
        and request.is_navigation_request()
    ):
        traffic.allowed += 1
        route.continue_()
    else:
        traffic.blocked += 1
        route.abort()


def probe(browser, size: int):
    expected = document(size)
    traffic = Traffic()
    with serve(expected, traffic) as port:
        url = f"http://127.0.0.1:{port}/probe"
        with closing(HTTPConnection("127.0.0.1", port, timeout=10)) as conn:
            conn.request("GET", "/probe")
            direct = conn.getresponse()
            direct_bytes = direct.read()
        # This is a static fixture. Do not execute code added to the response.
        context = browser.new_context(java_script_enabled=False, service_workers="block")
        try:
            context.route("**/*", lambda route: guard(route, url, traffic))
            page = context.new_page()
            response = page.goto(url)
            if response is None:
                raise RuntimeError("Missing document response")
            browser_bytes = response.body()
            dom = page.content()
            scripts = page.locator("script").count()
            buttons = page.locator("button").count()
            destination = page.url == response.url == url
        finally:
            context.close()
    checks = {
        "direct": direct.status == 200 and direct_bytes == expected,
        "browser": destination and response.status == 200 and browser_bytes == expected,
        "dom": dom == expected.decode() and buttons == size and scripts == 0,
        "requests": traffic == Traffic(served=2, allowed=1),
    }
    return {
        "size": size,
        "checks": checks,
        "expected_bytes": len(expected),
        "direct_bytes": len(direct_bytes),
        "browser_bytes": len(browser_bytes),
        "buttons": buttons,
        "scripts": scripts,
        "served": traffic.served,
        "allowed": traffic.allowed,
        "blocked": traffic.blocked,
        "unexpected": traffic.unexpected,
    }


def check(channel: str) -> int:
    """Emit one bounded report. Never forward browser, socket or page error text."""
    rows = []
    stage = "launch"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                channel=channel, headless=True, args=["--remote-debugging-port=0"]
            )
            try:
                for size in SIZES:
                    stage = "probe"
                    rows.append(probe(browser, size))
                stage = "close"
            finally:
                browser.close()
        if [row["size"] for row in rows] != list(SIZES):
            raise RuntimeError("Incomplete series")
        ok = all(
            row["checks"] == dict(direct=True, browser=True, dom=True, requests=True)
            for row in rows
        )
    except Exception:
        print(json.dumps({"status": "error", "stage": stage, "samples": rows}))
        return 1
    print(json.dumps({"status": "ok" if ok else "mismatch", "channel": channel, "samples": rows}))
    return 0 if ok else 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", choices=CHANNELS, default="chromium")
    raise SystemExit(check(parser.parse_args().channel))
