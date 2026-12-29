"""Two real contexts, one shared route, two independent statuses. Run locally."""

from __future__ import annotations

import json
import statistics
import tempfile
import threading
import time
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from testence.dsl.steps import Actions
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence.writer import EvidenceWriter
from testence.loopback import LoopbackHTTPServer
from testence.signals import NetworkSignals

HTML = b"""<!doctype html><link rel="icon" href="data:,">
<button onclick="call('/api/events'+location.search)">Send</button>
<button onclick="call('/api/card?PRIVATE')">Logout</button><output></output>
<script>async function call(path) {
const response = await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},body:'{"v":"PRIVATE"}'});
await response.text();
document.querySelector("output").textContent=String(response.status);
}</script>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, code, body, mime):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.send(200, HTML, "text/html")

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        status = {
            "/api/events?PRIVATE=operator": 202,
            "/api/events?PRIVATE=guest": 422,
            "/api/card?PRIVATE": 401,
        }
        self.send(status[self.path], b'{"v":"PRIVATE"}', "application/json")


def trial(origin, main, guest, path, enabled):
    main.reset_taps()
    guest.reset_taps()
    writer = EvidenceWriter(path, deferred=True)
    ex = Actions(main, writer, "case")
    start = time.perf_counter_ns()
    try:
        with ExitStack() as stack:
            if enabled:
                signals = NetworkSignals(
                    {origin + "/api/events": "batch", origin + "/api/card": "card"}
                )
                stack.enter_context(signals.watch("operator", main))
                stack.enter_context(signals.watch("guest", guest))
            for role, engine, action, code in (
                ("operator", main, "send", 202),
                ("guest", guest, "send", 422),
                ("guest", guest, "logout", 401),
            ):
                ex.engine = engine
                if action == "send":
                    ex.goto("/?PRIVATE=" + role)
                with signals.step(ex, action) if enabled else ex.step(role + "." + action):
                    ex.click(Target("role", "button", name=action.title()))
                    ex.expect_text(Target("css", "output"), str(code))
            before = time.perf_counter_ns()
        payload = json.dumps(signals.report()) if enabled else ""
        end = time.perf_counter_ns()
        if enabled:
            assert "PRIVATE" not in payload and origin not in payload
            roles = json.loads(payload)["roles"]
            assert all(r["limit_hits"] == 0 for r in roles.values())
            assert roles["operator"]["issues"] == []
            assert [
                (r["step"], r["route"], r["status"], r["mocked"]) for r in roles["guest"]["issues"]
            ] == [("guest.send", "batch", 422, False), ("guest.logout", "card", 401, False)]
        assert [r.status for r in main.network_log() if r.method == "POST"] == [202]
        assert [r.status for r in guest.network_log() if r.method == "POST"] == [422, 401]
        return (end - start) / 1e6, (end - before) / 1e6, len(payload)
    finally:
        writer.close()


def main():
    with ExitStack() as stack:
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        server = stack.enter_context(LoopbackHTTPServer(("127.0.0.1", 0), Handler))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        stack.callback(thread.join)
        stack.callback(server.shutdown)
        origin = f"http://127.0.0.1:{server.server_port}"
        engine = PlaywrightCdpEngine(
            origin, headed=False, browser_channel="chromium", capture_network_bodies=True
        )
        engine.start()
        stack.callback(engine.stop)
        guest = engine.sibling()
        stack.callback(guest.stop)
        metrics = []
        for i in range(11):
            pair = {}
            for enabled in [False, True] if i % 2 == 0 else [True, False]:
                pair[enabled] = trial(origin, engine, guest, root / f"{i}-{enabled}", enabled)
            if i:
                metrics.append([pair[False][0], *pair[True]])
        print("baseline_ms, watched_ms, snapshot_json_ms, bytes", metrics)
        print("median", [statistics.median(c) for c in zip(*metrics, strict=True)])
        print("paired median delta", statistics.median(b - a for a, b, *_ in metrics))


if __name__ == "__main__":
    main()
