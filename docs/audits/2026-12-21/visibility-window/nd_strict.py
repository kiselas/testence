"""Opt-in paired probe. Record no text, target values, network data or page contents."""

import json
import os
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from testence.dsl.steps import Actions
from testence.engine import playwright_cdp


@pytest.fixture(scope="session")
def text_trace():
    mode = os.environ["ND_TEXT_MODE"]
    assert mode in {"two", "combined"}
    with Path(os.environ["ND_TEXT_TRACE"]).open("x", encoding="utf-8") as stream:
        yield mode, stream


@pytest.fixture(autouse=True)
def observe_collection(testence_engine, text_trace, request):
    engine = testence_engine
    assert engine.base_url.rstrip("/") == "http://127.0.0.1:15158"
    mode, stream = text_trace
    combine = playwright_cdp.text_collection
    wait = engine._wait_for_node
    original = engine.expect_text
    action = Actions.expect_text
    samples = []
    active = None
    clock = None
    if os.environ.get("ND_DISH_CLOCK") == "1":
        from dish_clock import FIELD, DishClock

        clock = DishClock(engine._require_page())

    def timed(actions, *args, **kwargs):
        first = len(samples)
        step = f"s{actions._step_no + 1}"
        try:
            return action(actions, *args, **kwargs)
        finally:
            if len(samples) == first + 1:
                samples[first].update(step=step, assertion=kwargs.get("assertion_id"))

    def choose(*args):
        assert active is not None
        active["choices"] += 1
        if mode == "two":
            return None
        loc = combine(*args)
        active["combined"] = loc is not None
        return loc

    def probe(locator, state, timeout_ms, *, text=False):
        if active is None:
            return wait(locator, state, timeout_ms, text=text)
        active["reads"] += 1
        result = wait(locator, state, timeout_ms, text=text)
        active["completed"] += 1
        return result

    def observe(target, text, timeout_ms=None, *, exact=True):
        nonlocal active
        assert active is None
        active = dict(
            kind=target.kind,
            exact=exact,
            reads=0,
            completed=0,
            choices=0,
            combined=False,
            status="error",
        )
        measuring = clock is not None and target == FIELD
        if measuring:
            assert exact and clock.page is engine._require_page()
            world = clock.world
        before = time.perf_counter_ns()
        try:
            original(target, text, timeout_ms, exact=exact)
            active["status"] = "ok"
        except AssertionError:
            active["status"] = "failed"
            raise
        finally:
            end = time.perf_counter_ns()
            active["ns"] = end - before
            if measuring and active["status"] == "ok":
                active["clock"] = clock.receipt(text, world, before / 1e6, end / 1e6)
            samples.append(active)
            active = None

    with (
        patch.object(Actions, "expect_text", timed),
        patch.object(playwright_cdp, "text_collection", choose),
        patch.object(engine, "_wait_for_node", probe),
        patch.object(engine, "expect_text", observe),
    ):
        try:
            yield
        finally:
            if clock is not None:
                clock.close()
    record = dict(mode=mode, nodeid=request.node.nodeid, samples=samples)
    print(json.dumps(record), file=stream, flush=True)
