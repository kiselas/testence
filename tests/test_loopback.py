from __future__ import annotations

import re
import selectors
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from contextlib import ExitStack
from functools import partial
from http.client import HTTPConnection, RemoteDisconnected
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from testence.loopback import LoopbackHTTPServer, serving_port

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


@pytest.fixture
def port_resources(monkeypatch):
    servers, controls, requests = [], [], []
    bind = LoopbackHTTPServer.server_bind
    accept = LoopbackHTTPServer.get_request
    socketpair = socket.socketpair

    def track_server(server):
        bind(server)
        servers.append(server)

    def track_pair():
        pair = socketpair()
        controls.extend(pair)
        return pair

    def track_accept(server):
        connection = accept(server)
        requests.append(connection[1])
        return connection

    monkeypatch.setattr(LoopbackHTTPServer, "server_bind", track_server)
    monkeypatch.setattr(LoopbackHTTPServer, "get_request", track_accept)
    monkeypatch.setattr(socket, "socketpair", track_pair)
    yield servers, controls, requests
    (server,) = servers
    assert server.fileno() == -1
    assert all(sock.fileno() == -1 for sock in controls)
    if hasattr(server, "listener"):
        assert not server.listener.is_alive()


def test_serving_port_accepts_a_partial_static_handler(tmp_path):
    (tmp_path / "index.html").write_bytes(b"fixture page")
    handler = partial(SimpleHTTPRequestHandler, directory=tmp_path)
    with serving_port(handler) as port:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as response:
            assert response.status == 200 and response.read() == b"fixture page"


def test_serving_port_wakes_without_a_request_on_exception(monkeypatch, port_resources):
    _no_reverse_lookup(monkeypatch)
    servers, controls, requests = port_resources
    waiting = threading.Event()
    ready = []

    class Observe(selectors.DefaultSelector):
        def select(self, timeout=None):
            waiting.set()
            result = super().select(timeout)
            ready.extend(key.fileobj for key, _ in result)
            return result

    monkeypatch.setattr(selectors, "DefaultSelector", Observe)
    with pytest.raises(LookupError, match="aborted"), serving_port(_Hello) as port:
        assert waiting.wait(5)
        assert servers[0].server_address == ("127.0.0.1", port)
        assert len(controls) == 2 and all(sock.fileno() >= 0 for sock in controls)
        raise LookupError("aborted")
    assert ready == [controls[0]]
    assert not requests


@pytest.mark.parametrize("fallback", [False, True])
def test_serving_port_joins_accepted_handler_after_its_own_shutdown(
    monkeypatch, port_resources, fallback
):
    servers, controls, requests = port_resources
    if fallback:
        monkeypatch.delattr(socket, "socketpair")
    stopped, release, done = threading.Event(), threading.Event(), threading.Event()

    class Waiting(_Hello):
        def do_GET(self):  # noqa: N802
            self.server.shutdown()
            stopped.set()
            assert release.wait(5)
            super().do_GET()
            done.set()

    with ExitStack() as stack:
        with serving_port(Waiting) as port:
            client = HTTPConnection("127.0.0.1", port, timeout=5)
            stack.callback(client.close)
            try:
                client.request("GET", "/waiting")
                assert stopped.wait(5)
                assert not done.is_set() and not servers[0].listener.is_alive()
            finally:
                release.set()
        assert done.is_set()
        assert len(requests) == 1 and len(controls) == (0 if fallback else 2)
        with client.getresponse() as response:
            assert response.status == 200 and response.read() == b"hello"


def test_serving_port_handles_concurrent_owner_and_handler_shutdown(monkeypatch, port_resources):
    servers, _, requests = port_resources
    rendezvous = threading.Barrier(2)
    joining = threading.Event()

    class Stopping(_Hello):
        def do_GET(self):  # noqa: N802
            self.server.shutdown()
            super().do_GET()

    with ExitStack() as stack:
        with serving_port(Stopping) as port:
            listener = servers[0].listener
            join = listener.join

            def meet_at_join():
                joining.set()
                rendezvous.wait(timeout=5)
                join()

            monkeypatch.setattr(listener, "join", meet_at_join)
            client = HTTPConnection("127.0.0.1", port, timeout=5)
            stack.callback(client.close)
            client.request("GET", "/concurrent")
            assert joining.wait(5)
        assert not listener.is_alive() and len(requests) == 1
        with client.getresponse() as response:
            assert response.status == 200 and response.read() == b"hello"


def test_serving_port_keeps_listening_when_readiness_disappears(monkeypatch, port_resources):
    servers, _, requests = port_resources
    drained = threading.Event()

    class StaleReadiness(selectors.DefaultSelector):
        def select(self, timeout=None):
            if not drained.is_set():
                return [(self.get_key(servers[0]), selectors.EVENT_READ)]
            return super().select(timeout)

    monkeypatch.setattr(selectors, "DefaultSelector", StaleReadiness)
    monkeypatch.setattr(LoopbackHTTPServer, "handle_timeout", lambda self: drained.set())
    with serving_port(_Hello) as port:
        assert drained.wait(5) and not requests
        assert servers[0].timeout == 0
        assert 0 < servers[0].socket.gettimeout() <= 0.1
        client = HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            client.request("GET", "/after-reset")
            with client.getresponse() as response:
                assert response.status == 200 and response.read() == b"hello"
        finally:
            client.close()
    assert len(requests) == 1


def test_serving_port_reports_a_failed_request_to_the_owner(port_resources, capsys):
    class Broken(_Hello):
        def do_GET(self):  # noqa: N802
            raise LookupError("request failed")

    with pytest.raises(LookupError, match="request failed"), serving_port(Broken) as port:
        client = HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            client.request("GET", "/broken")
            with pytest.raises(RemoteDisconnected):
                client.getresponse()
        finally:
            client.close()
    assert "LookupError: request failed" in capsys.readouterr().err
    assert len(port_resources[2]) == 1


@pytest.mark.parametrize("fault", ["pair", "register", "start", "select"])
def test_serving_port_closes_resources_on_failure(monkeypatch, port_resources, fault):
    failed = threading.Event()

    def fail(*args):
        failed.set()
        raise OSError("fixture failure")

    target, name = {
        "pair": (socket, "socketpair"),
        "register": (selectors.DefaultSelector, "register"),
        "start": (threading.Thread, "start"),
        "select": (selectors.DefaultSelector, "select"),
    }[fault]
    monkeypatch.setattr(target, name, fail)
    with pytest.raises(OSError, match="fixture failure"), serving_port(_Hello):
        assert fault == "select"
        assert failed.wait(5)
    assert not port_resources[2]


def test_serving_port_rejects_an_unexpected_control_signal(port_resources):
    servers, controls, requests = port_resources
    with (
        pytest.raises(ConnectionError, match="unexpected fixture control signal"),
        serving_port(_Hello),
    ):
        controls[1].sendall(b"x")
        servers[0].listener.join(timeout=5)
        assert not servers[0].listener.is_alive()
    assert not requests


def test_serving_port_joins_even_if_closing_the_control_socket_fails(monkeypatch, port_resources):
    _, controls, requests = port_resources
    waiting, failed = threading.Event(), threading.Event()
    close = socket.socket.close

    class Watchdog(selectors.DefaultSelector):
        def select(self, timeout=None):
            assert 0 < timeout <= 5
            waiting.set()
            assert failed.wait(5)
            return []  # simulate the finite timeout after a lost wakeup

    def broken_close(sock):
        if controls and sock is controls[1] and not failed.is_set():
            failed.set()
            raise OSError("control failure")
        close(sock)

    monkeypatch.setattr(selectors, "DefaultSelector", Watchdog)
    monkeypatch.setattr(socket.socket, "close", broken_close)
    with pytest.raises(OSError, match="control failure"), serving_port(_Hello):
        assert waiting.wait(5)
    assert failed.is_set() and not requests


def test_the_stdlib_server_does_the_reverse_lookup_this_module_avoids(monkeypatch):
    _no_reverse_lookup(monkeypatch)
    with pytest.raises(AssertionError, match="reverse DNS lookup"):
        ThreadingHTTPServer(("127.0.0.1", 0), _Hello)  # loopback-exempt: the control case


def test_short_lived_servers_poll_shutdown_more_often_but_respect_explicit_intervals(monkeypatch):
    from testence.loopback import main

    intervals = []

    original = ThreadingHTTPServer.serve_forever

    def record(self, poll_interval=0.5):
        intervals.append(poll_interval)
        if self._fixture_started:
            original(self, poll_interval)

    monkeypatch.setattr(ThreadingHTTPServer, "serve_forever", record)
    with LoopbackHTTPServer(("127.0.0.1", 0), _Hello).serving_fixture():
        pass
    with LoopbackHTTPServer(("127.0.0.1", 0), _Hello) as server:
        server.serve_forever()
        server.serve_forever(0.2)
        server.serve_forever(poll_interval=0.01)
    main(["0"])
    assert intervals == [0.025, 0.5, 0.2, 0.01, 0.5]


def test_stopping_the_listener_preserves_the_active_response():
    from http.client import HTTPConnection

    started = threading.Event()
    release = threading.Event()
    calls = []

    class Waiting(_Hello):
        def do_GET(self):  # noqa: N802
            calls.append(self.path)
            started.set()
            if release.wait(timeout=10):
                super().do_GET()

    with LoopbackHTTPServer(("127.0.0.1", 0), Waiting) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        client = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        thread.start()
        try:
            client.request("GET", "/in-flight")
            assert started.wait(timeout=5)
            server.shutdown()
            thread.join(timeout=5)
            assert not thread.is_alive()
            release.set()
            response = client.getresponse()
            assert response.status == 200 and response.read() == b"hello"
            assert calls == ["/in-flight"]
        finally:
            release.set()
            if thread.is_alive():
                server.shutdown()
                thread.join(timeout=5)
            client.close()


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
