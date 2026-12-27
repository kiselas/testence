"""Additional worker-local clocks. No selector, URL, argument or response is recorded."""

import gc
import json
from pathlib import Path
from time import perf_counter_ns as now
from weakref import ref

import pytest
from playwright._impl._connection import Channel

from testence.engine.playwright_cdp import PlaywrightCdpEngine


def pytest_sessionstart(session):
    if not hasattr(session.config, "workerinput"):
        return
    worker = session.config.workerinput["workerid"]
    spans = []
    data = {"worker": worker, "threshold": gc.get_threshold(), "spans": spans}
    assert gc.isenabled()
    active = None
    depth = 0
    children = 0
    previous = None

    def collection(phase, info):
        nonlocal active
        at = now()
        if phase == "start":
            active = (at, info["generation"])
        elif active:
            spans.append(("gc", active[1], active[0], at))
            active = None

    locate = PlaywrightCdpEngine._locate
    send = Channel._inner_send

    def lookup(engine, target, **kwargs):
        nonlocal depth, children, previous
        if depth:
            children += 1
            return locate(engine, target, **kwargs)
        depth = 1
        children = 0
        start = now()
        try:
            result = locate(engine, target, **kwargs)
            end = now()
            hit = previous is not None and previous() is result
            previous = ref(result)
            spans.append(("lookup", target.kind, start, end, children, hit))
            return result
        finally:
            depth = 0

    async def request(channel, method, *args, **kwargs):
        start = now()
        try:
            return await send(channel, method, *args, **kwargs)
        finally:
            spans.append(("request", method, start, now()))

    def finish():
        gc.callbacks.remove(collection)
        PlaywrightCdpEngine._locate = locate
        Channel._inner_send = send
        assert gc.isenabled() and data["threshold"] == gc.get_threshold()
        Path(f"clock-{worker}.json").write_text(json.dumps(data))

    session.config.add_cleanup(finish)
    gc.callbacks.append(collection)
    PlaywrightCdpEngine._locate = lookup
    Channel._inner_send = request
    session.config.lab_spans = spans


@pytest.hookimpl(hookwrapper=True, specname="pytest_runtest_protocol")
def pytest_runtest_protocol_lab(item):
    start = now()
    yield
    item.config.lab_spans.append(("test", item.callspec.params["number"], start, now()))
