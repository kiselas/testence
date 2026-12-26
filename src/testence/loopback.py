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
import socketserver
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from typing import TypeVar

_Server = TypeVar("_Server", bound="LoopbackHTTPServer")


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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="serve a directory on 127.0.0.1")
    parser.add_argument("port", type=int)
    parser.add_argument("--directory", default=".")
    args = parser.parse_args(argv)
    handler = functools.partial(SimpleHTTPRequestHandler, directory=args.directory)
    with LoopbackHTTPServer(("127.0.0.1", args.port), handler) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()


__all__ = ["LoopbackHTTPServer", "main"]
