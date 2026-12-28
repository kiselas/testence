"""Appended to the synthetic conftest. Timing never supplies an assertion result."""

import json
import os
from time import perf_counter_ns

import pytest

from testence.engine import outcome_snapshot


def measure_list(source):
    start = "function queryAll(root, token) {"
    finish = 'result.setAttribute("data-scan", data);'
    assert source.count(start) == source.count(finish) == 1
    delay = "80" if os.environ["LAB77_CONTROL"] == "browser" else "0"
    return (
        source.replace(
            start,
            start
            + """
        if(token==='receipt77'){
            const receipt=document.createElement("span");
            receipt.setAttribute("data-lab",JSON.stringify(timings));
            return [receipt];
        }
        if(token==='list'){
            const start=performance.now();
            timings.push([start]);
            if (PAUSE) while(performance.now()-start < PAUSE) {}
        }
    """.replace("PAUSE", delay),
        )
        .replace("let events, count,", "const timings=[]; let events, count,")
        .replace(
            finish,
            finish
            + """
            if(seen!==undefined) timings.at(-1).push(performance.now());
    """,
        )
    )


if os.environ.get("PYTEST_XDIST_WORKER"):
    outcome_snapshot.SELECTOR = measure_list(outcome_snapshot.SELECTOR)


@pytest.fixture(autouse=True)
def browser_marks(ex, number):
    yield
    page = ex.engine._require_page()
    scan = page.locator("testence_scan=receipt77").get_attribute("data-lab", timeout=2000)
    bounds = []
    for _ in range(3):
        start = perf_counter_ns() / 1e6
        stamp = page.evaluate("()=>[performance.now(),window.lab77]")
        end = perf_counter_ns() / 1e6
        bounds.append((start - stamp[0], end - stamp[0]))
    with open(f"marks-{number}.json", "x") as stream:
        json.dump({"bounds": bounds, "scan": json.loads(scan), "page": stamp[1]}, stream)
