"""Report time inside the POST handler via Server-Timing. No cross-clock subtraction."""

import sys
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

import latency


def measure(path, version):
    class TimedServer(latency.lab.LoopbackHTTPServer):
        def __init__(self, address, handler):
            class TimedHandler(handler):
                protocol_version = version

                def do_POST(self):  # noqa: N802
                    self.started = perf_counter_ns()
                    super().do_POST()

                def end_headers(self):
                    if self.command == "POST":
                        ms = (perf_counter_ns() - self.started) / 1e6
                        self.send_header("Server-Timing", f"handler;dur={ms:.4f}")
                    super().end_headers()

            super().__init__(address, TimedHandler)

    extra = """handler:e.serverTiming.find(m=>m.name==="handler").duration,
        connect:e.connectEnd-e.connectStart,"""
    monitor = latency.TIMES.replace("return {start:", "return {" + extra + "start:")
    with (
        patch.object(latency.lab, "LoopbackHTTPServer", TimedServer),
        patch.object(latency, "TIMES", monitor),
    ):
        latency.measure(path)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    measure(Path(sys.argv[1]), sys.argv[2])
