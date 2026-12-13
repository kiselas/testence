"""Validated, deterministic DOM synchronization conditions."""

from __future__ import annotations

from typing import Any

from testence.engine.protocol import Target


def validate_wait(
    *,
    state: str = "visible",
    text: str | None = None,
    count: int | None = None,
    timeout_ms: int = 3000,
) -> None:
    """Reject invalid condition combinations before performing a browser operation."""
    if not isinstance(state, str) or state not in {
        "visible",
        "hidden",
        "enabled",
        "disabled",
        "text",
        "count",
    }:
        raise ValueError("unsupported wait state")
    if (
        isinstance(timeout_ms, bool)
        or not isinstance(timeout_ms, int)
        or not 1 <= timeout_ms <= 30000
    ):
        raise ValueError("timeout_ms must be an integer from 1 to 30000")
    if state == "text":
        if not isinstance(text, str) or count is not None:
            raise ValueError("text state requires text and no count")
    elif state == "count":
        if isinstance(count, bool) or not isinstance(count, int) or count < 0 or text is not None:
            raise ValueError("count state requires a non-negative integer count and no text")
    elif text is not None or count is not None:
        raise ValueError("this state takes neither text nor count")


def wait_for(
    engine: Any,
    target: Target,
    *,
    state: str = "visible",
    text: str | None = None,
    count: int | None = None,
    timeout_ms: int = 3000,
) -> None:
    """Wait using engine assertions; the caller records this as synchronization."""
    validate_wait(state=state, text=text, count=count, timeout_ms=timeout_ms)
    if state == "text":
        engine.expect_text(target, text, timeout_ms=timeout_ms, exact=True)
    elif state == "count":
        engine.expect_count(target, count, timeout_ms=timeout_ms)
    elif state in ("enabled", "disabled"):
        engine.expect_enabled(target, enabled=state == "enabled", timeout_ms=timeout_ms)
    elif state == "visible":
        engine.expect_visible(target, timeout_ms=timeout_ms)
    else:
        engine.expect_hidden(target, timeout_ms=timeout_ms)
