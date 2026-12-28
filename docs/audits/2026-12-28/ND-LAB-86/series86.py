"""Separate loopback send, Playwright response capture and the enclosing wait."""

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-83"))
import series83  # noqa: E402

REV = "f8b2c3ac8f9d2960f2a4e95c2b78a8f0e37c1193"
ARMS = ("base", "nodelay")


def child(path, project, arm):
    sys.path.insert(0, str(project / "bench"))
    import persistence_proof as bench

    import testence

    assert Path(testence.__file__).resolve().parent.parent == project / "src"
    serve = {}
    bench.FORM_OBSERVER += "\n" + (HERE / "observe86.py").read_text(encoding="utf-8")

    class Timed(bench.Handler):
        def do_POST(self):
            assert self.path.startswith("/api/save/")
            variant = self.path.rsplit("/", 1)[1]
            if arm == "nodelay":
                self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            opt = self.connection.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY)
            self.headers_done = None
            start = time.perf_counter_ns()
            super().do_POST()
            end = time.perf_counter_ns()
            with self.server.lock:
                assert variant not in serve
                serve[variant] = dict(start=start, headers=self.headers_done, end=end, flag=opt)

        def end_headers(self):
            super().end_headers()
            if self.command == "POST":
                self.headers_done = time.perf_counter_ns()

    result = bench.run(
        path, bench.VALID, channel=series83.CHANNEL, handler=Timed, check_integrity=True
    )
    assert result["results"] == dict.fromkeys(bench.VALID, "verified")
    assert result["form_checks"] == 4 and result["pytest"] == result["quality"] == 0
    assert set(serve) == set(bench.VALID)
    assert {row["flag"] for row in serve.values()} == {int(arm == "nodelay")}
    (path / "server.json").write_text(json.dumps(serve))


def series(root, pilot):
    series83.BASE = REV
    series83.archive(root, REV)
    project = root / "base"
    for i in range(1 if pilot else 6):
        for arm in ARMS[:: 1 if i % 2 == 0 else -1]:
            path = root / f"p{i}-{arm}"
            with path.with_suffix(".log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    [sys.executable, "-B", __file__, str(path), "child", str(project), arm],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=300,
                    env=dict(os.environ, PYTHONPATH=str(project / "src")),
                )
                elapsed = time.perf_counter() - start
            (path / "external.json").write_text(json.dumps(elapsed))
            print(path.name, round(elapsed, 4), flush=True)


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    if mode == "child":
        child(root, Path(sys.argv[3]), sys.argv[4])
    else:
        assert mode in ("pilot", "series")
        series(root, mode == "pilot")
