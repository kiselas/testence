"""Validated, deterministic browser synchronization conditions."""

from __future__ import annotations

import re
from typing import Any

from testence.engine.protocol import Target

_HTTP_VERBS = frozenset(
    {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "CONNECT", "TRACE"}
)


def validate_network_wait(
    operation: str, fragment: str, method: str | None, timeout_ms: int
) -> None:
    """Reject ambiguous network filters before performing a user action."""
    if not isinstance(fragment, str) or not fragment or fragment != fragment.strip():
        raise ValueError(f"{operation} requires a non-empty URL fragment without outer whitespace")
    if fragment.upper() in _HTTP_VERBS:
        if operation == "save_and_verify":
            raise ValueError("expect_request requires a URL fragment, not an HTTP method")
        raise ValueError(
            f"{operation}({fragment!r}) matches the URL, never the "
            f'method — call {operation}("/api/", method="{fragment.upper()}") instead'
        )
    if method is not None and (
        not isinstance(method, str) or not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", method)
    ):
        raise ValueError("method must be an HTTP method token")
    if type(timeout_ms) is not int or timeout_ms <= 0:
        raise ValueError("timeout_ms must be a positive integer")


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
