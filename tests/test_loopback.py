from __future__ import annotations

import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from testence.loopback import LoopbackHTTPServer

ROOT = Path(__file__).resolve().parents[1]


class _Hello(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):  # noqa: N802
        self.send_response(200)
        self.send_header("Content-Length", "5")
        self.end_headers()
        self.wfile.write(b"hello")


def _no_reverse_lookup(monkeypatch):
    # On a hosted macOS runner the first reverse lookup of 127.0.0.1 takes 35 s.
    def refuse(*_args):
        raise AssertionError("reverse DNS lookup during server bind")

    monkeypatch.setattr(socket, "getfqdn", refuse)


def test_loopback_server_binds_and_serves_without_a_reverse_lookup(monkeypatch):
    _no_reverse_lookup(monkeypatch)
    with LoopbackHTTPServer(("127.0.0.1", 0), _Hello).serving_fixture() as server:
        with urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}/", timeout=5) as r:
            assert r.read() == b"hello"
        assert server.server_name == "127.0.0.1"


def test_long_lived_servers_keep_stdlib_wait_and_shutdown():
    assert LoopbackHTTPServer.serve_forever is ThreadingHTTPServer.serve_forever
    assert LoopbackHTTPServer.shutdown is ThreadingHTTPServer.shutdown


@pytest.mark.parametrize(("options", "expected"), [({}, 0.025), ({"poll_interval": 0.007}, 0.007)])
def test_fixture_joins_on_exception_without_a_wakeup_request(options, expected, monkeypatch):
    observed = []
    original = ThreadingHTTPServer.serve_forever

    def observe(server, poll_interval=0.5):
        observed.append((threading.current_thread(), poll_interval))
        original(server, poll_interval)

    monkeypatch.setattr(ThreadingHTTPServer, "serve_forever", observe)

    class Observed(LoopbackHTTPServer):
        accepted = 0

        def get_request(self):
            self.accepted += 1
            return super().get_request()

    server = Observed(("127.0.0.1", 0), _Hello)
    with pytest.raises(LookupError, match="fixture failed"):
        with server.serving_fixture(**options) as active:
            assert active is server
            with pytest.raises(RuntimeError, match="fresh server"), server.serving_fixture():
                pytest.fail("double start")
            raise LookupError("fixture failed")
    (record,) = observed
    assert not record[0].is_alive()
    assert record[1] == expected
    assert server.accepted == 0
    assert server.fileno() == -1
    with pytest.raises(RuntimeError, match="fresh server"), server.serving_fixture():
        pytest.fail("reused a closed listener")


@pytest.mark.parametrize("poll", [-1, 0, float("inf"), float("nan")])
def test_fixture_rejects_an_invalid_interval_and_closes_the_socket(poll):
    server = LoopbackHTTPServer(("127.0.0.1", 0), _Hello)
    with (
        pytest.raises(ValueError, match="poll_interval"),
        server.serving_fixture(poll_interval=poll),
    ):
        pytest.fail("invalid poll interval")
    assert server.fileno() == -1


def test_fixture_rejects_an_overridden_loop_before_starting_it():
    class Broken(LoopbackHTTPServer):
        def serve_forever(self, poll_interval=0.5):
            raise RuntimeError("never reached the stdlib shutdown handshake")

    server = Broken(("127.0.0.1", 0), _Hello)
    with pytest.raises(TypeError, match="serve_forever"), server.serving_fixture():
        pytest.fail("started an unsupported loop")
    assert server.fileno() == -1


def test_fixture_rejects_an_overridden_shutdown_before_starting_it():
    class Broken(LoopbackHTTPServer):
        def shutdown(self):
            pass

    server = Broken(("127.0.0.1", 0), _Hello)
    with pytest.raises(TypeError, match="shutdown"), server.serving_fixture():
        pytest.fail("started with an unsupported shutdown method")
    assert server.fileno() == -1


def test_fixture_closes_if_the_thread_cannot_start(monkeypatch):
    def fail(_thread):
        raise RuntimeError("thread unavailable")

    server = LoopbackHTTPServer(("127.0.0.1", 0), _Hello)
    monkeypatch.setattr(threading.Thread, "start", fail)
    with pytest.raises(RuntimeError, match="thread unavailable"), server.serving_fixture():
        pytest.fail("started without a listener")
    assert server.fileno() == -1


def test_fixture_keeps_an_accepted_request_alive_and_joins_non_daemon_handlers():
    entered, release, completed = threading.Event(), threading.Event(), threading.Event()
    errors = []
    requests = []

    class Waiting(_Hello):
        def do_GET(self):  # noqa: N802
            requests.append(self.path)
            entered.set()
            assert release.wait(5)
            super().do_GET()
            completed.set()

    class Joining(LoopbackHTTPServer):
        daemon_threads = False

        def handle_error(self, request, client_address):
            errors.append(sys.exc_info()[1])
            super().handle_error(request, client_address)

    server = Joining(("127.0.0.1", 0), Waiting)
    client = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    try:
        with server.serving_fixture():
            try:
                client.request("GET", "/waiting")
                assert entered.wait(5)
                assert not completed.is_set()
            finally:
                release.set()
        assert server.fileno() == -1
        assert not errors and requests == ["/waiting"]
        assert completed.is_set()
        with client.getresponse() as response:
            assert response.status == 200 and response.read() == b"hello"
    finally:
        client.close()


def test_the_stdlib_server_does_the_reverse_lookup_this_module_avoids(monkeypatch):
    _no_reverse_lookup(monkeypatch)
    with pytest.raises(AssertionError, match="reverse DNS lookup"):
        ThreadingHTTPServer(("127.0.0.1", 0), _Hello)  # loopback-exempt: the control case


def test_no_stdlib_server_is_constructed_in_repository_code():
    # A plain http.server bind costs 35 s per process on macOS; keep it out.
    pattern = re.compile(r"(?<![A-Za-z_])(?:Threading)?HTTPServer\(|\"-m\",\s*\"http\.server\"")
    offenders = [
        f"{path.relative_to(ROOT).as_posix()}:{number}"
        for folder in ("src", "tests", "bench", "scripts", "examples")
        for path in sorted((ROOT / folder).rglob("*.py"))
        if "node_modules" not in path.parts
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if pattern.search(line) and "loopback-exempt" not in line
    ]
    assert offenders == []


def test_module_entry_point_serves_a_directory(tmp_path: Path):
    (tmp_path / "index.html").write_bytes(b"<p>static</p>")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen(
        [sys.executable, "-m", "testence.loopback", str(port), "--directory", str(tmp_path)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 10
        while True:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/index.html", timeout=2) as r:
                    assert r.read() == b"<p>static</p>"
                break
            except OSError:
                if time.monotonic() > deadline or process.poll() is not None:
                    raise
                time.sleep(0.05)
    finally:
        process.terminate()
        process.wait(timeout=10)
