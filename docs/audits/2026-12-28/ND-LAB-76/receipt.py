"""Read the page clocks after all required UI and oracle observations."""

import json
from time import perf_counter_ns

import pytest


@pytest.fixture(autouse=True)
def page_clock(ex, number):
    yield
    page = ex.engine._require_page()
    bounds = []
    for _ in range(3):
        begin = perf_counter_ns() / 1e6
        stamp = page.evaluate("()=>[performance.now(),window.timings]")
        stop = perf_counter_ns() / 1e6
        bounds.append((begin - stamp[0], stop - stamp[0]))
    with open(f"page-{number}.json", "x") as stream:
        json.dump({"bounds": bounds, "marks": stamp[1]}, stream)
