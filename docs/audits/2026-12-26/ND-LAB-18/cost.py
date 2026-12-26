"""Measure strict JSON overhead on valid changing reads, with no response reuse."""

import json
import threading
from http.server import BaseHTTPRequestHandler
from statistics import median, quantiles
from time import perf_counter_ns
from timeit import timeit
from unittest.mock import patch

from testence import oracle
from testence.api import ApiClient
from testence.engine import NetRecord
from testence.loopback import LoopbackHTTPServer


def compare(size):
    expected = {f"unit{i}": "шт" for i in range(size)}
    state = oracle.ExpectedState.fields("units saved", expected)
    sequence = 0

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def log_message(self, *_):
            pass

        def do_GET(self):  # noqa: N802
            nonlocal sequence
            assert self.path == "/state" and self.headers["Cache-Control"] == "no-cache"
            sequence += 1
            body = json.dumps({**expected, "revision": sequence}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    timings = [[], []]
    seen = 0
    decoders = (json.loads, oracle.decode_evidence)
    with LoopbackHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.025,), daemon=True)
        thread.start()
        try:
            with ApiClient(f"http://127.0.0.1:{server.server_port}") as api:

                def read():
                    return api.get_fresh("/state")

                for i in range(-2, 100):
                    for arm in (i % 2, 1 - i % 2):
                        with patch.object(oracle, "decode_evidence", decoders[arm]):
                            start = perf_counter_ns()
                            result = oracle.observe_expected_state(read, state, deadline_ms=0)
                            elapsed = (perf_counter_ns() - start) / 1000
                        seen += 1
                        assert result.outcome == "passed" and result.attempts == 1
                        assert result.actual == {**expected, "revision": seen}
                        if i >= 0:
                            timings[arm].append(elapsed)
        finally:
            server.shutdown()
            thread.join()
    assert sequence == seen == 204
    a, b = timings
    print(
        size,
        seen,
        "median/p95 us",
        [
            (round(median(t), 1), round(quantiles(t, n=20, method="inclusive")[-1], 1))
            for t in timings
        ],
        "paired delta us",
        round(median(y - x for x, y in zip(a, b, strict=True)), 1),
    )


def creation(size):
    expected = {f"unit{i}": "шт" for i in range(size)}
    record = NetRecord("POST", "/save", 201, 0, 1, response_body=json.dumps(expected))

    def previous():
        if record.json_body() in (None, "", [], {}):
            return None
        return record.json_body()

    def current():
        if (value := oracle._creation_value(record)) in (None, "", [], {}):
            return None
        return value

    assert previous() == current() == expected
    times = [[], []]
    for i in range(20):
        for arm in (i % 2, 1 - i % 2):
            times[arm].append(timeit((previous, current)[arm], number=100) * 1e4)
    print(size, "creation median us", [round(median(t), 2) for t in times])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for n in (2, 100):
        compare(n)
        creation(n)
