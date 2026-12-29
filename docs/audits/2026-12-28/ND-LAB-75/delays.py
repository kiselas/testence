"""Navigation and fresh text reads on a loopback page with a replaced output."""

import json
import os
import random
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from statistics import median
from unittest.mock import patch

from playwright.sync_api import Error

from testence.engine import Target, playwright_cdp

TARGET = Target("testid", "message")
DELAYS = [0, 40, 90, 120, 165, 240]
SIZES = [3, 1000]
N = 10
OUTPUT = '<output data-testid="message">Pending</output>'


def html(size, case):
    start = "<!doctype html>" + "<button>Dish</button>" * size
    if case == "hidden":
        return start + OUTPUT.replace("Pending", "<span hidden>Pending</span>").replace(
            "<output ", '<output style="display:block;height:20px" '
        )
    if case == "double":
        return start + OUTPUT + OUTPUT
    if case == "absent":
        return start + OUTPUT.replace("Pending", "Pending 2")
    if case == "0":
        return start + OUTPUT
    return (
        start
        + OUTPUT.replace("Pending", "Waiting")
        + f"""
    <script>
    setTimeout(() => {{
      const old = document.querySelector("output");
      const next = old.cloneNode();
      next.textContent = "Pending";
      old.replaceWith(next);
    }}, {int(case)});
    </script>"""
    )


class Handler(BaseHTTPRequestHandler):
    urls = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        _, size, case, token = self.path.split("/")
        self.urls.append(self.path)
        body = html(int(size), case).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def measure(engine, size, case, arm):
    original = engine._wait_for_visibility
    candidate = playwright_cdp.wait_text_candidate
    probes = []
    results = []

    def choose(*args, **kwargs):
        assert kwargs["first_text"]
        kwargs["first_text"] = bool(arm)
        return original(*args, **kwargs)

    def observe(locator, timeout):
        probes.append(timeout)
        try:
            result = candidate(locator, timeout)
        except playwright_cdp.PlaywrightTimeoutError:
            results.append("timeout")
            raise
        except Error as exc:
            assert "strict mode violation" in str(exc)
            results.append("ambiguous")
            raise
        results.append("ok")
        return result

    url = f"/{size}/{case}/{len(Handler.urls)}"
    engine.reset_taps()
    start = time.perf_counter_ns()
    engine.goto(url)
    assert engine.render_probe_due()
    engine.skip_render_probe()
    with (
        patch.object(engine, "_wait_for_visibility", choose),
        patch.object(playwright_cdp, "wait_text_candidate", observe),
    ):
        before = time.perf_counter_ns()
        try:
            engine.expect_text(TARGET, "Pending", timeout_ms=900 if case.isdigit() else 550)
        except Error as exc:
            assert case == "double" and "strict mode violation" in str(exc)
            status = "ambiguous"
        except AssertionError as exc:
            assert case in {"hidden", "absent"} and "expected text" in str(exc)
            status = "timeout"
        else:
            assert case.isdigit()
            status = "ok"
        after = time.perf_counter_ns()
    if status == "ok":
        fp = engine.element_fingerprint(TARGET)
        assert fp["text"] == "Pending" and fp["testid"] == "message"
    stop = time.perf_counter_ns()
    assert Handler.urls[-1] == url
    assert probes[0] == (99 if arm else 15)
    assert [r["op"] for r in engine.wait_ledger()] == [
        "goto",
        "wait_until_rendered(skipped)",
        "expect_text",
    ]
    assert engine.wait_ledger()[-1]["ok"] == (status == "ok")
    assert results == ["timeout"] * (len(probes) - 1) + [status]
    if status == "ambiguous" and arm:
        assert len(probes) == 1
    return dict(
        status=status,
        windows=probes,
        results=results,
        read=(after - before) / 1e6,
        cycle=(stop - start) / 1e6,
    )


def exercise(root, engine):
    matrix = [(n, str(delay)) for n in SIZES for delay in DELAYS]
    rows = []
    for i in range(-1, N):
        random.Random(i + 180).shuffle(matrix)
        for size, case in (
            matrix
            if i >= 0
            else matrix + [(s, f) for s in SIZES for f in ("hidden", "absent", "double")]
        ):
            pair = {}
            for arm in [0, 1][:: (-1 if i % 2 else 1)]:
                pair[arm] = measure(engine, size, case, arm)
            rows.append(dict(size=size, case=case, i=i, pair=pair))
            with (root / "delay.jsonl").open("a") as out:
                print(json.dumps(rows[-1]), file=out)
    assert len(Handler.urls) == 2 * len(rows) == len(set(Handler.urls))
    print("verified", len(Handler.urls))
    for size, case in sorted(matrix, key=lambda v: (v[0], int(v[1]))):
        data = [r["pair"] for r in rows if r["i"] >= 0 and r["size"] == size and r["case"] == case]
        assert len(data) == N
        for key in ("read", "cycle"):
            a, b = [[r[arm][key] for r in data] for arm in (0, 1)]
            diff = [y - x for x, y in zip(a, b, strict=True)]
            print(
                size,
                case,
                key,
                *(round(median(v), 2) for v in (a, b, diff)),
                sum(v < 0 for v in diff),
            )


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1])
    folder.mkdir()
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        engine = playwright_cdp.PlaywrightCdpEngine(
            base_url=f"http://127.0.0.1:{server.server_port}",
            headed=False,
            debug_port=0,
            browser_channel="chromium-headless-shell",
        )
        engine.defer_render_probe = True
        try:
            engine.start()
            exercise(folder, engine)
        finally:
            server.shutdown()
            thread.join()
            engine.stop()
