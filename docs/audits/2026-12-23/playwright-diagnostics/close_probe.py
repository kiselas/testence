"""Private Windows lifecycle probe for one owned Playwright browser per driver."""

import ctypes
import json
import os
from contextlib import ExitStack, contextmanager
from ctypes import wintypes
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

from playwright._impl import _transport

from testence.engine.playwright_cdp import PlaywrightCdpEngine


def active(tree):
    # JobObjectBasicAccountingInformation.ActiveProcesses, same owned job until _forget.
    if not tree._assigned:
        raise RuntimeError("Driver outside job")
    job = tree._job
    query = job.api.QueryInformationJobObject
    query.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_void_p,
    ]
    data = (wintypes.DWORD * 12)()
    if not query(job.handle, 1, data, ctypes.sizeof(data), None):
        raise ctypes.WinError()
    return data[10]


@contextmanager
def observe(folder, control="none"):
    if os.name != "nt" or control not in ("none", "dispatch", "profile"):
        raise ValueError("Unexpected environment")
    env = _transport.get_driver_env
    bounded = PlaywrightCdpEngine._bounded_close
    watch = Path(__file__).with_name("close_watch.mjs").resolve().as_uri()
    rows = []

    def config():
        values = env()
        if values.get("NODE_OPTIONS") or (folder / "node.json").exists():
            raise ValueError("Expected one fresh local driver")
        return dict(
            values,
            NODE_OPTIONS="--import=" + watch,
            S8299_DELAY=control,
            S8299_REPORT=str(folder / "node.json"),
        )

    def close(engine, op, action):
        if not engine._launched_here or engine._shares_driver or engine.cdp_url:
            return bounded(engine, op, action)
        tree = engine._driver_tree
        before = active(tree)
        start = perf_counter_ns()
        try:
            return bounded(engine, op, action)
        finally:
            elapsed = perf_counter_ns() - start
            rows.append([op, elapsed, before, active(tree)])

    with ExitStack() as stack:
        stack.enter_context(patch.object(_transport, "get_driver_env", config))
        stack.enter_context(patch.object(PlaywrightCdpEngine, "_bounded_close", close))
        try:
            yield
        finally:
            with (folder / "host.json").open("x", encoding="utf-8") as file:
                json.dump(rows, file)


def install(session, folder):
    stack = ExitStack()
    session.config.add_cleanup(stack.close)
    stack.enter_context(observe(folder))
