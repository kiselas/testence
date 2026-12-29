"""Opt-in diagnostics across isolated browser sessions, separate from assertion evidence."""

from __future__ import annotations

import re
import time
from bisect import bisect_right
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from testence.dsl.steps import Actions
    from testence.engine import Engine, NetRecord

_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"})


def _label(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-z][a-z0-9._-]{0,62}", value):
        raise ValueError("use short static labels for network diagnostics")
    return value


# Older Windows clocks can return one tick across several short steps.
# Use the append position to break ties without rereading browser traffic.
_Boundary = tuple[float, int]


@dataclass
class _Session:
    role: str
    engine: Engine
    since: _Boundary = field(init=False)
    spans: list[tuple[_Boundary, _Boundary, str]] = field(default_factory=list)
    names: set[str] = field(default_factory=set)
    active: bool = False
    invalid: bool = False

    def __post_init__(self) -> None:
        self.since = self.boundary()

    def boundary(self) -> _Boundary:
        try:
            mark = getattr(self.engine, "net_mark", None)
            offset = mark() if callable(mark) else len(self.engine.network_log())
            if type(offset) is not int or offset < 0:
                raise ValueError("invalid network position")
            return time.monotonic() * 1000, offset
        except Exception:
            # Even a failed boundary read must not interrupt the UI action
            # or replace its exception on exit.
            self.invalid = True
            return 0.0, 0


class NetworkSignals:
    """Collect a redacted diagnostic summary before each watched engine stops.

    Supply exact absolute URLs without queries mapped to static route labels.
    Use a fresh instance per test. Do not reset network taps during a watch.
    A named step denotes when the engine observed the request start, not
    the cause of the request. Unmatched traffic stays unattributed.
    """

    def __init__(self, routes: Mapping[str, str]) -> None:
        self._routes = {}
        for url, name in routes.items():
            parsed = urlsplit(url)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username is not None
                or "?" in url
                or "#" in url
            ):
                raise ValueError(
                    "routes require absolute HTTP URLs without credentials, queries or fragments"
                )
            self._routes[url] = _label(name)
        self._open: dict[int, _Session] = {}
        self._closed: dict[str, dict[str, Any]] = {}

    @contextmanager
    def watch(self, role: str, engine: Engine) -> Iterator[None]:
        """Watch one role for the lifetime of an independent network buffer."""
        _label(role)
        prefix = getattr(engine, "api_prefix", "")
        if prefix and any(prefix not in url for url in self._routes):
            raise ValueError("route outside the engine network capture prefix")
        if (
            id(engine) in self._open
            or role in self._closed
            or any(s.role == role for s in self._open.values())
        ):
            raise ValueError("each role and active engine must be distinct")
        session = _Session(role, engine)
        self._open[id(engine)] = session
        try:
            yield
        finally:
            del self._open[id(engine)]
            try:
                self._closed[role] = self._snapshot(session)
            except Exception:
                # Never replace the original UI failure or serialize engine errors.
                self._closed[role] = {
                    "capture_error": True,
                    "observed": None,
                    "limit_hits": None,
                    "issues": None,
                }

    @contextmanager
    def step(self, ex: Actions, label: str) -> Iterator[None]:
        """Record a named Actions step for the current role, e.g. guest.reject."""
        session = self._open.get(id(ex.engine))
        if session is None or session.active:
            raise ValueError("start a watch first and avoid nested signal steps on one engine")
        name = f"{session.role}.{_label(label)}"
        if name in session.names:
            raise ValueError("signal step labels must be unique within a role")
        with ex.step(name):
            session.names.add(name)
            session.active = True
            start = session.boundary()
            try:
                yield
            finally:
                session.active = False
                session.spans.append((start, session.boundary(), name))

    def _snapshot(self, session: _Session) -> dict[str, Any]:
        rows = []
        observed = 0
        if session.invalid:
            raise ValueError("network position unavailable")
        for offset, request in enumerate(session.engine.network_log()):
            position = (request.started_ms, offset)
            if position < session.since:
                continue
            observed += 1
            if request.failure is None and request.status is not None and request.status < 400:
                continue
            rows.append(self._issue(session, request, position))
        limit_hits = getattr(session.engine, "network_limit_hits", None)
        hits = limit_hits() if callable(limit_hits) else None
        if hits is not None and (type(hits) is not int or hits < 0):
            raise ValueError("invalid network limit count")
        return {
            "observed": observed,
            "limit_hits": hits,
            "issues": rows,
        }

    def _issue(self, session: _Session, request: NetRecord, position: _Boundary) -> dict[str, Any]:
        index = bisect_right(session.spans, position, key=lambda span: span[0]) - 1
        step = None
        if index >= 0:
            _, end, name = session.spans[index]
            if position < end:
                step = name
        if (request.status is not None and type(request.status) is not int) or type(
            request.mocked
        ) is not bool:
            raise ValueError("invalid network metadata")
        url = request.url.partition("?")[0].partition("#")[0]
        return {
            "step": step,
            "method": request.method if request.method in _METHODS else "OTHER",
            "route": self._routes.get(url),
            "status": request.status,
            "state": "failed"
            if request.failure is not None
            else "pending"
            if request.status is None
            else "http",
            "mocked": request.mocked,
        }

    def report(self) -> dict[str, Any]:
        """Return diagnostics only after every watched buffer has been collected."""
        if self._open:
            raise RuntimeError("close all network watches before reading the report")
        return {"schema": "testence/network-signals/1", "roles": dict(sorted(self._closed.items()))}
