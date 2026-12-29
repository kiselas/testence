"""Untimed checks of the local synthetic fixture only. Retain counts, never received markup."""

import json
import os
import sys
import threading
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from tempfile import TemporaryDirectory

from delivery import MODES, monitor
from orders_http import page as catalog
from pages import LoopbackHTTPServer, trial


def compare_body(expected, received):
    return dict(
        same=received == expected, bytes=len(received), tags=received.lower().count(b"<script")
    )


def sources(root):
    payload = {
        f"/{n}.html?i=0": ((root / f"{n}.html").read_bytes(), n, 0, "text/html; charset=utf-8")
        for n in trial.SIZES
    }
    html = catalog("marked").replace("CAPTURE", "true ").replace("EAGER", "true ").encode()
    payload["/form"] = (html, 101, 1, "text/html")
    return payload


def probe(root, mode):
    payload = sources(root)
    records = []
    denied = []
    result = []

    class TestPage(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            body, _, _, kind = payload[self.path]
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    engine = trial.PlaywrightCdpEngine(headed=False, debug_port=0)
    with LoopbackHTTPServer(("127.0.0.1", 0), monitor(TestPage, mode, records)) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            engine.start()
            page = engine.native_page()
            base = f"http://127.0.0.1:{server.server_port}"
            allowed = {base + k for k in payload} | {base + "/favicon.ico"}

            def guard(route):
                if route.request.url in allowed and route.request.method == "GET":
                    route.continue_()
                else:
                    denied.append(route.request.resource_type == "script")
                    route.abort()

            page.context.route("**/*", guard)
            for target, (body, buttons, scripts, kind) in payload.items():
                conn = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
                try:
                    conn.request("GET", target)
                    response = conn.getresponse()
                    assert response.status == 200
                    direct = compare_body(body, response.read())
                finally:
                    conn.close()
                before = len(denied)
                response = page.goto(base + target)
                assert response.status == 200 and page.url == base + target
                browser = compare_body(body, response.body())
                counts = page.evaluate("""()=>[document.scripts.length,
                    Array.from(document.scripts).filter(s=>s.hasAttribute('src')).length,
                    document.querySelectorAll('button').length]""")
                assert counts[2] == buttons
                result.append(
                    dict(
                        mode=mode,
                        buttons=counts[2],
                        original=len(body),
                        expected_scripts=scripts,
                        direct=direct,
                        browser=browser,
                        scripts=counts[0],
                        linked=counts[1],
                        denied=len(denied) - before,
                        denied_scripts=sum(denied[before:]),
                    )
                )
        finally:
            try:
                engine.stop()
            finally:
                server.shutdown()
                thread.join()
    assert [r["path"] for r in records] == [k for k in payload for _ in range(2)]
    return result


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    if len(sys.argv) != 1:
        raise SystemExit("Run integrity.py without arguments for a new synthetic fixture")
    assert compare_body(b"abc", b"abd")["same"] is False
    assert compare_body(b"abc", b"abc<SCRIPT>").get("tags") == 1
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        trial.inputs(folder)
        items = [r for mode in MODES for r in probe(folder, mode)]
    for item in items:
        print(json.dumps(item))
    if not all(
        r["browser"]["same"]
        and r["direct"]["same"]
        and r["scripts"] == r["expected_scripts"]
        and not r["linked"]
        and not r["denied"]
        for r in items
    ):
        raise SystemExit(2)
