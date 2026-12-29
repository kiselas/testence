"""Instrumentation appended to the synthetic form observer in both arms."""

import json
from pathlib import Path
from time import perf_counter_ns

import pytest
from playwright.sync_api import Page, Response


@pytest.fixture(autouse=True)
def observe_delivery(ex, variant, monkeypatch):
    entries = []
    replies = []

    def watch(owner, name):
        method = getattr(owner, name)

        def measured(*args, **kwargs):
            if owner is Response and not args[0].url.endswith("/api/save/" + variant):
                return method(*args, **kwargs)
            start = perf_counter_ns()
            value = method(*args, **kwargs)
            end = perf_counter_ns()
            row = dict(op=name, start=start, end=end)
            if owner is Response:
                replies.append(args[0])
                assert value == '{"stored":true}'
            if name == "wait_for_timeout":
                row["delay"] = args[1]
            entries.append(row)
            return value

        monkeypatch.setattr(owner, name, measured)

    watch(Response, "text")
    watch(Page, "wait_for_timeout")
    watch(ex.engine, "wait_for_response")
    watch(ex.engine, "click")
    yield
    (reply,) = replies
    assert reply.status == 201 and reply.request.method == "POST"
    # Network timings are offsets on Chromium's own clock. Never subtract
    # a browser timestamp from a Python performance counter.
    net = reply.request.timing
    selected = {k: net[k] for k in ("requestStart", "responseStart", "responseEnd")}
    path = Path(__file__).with_name(f"delivery-{variant}.json")
    with path.open("x") as output:
        json.dump(dict(timing=selected, entries=entries), output)
