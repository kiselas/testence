"""Measure the incremental cost of clock evidence on the same Playwright clock."""

from __future__ import annotations

import json
import math
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from testence.assurance import clock_steps
from testence.dsl.steps import Actions
from testence.engine import Capability, require_capabilities
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

PAIRS = 500
WARM_UP = 20


def previous(ex, ticks):
    # Clock._run at b3e97f1 including check, lookup and a complete step.
    with ex.step("advance"):
        require_capabilities(ex.engine, "clock_run_for", Capability.CLOCK)
        ex._engine_method("clock_run_for")(ticks)


def current(ex, ticks):
    ex.clock.run_for(ticks, intent="advance")


def measure(engine, root):
    page = engine.native_page()
    engine.clock_install()
    page.evaluate("() => {window.n = 0; setInterval(() => window.n++, 1000)}")
    samples = [[], []]
    with (
        EvidenceWriter(root / "before", worker="") as old,
        EvidenceWriter(root / "after", worker="") as new,
    ):
        cases = [
            (previous, Actions(engine, old, "clock")),
            (current, Actions(engine, new, "clock")),
        ]
        for i in range(PAIRS + WARM_UP):
            for j in (i % 2, 1 - i % 2):
                call, ex = cases[j]
                start = perf_counter_ns()
                call(ex, 1000)
                elapsed = (perf_counter_ns() - start) / 1e6
                if i >= WARM_UP:
                    samples[j].append(elapsed)
    count = page.evaluate("window.n")
    if count < 2 * (PAIRS + WARM_UP):
        raise RuntimeError("Timer did not advance")
    reports = []
    for sample, writer in zip(samples, (old, new), strict=True):
        events = [json.loads(s) for s in writer.path.read_text(encoding="utf-8").splitlines()]
        steps = clock_steps(events)
        if len(steps) != (PAIRS + WARM_UP if writer is new else 0):
            raise RuntimeError("Missing or unexpected dispatch metadata")
        if len(events) != 2 * (PAIRS + WARM_UP) or any(
            e.get("status", "ok") != "ok" for e in events
        ):
            raise RuntimeError("Incomplete steps")
        reports.append(
            {
                "median_ms": median(sample),
                "p95_ms": sorted(sample)[math.ceil(len(sample) * 0.95) - 1],
                "bytes_per_step": writer.path.stat().st_size / (PAIRS + WARM_UP),
            }
        )
    return {"pairs": PAIRS, "before": reports[0], "after": reports[1], "ticks": count}


if __name__ == "__main__":
    browser = PlaywrightCdpEngine(headed=False)
    try:
        browser.start()
        with tempfile.TemporaryDirectory() as tmp:
            print(json.dumps(measure(browser, Path(tmp))))
    finally:
        browser.stop()
