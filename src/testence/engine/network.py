"""Bound the network evidence used to identify a browser mutation."""

from __future__ import annotations

from typing import Any

from .protocol import NetRecord

CaptureMark = tuple[int, int] | None
_UNKNOWN = (-1, -1)


def capture_mark(engine: Any) -> CaptureMark:
    """Optional for engines without bounded capture. Never expose a provider error."""
    try:
        count = getattr(engine, "network_limit_hits", None)
        if not callable(count):
            return None
        hits = count()
        epoch = getattr(engine, "network_generation", 0)
    except Exception:  # noqa: BLE001 - unavailable diagnostics cannot certify a save
        return _UNKNOWN
    if type(hits) is not int or hits < 0 or type(epoch) is not int or epoch < 0:
        return _UNKNOWN
    return epoch, hits


def capture_incomplete(engine: Any, before: CaptureMark) -> bool:
    return before is not None and (before == _UNKNOWN or before != capture_mark(engine))


def network_since(engine: Any, start: int) -> list[NetRecord]:
    """Snapshot only the post-action records on engines that support it."""
    if hasattr(type(engine), "network_log_since"):
        return engine.network_log_since(start)
    return engine.network_log()[start:]
