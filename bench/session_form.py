"""Opt-in session benchmark observer copied into the generated pytest project."""

import hashlib
import os
import time
from functools import wraps
from unittest.mock import patch

import pytest


def form_status(captures, url, expected_digest):
    """Return a fixed diagnostic label without exporting response data or errors."""
    if len(captures) != 1:
        return "missing" if not captures else "multiple"
    page, response = captures[0]
    if response is None:
        return "missing"
    try:
        if (
            response.status != 200
            or response.url != url
            or page.url != url
            or response.frame != page.main_frame
            or response.request.method != "GET"
            or response.request.redirected_from is not None
            or not response.request.is_navigation_request()
            or response.from_service_worker
        ):
            return "navigation"
        actual = hashlib.sha256(response.body()).hexdigest()
        return "ok" if actual == expected_digest else "changed"
    except Exception:
        return "unreadable"


def observe_form(ex, path, digest):
    """Wrap one navigation and verify its original response during fixture teardown."""
    from playwright.sync_api import Page

    # The DSL discards goto's return value. Retain just this test's responses
    # without issuing a second navigation or adding a routing/interception layer.
    captures = []
    goto = Page.goto

    @wraps(goto)
    def observed(page, *args, **kwargs):
        response = goto(page, *args, **kwargs)
        captures.append((page, response))
        return response

    with patch.object(Page, "goto", observed):
        yield
    # The test has finished its own assertions and cleanup. Its context still lives.
    start = time.perf_counter_ns()
    status = form_status(captures, ex.engine.base_url + path, digest)
    elapsed = (time.perf_counter_ns() - start) // 1000
    ex.note("Session form response", form_integrity=status, form_check_us=elapsed)
    if status != "ok":
        pytest.fail(f"Session form integrity failure ({status})", pytrace=False)


@pytest.fixture(autouse=True)
def session_form_integrity(ex):
    yield from observe_form(ex, "/form", os.environ["BENCH_FORM_SHA256"])
