"""S8-336. Compare fixture teardown with the unmodified long-running server."""

from __future__ import annotations

import json
import sys
import threading
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from statistics import median

from testence.loopback import LoopbackHTTPServer

# One real HTTP request. No extra client or self-connection at shutdown.
CASES = {"stdlib": 0.500, "explicit100": 0.100, "fixture": 0.025, "explicit5": 0.005}
NS = 1_000_000


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):  # noqa: N802
        self.server.requests.append(self.path)
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")


class Server(LoopbackHTTPServer):
    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.accepted = 0
        self.requests = []
        self.errors = []
        self.wakes = []
        self.first = threading.Event()
        self.done = threading.Event()

    def get_request(self):
        accepted = super().get_request()
        self.accepted += 1
        return accepted

    def handle_error(self, request, client_address):
        self.errors.append(type(sys.exc_info()[1]).__name__)
        super().handle_error(request, client_address)

    def shutdown_request(self, request):
        super().shutdown_request(request)
        self.done.set()

    def service_actions(self):
        # The first iteration accepted the only request. Subsequent
        # iterations on this idle listener are poll wakeups.
        self.wakes.append(time.perf_counter_ns())
        self.cpu = time.thread_time_ns()
        if len(self.wakes) == 1:
            self.listener = threading.current_thread()
            self.start_cpu = self.cpu
            self.first.set()


@contextmanager
def original(server):
    with server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield
        finally:
            server.shutdown()
            thread.join()


def sample(case, idle):
    server = Server()
    if case == "stdlib":
        context = original(server)
    elif case == "fixture":
        context = server.serving_fixture()
    else:
        context = server.serving_fixture(poll_interval=CASES[case])
    start = time.perf_counter_ns()
    with context:
        client = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        try:
            client.request("GET", "/probe")
            with client.getresponse() as response:
                assert response.status == 200 and response.read() == b"ok"
        finally:
            client.close()
        assert server.first.wait(5) and server.done.wait(5)
        begin = time.perf_counter_ns()
        cpu = time.process_time_ns()
        if idle:
            time.sleep(idle)
        process_ms = (time.process_time_ns() - cpu) / NS
        stop = time.perf_counter_ns()
    finish = time.perf_counter_ns()
    assert server.accepted == 1 and server.requests == ["/probe"] and not server.errors
    assert server.fileno() == -1 and not server.listener.is_alive()
    intervals = [(b - a) / NS for a, b in zip(server.wakes, server.wakes[1:])]
    return dict(
        case=case,
        idle=idle,
        idle_ms=(stop - begin) / NS,
        stop_ms=(finish - stop) / NS,
        total_ms=(finish - start) / NS,
        wakeups=sum(begin <= t < stop for t in server.wakes[1:]),
        intervals_ms=intervals,
        process_idle_ms=process_ms,
        listener_ms=(server.cpu - server.start_cpu) / NS,
        accepted=server.accepted,
    )


def report(samples):
    for case in CASES:
        short = [s for s in samples if s["case"] == case and not s["idle"]]
        long = [s for s in samples if s["case"] == case and s["idle"]]
        assert len(short) == 12 and len(long) == 4
        gaps = [v for s in long for v in s["intervals_ms"]]
        seconds = sum(s["idle_ms"] for s in long) / 1000
        wakes = sum(s["wakeups"] for s in long)
        print(
            case,
            "short stop",
            round(median(s["stop_ms"] for s in short), 3),
            "short total",
            round(sum(s["total_ms"] for s in short), 3),
            "long stop",
            round(median(s["stop_ms"] for s in long), 3),
            "idle s",
            round(seconds, 3),
            "wakeups",
            wakes,
            "per sec",
            round(wakes / seconds, 2),
            "gap",
            round(median(gaps), 3),
            "listener cpu ms",
            round(sum(s["listener_ms"] for s in long), 3),
            "process idle cpu ms",
            round(sum(s["process_idle_ms"] for s in long), 3),
        )
    print("verified", len(samples), "accepted", sum(s["accepted"] for s in samples))


def run(path):
    order = list(CASES)
    samples = []
    with path.open("x", encoding="utf-8") as file:
        for i in range(12):
            # Rotate every variant through each place, including the longer runs.
            offset = i % 4
            for key in order[offset:] + order[:offset]:
                samples.append(sample(key, 0))
            if i % 3 == 0:
                for key in order[offset:] + order[:offset]:
                    samples.append(sample(key, (2.08, 2.21, 2.34, 2.47)[offset]))
        json.dump(samples, file)
    report(samples)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    run(Path(sys.argv[1]))
