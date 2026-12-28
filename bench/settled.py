"""Compare visible handle reuse with a second lookup under the same geometry contract."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from contextlib import nullcontext
from unittest.mock import patch

from playwright._impl._connection import Channel

from testence.engine import Target, playwright_cdp, playwright_wait

PANEL = Target("role", "button", name="Panel")
CHILD = Target("css", "iframe")
HTML = '<button style="width:120px;height:40px">Panel</button>'
EXPECTED = {
    "separate": ["waitForSelector", "waitForSelector", "evaluateExpression", "dispose"],
    "reuse": ["waitForSelector", "evalOnSelectorAll", "dispose"],
}
BOX_COMMANDS = {
    "separate": EXPECTED["reuse"]
    + ["waitForSelector", "boundingBox", "evalOnSelectorAll", "dispose"],
    "reuse": [
        "waitForSelector",
        "evalOnSelectorAll",
        "boundingBox",
        "evalOnSelectorAll",
        "dispose",
    ],
}


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def measure(engine, arm):
    selector = playwright_wait.page_selector if arm == "reuse" else lambda *_: None
    with patch.object(playwright_cdp, "page_selector", selector):
        start = time.perf_counter_ns()
        engine.expect_settled(PANEL, timeout_ms=2000)
        ms = (time.perf_counter_ns() - start) / 1e6
    (row,) = engine.wait_ledger()
    require(row["op"] == "expect_settled" and row["ok"], "missing settlement")
    engine.reset_taps()
    return ms


def measure_box(engine, arm, reference):
    start = time.perf_counter_ns()
    if arm == "separate":
        engine.expect_settled(PANEL)
        box = engine.bounding_box(PANEL)
    else:
        box = engine.settled_bounding_box(PANEL)
    ms = (time.perf_counter_ns() - start) / 1e6
    require(box == reference, "changed native page coordinates")
    settle, geometry = engine.wait_ledger()
    require(settle["op"] == "expect_settled" and settle["ok"], "missing settlement")
    require(geometry["op"] == "box" and geometry["ok"], "missing geometry")
    engine.reset_taps()
    return ms


def commands(engine, arm, reference=None):
    calls = []
    states = []
    original = Channel.send

    async def audit(self, method, timeout_calculator, params=None, *args, **kwargs):
        calls.append(method)
        if method == "waitForSelector":
            require(params["strict"] is True, "non-strict wait")
            states.append(params["state"])
        return await original(self, method, timeout_calculator, params, *args, **kwargs)

    with patch.object(Channel, "send", audit):
        if reference is None:
            measure(engine, arm)
        else:
            measure_box(engine, arm, reference)
    expected = BOX_COMMANDS if reference is not None else EXPECTED
    second = "visible" if reference is not None else "attached"
    require(calls == expected[arm], f"unexpected command sequence {calls}")
    require(states == (["visible"] if arm == "reuse" else ["visible", second]), "state")
    return calls


def study(engine, frame, *, include_box=False):
    page = engine.native_page()
    # The outer document has no matching element for the frame control.
    page.set_content(f"<iframe srcdoc='{HTML}'></iframe>" if frame else HTML)
    with engine.frame(CHILD) if frame else nullcontext():
        engine.reset_taps()
        locator = engine._locate(PANEL)
        require(playwright_wait.page_selector(page, locator), "missing native selector")
        reference = locator.bounding_box() if include_box else None
        if include_box:
            require(reference is not None, "missing reference box")
        receipt = {arm: commands(engine, arm, reference) for arm in EXPECTED}
        samples: dict[str, list[float]] = {arm: [] for arm in EXPECTED}
        blocks = []
        for i in range(12):
            order = list(EXPECTED)
            if i % 2:
                order.reverse()
            elapsed: dict[str, list[float]] = {arm: [] for arm in EXPECTED}
            for arm in (*order, *reversed(order)):
                elapsed[arm].append(
                    measure_box(engine, arm, reference) if include_box else measure(engine, arm)
                )
            for arm in EXPECTED:
                samples[arm].extend(elapsed[arm])
            blocks.append(sum(elapsed["separate"]) - sum(elapsed["reuse"]))
        box = locator.bounding_box()
        require(box and box["width"] == 120 and box["height"] == 40, "wrong panel geometry")
    return {
        "commands": receipt,
        "samples_ms": samples,
        "median_ms": {k: statistics.median(v) for k, v in samples.items()},
        "p95_ms": {k: sorted(v)[math.ceil(len(v) * 0.95) - 1] for k, v in samples.items()},
        "paired_ms_saved_per_call": statistics.median(blocks) / 2,
        "faster_blocks": sum(ms > 0 for ms in blocks),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--box", action="store_true", help="include native box and final confirmation"
    )
    args = parser.parse_args()
    require(playwright_wait._driver_version == "1.62.0", "use Playwright Python 1.62.0")
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        report = {
            "page": study(engine, False, include_box=args.box),
            "iframe": study(engine, True, include_box=args.box),
        }
        print(json.dumps(report, allow_nan=False))
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
