"""Opt-in CPython 3.13 probe for one isolated NextDish CORE-463 per process.

Observe only entry, yield, resume and return. Never record call arguments,
locals, exception text, process receipts or return values.
"""

import json
import os
import sys
from contextlib import contextmanager
from inspect import unwrap
from pathlib import Path
from time import perf_counter_ns

import pytest

MARKS = ("enter", "ready", "close", "done")
RESOURCES = ("api1", "api2", "vite", "team", "seed", "reader")
TOOL = 3


def summarize(events):
    # Both servers run the same generator, entered in order and closed in reverse.
    # Refuse attribution on partial, interleaved or otherwise unexpected sequences.
    opening = [(k, "start", "enter", "done" if k == "seed" else "ready") for k in RESOURCES]
    closing = [(k, "stop", "close", "done") for k in reversed(RESOURCES) if k != "seed"]
    rows = opening + closing
    if len(events) != 2 * len(rows):
        return {"complete": False}
    timings = {}
    last = -1
    for i, (name, phase, first, second) in enumerate(rows):
        a, b = events[2 * i : 2 * i + 2]
        label = "api" if name.startswith("api") else name
        if a[:2] != (label, first) or b[:2] != (label, second) or not last <= a[2] <= b[2]:
            return {"complete": False}
        timings[f"{name}_{phase}"] = round((b[2] - a[2]) / 1e6, 3)
        last = b[2]
    return {"complete": True, "ms": timings}


@contextmanager
def observe(functions):
    monitor = sys.monitoring
    kinds = monitor.events
    signals = (kinds.PY_START, kinds.PY_YIELD, kinds.PY_RESUME, kinds.PY_RETURN)
    names = {unwrap(fn).__code__: label for label, fn in functions.items()}
    captured = []

    def callback(mark):
        def event(code, *_):
            captured.append((names[code], mark, perf_counter_ns()))

        return event

    monitor.use_tool_id(TOOL, "nd058-fixture-probe")
    try:
        for signal, mark in zip(signals, MARKS, strict=True):
            monitor.register_callback(TOOL, signal, callback(mark))
        for code in names:
            monitor.set_local_events(TOOL, code, sum(signals))
        yield captured
    finally:
        for code in names:
            monitor.set_local_events(TOOL, code, 0)
        for signal in signals:
            monitor.register_callback(TOOL, signal, None)
        monitor.free_tool_id(TOOL)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_protocol(item):
    if item.name != "test_banquet_back":
        return (yield)
    session = sys.modules["stand.banquet_session"]
    functions = {
        "api": session.backend,
        "vite": session.frontend,
        "team": session.team_session,
        "seed": session.database,
        "reader": session.banquet_reader.session,
    }
    destination = Path(os.environ["ND058_FIXTURE_PROBE"])
    with destination.open("x", encoding="utf-8") as file, observe(functions) as events:
        try:
            return (yield)
        finally:
            json.dump(summarize(events), file)
