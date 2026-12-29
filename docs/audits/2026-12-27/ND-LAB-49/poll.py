"""Isolate loopback server shutdown after exactly one complete response."""

import json
import statistics
import sys
import threading
import time
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from testence.loopback import LoopbackHTTPServer


def sample(interval, pause):
    calls = []
    ticks = []
    times = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            calls.append(self.path)
            self.send_response(200)
            self.send_header("Content-Length", "5")
            self.end_headers()
            self.wfile.write(b"hello")

        def log_message(self, *args):
            pass

    class Probe(LoopbackHTTPServer):
        def service_actions(self):
            ticks.append(time.perf_counter())
            super().service_actions()

    with Probe(("127.0.0.1", 0), Handler) as server:

        def serve():
            start = time.thread_time_ns()
            if interval is None:
                server.serve_forever()
            else:
                server.serve_forever(interval)
            times["cpu_ms"] = (time.thread_time_ns() - start) / 1e6

        thread = threading.Thread(target=serve)
        begin = time.perf_counter()
        thread.start()
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        try:
            connection.request("GET", "/proof")
            response = connection.getresponse()
            assert response.status == 200 and response.read() == b"hello"
            received = time.perf_counter()
            if pause:
                time.sleep(pause)
        finally:
            connection.close()
            stop = time.perf_counter()
            server.shutdown()
            thread.join(5)
        end = time.perf_counter()
        assert calls == ["/proof"] and not thread.is_alive()
        return dict(
            interval=interval,
            pause=pause,
            wakes=len(ticks),
            first_ms=(received - begin) * 1000,
            shutdown_ms=(end - stop) * 1000,
            elapsed_ms=(end - begin) * 1000,
            **times,
        )


def measure(path):
    intervals = [None, 0.05]
    rows = []
    for i in range(12):
        for interval in intervals[:: (-1 if i % 2 else 1)]:
            rows.append(sample(interval, [0, 0.04, 0.18][i % 3]))
    for interval in intervals:
        group = [r for r in rows if r["interval"] == interval]
        print(
            interval,
            "median",
            *(
                round(statistics.median(r[k] for r in group), 3)
                for k in ("first_ms", "shutdown_ms", "elapsed_ms")
            ),
            "total shutdown",
            round(sum(r["shutdown_ms"] for r in group), 3),
        )
        idle = sample(interval, 3)
        print("idle", idle)
        rows.append(idle)
    path.write_text(json.dumps(rows, indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    measure(Path(sys.argv[1]))
