"""Fixture appended to the integrity observer, without changes to the result checks."""

import json
from pathlib import Path
from time import perf_counter_ns

import pytest


@pytest.fixture(autouse=True)
def observed_checks(ex, variant, monkeypatch):
    engine = ex.engine
    assert engine.timeout_ms == 10_000
    wait = engine.expect_visible
    original = engine._wait_for_node
    checks = []
    calls = []

    def node(locator, state, timeout_ms, **kwargs):
        if state == "visible" and not kwargs.get("text"):
            calls.append(timeout_ms)
        return original(locator, state, timeout_ms, **kwargs)

    def measured(target, *args, **kwargs):
        start = perf_counter_ns()
        calls.clear()
        try:
            return wait(target, *args, **kwargs)
        finally:
            checks.append(
                dict(end=perf_counter_ns(), start=start, calls=list(calls), target=target.value)
            )

    monkeypatch.setattr(engine, "_wait_for_node", node)
    monkeypatch.setattr(engine, "expect_visible", measured)
    yield
    page = engine._require_page()
    bounds = []
    for _ in range(4):
        t0 = perf_counter_ns() / 1e6
        now = page.evaluate("performance.now()")
        t1 = perf_counter_ns() / 1e6
        bounds.append([t0 - now - 0.1, t1 - now + 0.1])
    marks = page.evaluate("window.lab87")
    with Path(__file__).with_name(f"checks-{variant}.json").open("x") as handle:
        json.dump(dict(checks=checks, bounds=bounds, marks=marks), handle)
