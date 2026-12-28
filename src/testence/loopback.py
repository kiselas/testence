"""Loopback HTTP servers that start without a reverse DNS lookup.

``http.server.HTTPServer.server_bind`` resolves the bound address back to a host name
with ``socket.getfqdn`` only to fill ``server_name``, which nothing but CGI reads. On a
hosted macOS runner the first reverse lookup of ``127.0.0.1`` in a process takes 35 s
(later ones are cached), so every process that starts a stdlib server paid it: the
demo target, the test fixtures and the benchmark servers.

``python -m testence.loopback PORT [--directory DIR]`` replaces
``python -m http.server PORT --bind 127.0.0.1`` for serving static files.
"""

from __future__ import annotations

import argparse
import functools
import math
import selectors
import socket
import socketserver
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from typing import TypeVar

_Server = TypeVar("_Server", bound="LoopbackHTTPServer")
_Handler = Callable[
    [socket.socket, tuple[str, int], "LoopbackHTTPServer"], socketserver.BaseRequestHandler
]


class LoopbackHTTPServer(ThreadingHTTPServer):
    """A ``ThreadingHTTPServer`` whose bind records the address without resolving it."""

    _fixture_started = False

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = str(host)
        self.server_port = int(port)

    @contextmanager
    def serving_fixture(self: _Server, *, poll_interval: float = 0.025) -> Iterator[_Server]:
        """Serve a short fixture in a thread, then stop, join and close the listener.

        Owns a fresh server with the standard loop and shutdown for one block.
        Release any waiting handlers before leaving it. Request threads retain
        the server's daemon and close policy.
        For long-lived servers use the inherited serve_forever() directly.
        """
        if self._fixture_started or self.fileno() < 0:
            raise RuntimeError("serving_fixture requires a fresh server")
        self._fixture_started = True
        with self:
            # shutdown() waits forever if a custom override fails before
            # entering BaseServer.serve_forever's try/finally. Conversely,
            # join() needs shutdown() to actually signal the loop.
            loop = self.serve_forever
            stop = self.shutdown
            if getattr(loop, "__func__", None) is not ThreadingHTTPServer.serve_forever:
                raise TypeError("serving_fixture requires the standard serve_forever loop")
            if getattr(stop, "__func__", None) is not ThreadingHTTPServer.shutdown:
                raise TypeError("serving_fixture requires the standard shutdown method")
            if not math.isfinite(poll_interval) or poll_interval <= 0:
                raise ValueError("poll_interval must be finite and positive")
            thread = threading.Thread(
                target=loop, kwargs={"poll_interval": poll_interval}, daemon=True
            )
            thread.start()
            try:
                yield self
            finally:
                stop()
                thread.join()


class _PortServer(LoopbackHTTPServer):
    # server_close waits for accepted handlers before checking their result.
    daemon_threads = False
    signal: socket.socket | None = None
    failure: BaseException | None = None
    listener: threading.Thread

    def __init__(self, handler: _Handler) -> None:
        self.stopping = threading.Event()
        self.lock = threading.Lock()
        super().__init__(("127.0.0.1", 0), handler)

    def handle_error(
        self, request: socket.socket | tuple[bytes, socket.socket], client_address: tuple[str, int]
    ) -> None:
        with self.lock:
            if self.failure is None:
                self.failure = sys.exc_info()[1]
        super().handle_error(request, client_address)

    def listen(self, selector: selectors.BaseSelector) -> None:
        try:
            while not self.stopping.is_set():
                # Bound the wait even if closing the signalling socket fails.
                ready = selector.select(5.0)
                if self.stopping.is_set():
                    return
                if any(key.fileobj is not self for key, _ in ready):
                    raise ConnectionError("unexpected fixture control signal")
                if ready:
                    self.handle_request()
                    self.service_actions()
        except BaseException as exc:
            with self.lock:
                if self.failure is None:
                    self.failure = exc

    def shutdown(self) -> None:
        # A request handler may also call shutdown(). The listener never
        # waits for handlers itself, so this cannot join a waiting parent.
        try:
            if self.signal is None:
                super().shutdown()
            else:
                with self.lock:
                    if not self.stopping.is_set():
                        self.stopping.set()
                        self.signal.close()
        finally:
            self.listener.join()


@contextmanager
def serving_port(handler: _Handler) -> Iterator[int]:
    """Own a short HTTP fixture on an ephemeral IPv4 loopback port.

    Close clients and release waiting handlers before exit. The context joins
    accepted handlers and propagates an unhandled request error on clean exit.
    Use serving_fixture for custom servers or periodic service_actions.
    """
    with _PortServer(handler) as server, ExitStack() as stack:
        pair = getattr(socket, "socketpair", None)
        try:
            sockets = pair() if pair is not None else None
        except NotImplementedError:
            sockets = None
        if sockets is None:
            # No control channel on this platform. Only fall back before
            # starting the listener, never re-run a request after failure.
            server.listener = threading.Thread(
                target=server.serve_forever, args=(0.1,), daemon=True
            )
        else:
            reader, writer = sockets
            stack.enter_context(reader)
            server.signal = stack.enter_context(writer)
            # Some Python versions emulate socketpair with TCP on Windows.
            if reader.family in (socket.AF_INET, socket.AF_INET6) and (
                reader.getsockname() != writer.getpeername()
                or writer.getsockname() != reader.getpeername()
            ):
                raise ConnectionError("unexpected fixture control peer")
            selector = stack.enter_context(selectors.DefaultSelector())
            selector.register(server, selectors.EVENT_READ)
            selector.register(reader, selectors.EVENT_READ)
            # Avoid a blocking accept if readiness goes stale. The accepted
            # sockets retain the stdlib's normal blocking behaviour.
            server.socket.settimeout(0.1)
            server.timeout = 0
            server.listener = threading.Thread(target=server.listen, args=(selector,), daemon=True)
        server.listener.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
    if server.failure is not None:
        raise server.failure


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="serve a directory on 127.0.0.1")
    parser.add_argument("port", type=int)
    parser.add_argument("--directory", default=".")
    args = parser.parse_args(argv)
    handler = functools.partial(SimpleHTTPRequestHandler, directory=args.directory)
    with LoopbackHTTPServer(("127.0.0.1", args.port), handler) as server:
        try:
            # A long-lived static server can keep the standard idle poll rate.
            server.serve_forever(poll_interval=0.5)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()


__all__ = ["LoopbackHTTPServer", "main", "serving_port"]
