"""Added only to the local observer conftest, after the ND-LAB-44 probe."""

import json
from contextlib import ExitStack
from time import perf_counter_ns
from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def phases(ex, number):
    rows = []

    def timer(cls, method):
        original = getattr(cls, method)

        def wrap(*args, **kwargs):
            key = args[1] if method == "emit" else method
            if method == "emit" and key not in {"step.start", "step.end", "assertion"}:
                return original(*args, **kwargs)
            begin = perf_counter_ns()
            row = [key, begin, None, False]
            if method == "wait_text_candidate":
                row.append(args[1])
            rows.append(row)
            try:
                result = original(*args, **kwargs)
                row[3] = True
                return result
            finally:
                row[2] = perf_counter_ns()

        return patch.object(cls, method, wrap)

    import testence.engine.playwright_cdp as driver

    with ExitStack() as stack:
        stack.enter_context(timer(driver, "wait_text_candidate"))
        stack.enter_context(timer(type(ex.writer), "emit"))
        for method in ("expect_text", "element_fingerprint"):
            stack.enter_context(timer(type(ex.engine), method))
        yield
    with open(f"spans-{number}.json", "x", encoding="utf-8") as file:
        json.dump(rows, file)
