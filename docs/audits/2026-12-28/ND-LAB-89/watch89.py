"""Collect the native boundaries. Do not query the page during the measured path."""

import json
import os
from pathlib import Path
from time import perf_counter_ns

import pytest


def now():
    return perf_counter_ns() / 1e6


@pytest.fixture(autouse=True)
def clock89(ex, variant, monkeypatch):
    engine = ex.engine
    assert engine.timeout_ms == 10000
    original = engine._wait_for_node
    hidden = engine.expect_hidden
    calls = []
    times = {}
    renderer = os.environ["LAB89_MODE"] == "renderer"

    wire = {}
    if os.environ["LAB89_MODE"] == "driver":
        transport = engine._require_page()._impl_obj._connection._transport
        send = transport.send
        dispatch = transport.on_message

        def outgoing(msg):
            if msg.get("method") == "waitForSelector" and msg["params"].get("state") == "hidden":
                assert msg["params"]["strict"] is True and msg["id"] not in wire
                wire[msg["id"]] = dict(id=msg["id"], timeout=msg["metadata"]["timeout"], send=now())
            return send(msg)

        def incoming(msg):
            call = wire.get(msg.get("id"))
            if call is not None:
                assert "receive" not in call
                call["receive"] = now()
            return dispatch(msg)

        monkeypatch.setattr(transport, "send", outgoing)
        monkeypatch.setattr(transport, "on_message", incoming)

    def record(locator, state, timeout_ms, **kwargs):
        if state != "hidden":
            return original(locator, state, timeout_ms, **kwargs)
        span = {"window": timeout_ms, "begin": now()}
        try:
            result = original(locator, state, timeout_ms, **kwargs)
        except Exception as error:
            span.update(end=now(), error=type(error).__name__)
            raise
        else:
            span.update(end=now(), error=None)
            return result
        finally:
            calls.append(span)

    def timed(*args, **kwargs):
        if renderer:
            page = engine._require_page()
            session = page.context.new_cdp_session(page)
            session.send("Performance.enable")

            def metrics():
                return {
                    e["name"]: e["value"] for e in session.send("Performance.getMetrics")["metrics"]
                }

            before = metrics()
        times["begin"] = now()
        try:
            return hidden(*args, **kwargs)
        finally:
            times["end"] = now()
            if renderer:
                after = metrics()
                times["durations"] = {
                    k: (after[k] - before[k]) * 1000
                    for k in (
                        "TaskDuration",
                        "ScriptDuration",
                        "LayoutDuration",
                        "RecalcStyleDuration",
                    )
                }
                session.detach()

    monkeypatch.setattr(engine, "_wait_for_node", record)
    monkeypatch.setattr(engine, "expect_hidden", timed)
    yield
    page = engine._require_page()
    bounds = []
    for _ in range(4):
        t0 = now()
        clock = page.evaluate("performance.now()")
        t1 = now()
        bounds.append([t0 - clock - 1, t1 - clock + 1])
    marks = page.evaluate("window.times89 || null")
    with Path(__file__).with_name(f"sample-{variant}.json").open("x") as handle:
        json.dump(
            dict(times=times, calls=calls, bounds=bounds, marks=marks, wire=list(wire.values())),
            handle,
        )
