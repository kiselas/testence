"""Measure MCP click/observation latency on a synthetic polling page.

This is a local, single-host diagnostic, not a portable performance threshold.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from testence.loopback import LoopbackHTTPServer
from testence.mcp import McpServer

EXPECTED = "Saved exactly"
BUTTON = {"kind": "role", "value": "button", "name": "Save", "exact": True}
RESULT = {"kind": "css", "value": "#result"}
ARMS = ("settle", "wait", "fixed")
DELAYS = (0, 50, 180)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        request = urlsplit(self.path)
        if request.path == "/poll":
            body = b"ok"
            content_type = "text/plain"
        else:
            query = parse_qs(request.query)
            delay = int(query.get("delay", ["0"])[0])
            value = "Wrong result" if query.get("defect") == ["1"] else EXPECTED
            body = f"""<!doctype html><html><body>
<button id="save">Save</button><div id="result">Pending</div>
<script>
window.clickCount = 0;
setInterval(() => fetch('/poll?tick=' + Date.now(), {{cache:'no-store'}}), 120);
document.querySelector('#save').addEventListener('click', () => {{
  window.clickCount++;
  setTimeout(() => {{ document.querySelector('#result').textContent = {json.dumps(value)}; }}, {delay});
}});
</script></body></html>""".encode()
            content_type = "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def call(server, name, arguments):
    start = time.perf_counter()
    response = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
    )
    elapsed = (time.perf_counter() - start) * 1000
    if response is None or "error" in response:
        raise RuntimeError(f"{name} RPC error: {response}")
    result = response["result"]
    content = result["content"][0]["text"]
    if result.get("isError"):
        raise RuntimeError(f"{name}: {content}")
    return json.loads(content), elapsed


def evaluate(server, expression):
    start = time.perf_counter()
    result = server._session().eval_js(expression)
    return result, (time.perf_counter() - start) * 1000


def sample(server, arm, delay, *, defect=False, wait_timeout=3000):
    row = {
        "arm": arm,
        "delay_ms": delay,
        "defect": defect,
        "ok": False,
        "timings_ms": {},
        "errors": [],
    }
    times = row["timings_ms"]
    try:
        snapshot, times["snapshot"] = call(
            server,
            "testence_snapshot",
            {"url": f"/?delay={delay}&defect={int(defect)}", "settle": arm == "settle"},
        )
        row["map_ok"] = all(word in snapshot["aria"] for word in ("Save", "Pending"))
        if not row["map_ok"]:
            row["errors"].append("initial state missing from snapshot")
        start = time.perf_counter()
        click_args = {"target": BUTTON}
        if arm != "settle":
            click_args["settle"] = False
        _, times["click"] = call(server, "testence_click", click_args)
        if arm == "wait":
            try:
                _, times["observe"] = call(
                    server,
                    "testence_wait",
                    {
                        "target": RESULT,
                        "state": "text",
                        "text": EXPECTED,
                        "timeout_ms": wait_timeout,
                    },
                )
                row["equality"] = True
            except Exception as exc:
                times["observe"] = (time.perf_counter() - start) * 1000 - times["click"]
                row["equality"] = False
                row["observation_error"] = str(exc)
        elif arm == "fixed":
            observed, times["observe"] = evaluate(
                server,
                """() => new Promise(resolve =>
                setTimeout(() => resolve(document.querySelector('#result').textContent), 250))""",
            )
            row["actual"] = observed
            row["equality"] = observed == EXPECTED
        else:
            observed, times["observe"] = evaluate(
                server, "() => document.querySelector('#result').textContent"
            )
            row["actual"] = observed
            row["equality"] = observed == EXPECTED
        times["total"] = (time.perf_counter() - start) * 1000
        times["with_snapshot"] = times["snapshot"] + times["total"]
        row["click_count"], times["click_count_check"] = evaluate(server, "() => window.clickCount")
        if row["click_count"] != 1:
            row["errors"].append("expected exactly one click")
        if not row["equality"]:
            row["errors"].append("exact result equality failed")
        row["ok"] = not row["errors"]
    except Exception as exc:
        row["errors"].append(f"{type(exc).__name__}: {exc}")
    row["timings_ms"] = {key: round(value, 3) for key, value in times.items()}
    return row


def percentile(values, p):
    ordered = sorted(values)
    position = (len(ordered) - 1) * p
    lo = int(position)
    hi = min(lo + 1, len(ordered) - 1)
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * (position - lo), 3)


def summarize(samples):
    result = {}
    for arm in ARMS:
        rows = [s for s in samples if s["arm"] == arm]
        good = [s for s in rows if s["ok"]]
        timings = {}
        for name in ("snapshot", "click", "observe", "total", "with_snapshot"):
            values = [s["timings_ms"][name] for s in good if name in s["timings_ms"]]
            if values:
                timings[name] = {
                    "p50_ms": round(statistics.median(values), 3),
                    "p95_ms": percentile(values, 0.95),
                }
        result[arm] = {
            "samples": len(rows),
            "successes": len(good),
            "errors": len(rows) - len(good),
            "timings": timings,
        }
    return result


def benchmark(pairs, output):
    result = {
        "schema": "testence/realtime-latency/1",
        "pairs": pairs,
        "delays_ms": list(DELAYS),
        "samples": [],
        "controls": {},
        "ok": False,
        "environment": {"python": platform.python_version(), "platform": platform.platform()},
        "method": "fresh navigation per sample; rotating order; one click; exact result",
        "errors": [],
    }
    output.parent.mkdir(parents=True, exist_ok=True)

    def save():
        output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    http = LoopbackHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        with tempfile.TemporaryDirectory(prefix="testence-realtime-") as temporary:
            project = Path(temporary)
            (project / "testence.json").write_text(
                json.dumps({"base_url": f"http://127.0.0.1:{http.server_port}", "auth": "none"}),
                encoding="utf-8",
            )
            server = McpServer(project)
            try:
                for pair in range(pairs):
                    for delay in DELAYS:
                        offset = (pair + DELAYS.index(delay)) % len(ARMS)
                        for arm in ARMS[offset:] + ARMS[:offset]:
                            row = sample(server, arm, delay)
                            row["pair"] = pair + 1
                            result["samples"].append(row)
                            result["summary"] = summarize(result["samples"])
                            save()
                negative = sample(server, "wait", 50, defect=True, wait_timeout=700)
                negative["actual_after_wait"], negative["postcheck_ms"] = evaluate(
                    server, "() => document.querySelector('#result').textContent"
                )
                error = negative.get("observation_error", "").lower()
                negative["control_ok"] = (
                    negative.get("equality") is False
                    and negative.get("click_count") == 1
                    and negative["actual_after_wait"] == "Wrong result"
                    and ("timeout" in error or "timed out" in error)
                )
                fixed = sample(server, "fixed", 1200)
                try:
                    _, fixed["eventual_wait_ms"] = call(
                        server,
                        "testence_wait",
                        {"target": RESULT, "state": "text", "text": EXPECTED, "timeout_ms": 3000},
                    )
                    fixed["eventually_matched"] = True
                except Exception as exc:
                    fixed["eventually_matched"] = False
                    fixed["eventual_error"] = str(exc)
                fixed["control_ok"] = (
                    fixed.get("equality") is False
                    and fixed.get("actual") == "Pending"
                    and fixed.get("click_count") == 1
                    and fixed["eventually_matched"]
                )
                result["controls"] = {"defect_wait": negative, "long_delay_fixed": fixed}
                result["ok"] = (
                    all(s["ok"] for s in result["samples"])
                    and negative["control_ok"]
                    and fixed["control_ok"]
                )
            finally:
                server.close()
    except Exception as exc:
        result["errors"].append(f"{type(exc).__name__}: {exc}")
    finally:
        http.shutdown()
        http.server_close()
        thread.join(timeout=5)
        save()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=int, default=12)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.pairs < 1:
        parser.error("--pairs must be positive")
    result = benchmark(args.pairs, args.output.resolve())
    print(
        json.dumps(
            {
                "ok": result["ok"],
                "summary": result.get("summary"),
                "controls": result["controls"],
                "errors": result["errors"],
            },
            indent=2,
        )
    )
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
