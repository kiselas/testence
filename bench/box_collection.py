"""Measure indexed versus identity-checked native geometry on a stable synthetic list."""

from __future__ import annotations

import json
import math
import statistics
import time
from contextlib import nullcontext
from unittest.mock import patch

from playwright._impl._connection import Channel

from testence.engine import Target, playwright_cdp, playwright_wait

ITEM = Target("css", ".card")
FRAME = Target("css", "iframe")
ARMS = ("indexed", "collection")


def indexed(engine, minimum):
    """Previous boxes reader on a stable page. Keep both original count reads."""
    engine.wait_for_count(ITEM, minimum)
    locator = engine._locate(ITEM)
    result = []
    with engine._timed("boxes", ITEM.describe()):
        for i in range(locator.count()):
            box = locator.nth(i).bounding_box(timeout=engine.timeout_ms)
            if box is not None:
                result.append(playwright_cdp._box(box))
    return result


def measure(engine, arm, n, expected):
    read = indexed if arm == "indexed" else lambda e, size: e.bounding_boxes_at_least(ITEM, size)
    start = time.perf_counter_ns()
    rows = read(engine, n)
    elapsed = (time.perf_counter_ns() - start) / 1e6
    (wait,) = engine.wait_ledger()
    if rows != expected or wait["op"] != "boxes" or wait["ok"] is not True:
        raise AssertionError(f"geometry or ledger mismatch on {arm} with {n} nodes")
    engine.reset_taps()
    return elapsed


def audit(engine, arm, n, expected):
    original = Channel.send
    calls = []

    async def record(self, method, timeout_calculator, params=None, *args, **kwargs):
        calls.append(method)
        if method == "waitForSelector" and (
            params.get("strict") is not True or params.get("state") != "attached"
        ):
            raise AssertionError("incorrect readiness check")
        return await original(self, method, timeout_calculator, params, *args, **kwargs)

    with patch.object(Channel, "send", record):
        measure(engine, arm, n, expected)
    wanted = ["waitForSelector"]
    if arm == "indexed":
        wanted += ["queryCount", "queryCount"] + ["waitForSelector", "boundingBox", "dispose"] * n
    else:
        wanted += (
            ["querySelectorAll"] + ["boundingBox"] * n + ["evalOnSelectorAll"] + ["dispose"] * n
        )
    if calls != wanted:
        raise AssertionError(f"unexpected {arm} commands {calls}")
    return len(calls)


def study(engine, frame, n):
    html = "<!doctype html><style>body{margin:0}.card{height:8px}</style>" + "".join(
        f'<div class=card style="width:{i + 20}px"></div>' for i in range(n)
    )
    if frame:
        html = f"""<!doctype html><iframe style="position:fixed;left:15px;top:24px;border:0" srcdoc='{html}'></iframe>"""
    engine.native_page().set_content(html)
    expected = [
        dict(x=15 if frame else 0, y=(24 if frame else 0) + 8 * i, width=20 + i, height=8)
        for i in range(n)
    ]
    with engine.frame(FRAME) if frame else nullcontext():
        engine.reset_taps()
        commands = {arm: audit(engine, arm, n, expected) for arm in ARMS}
        samples: dict[str, list[float]] = {arm: [] for arm in ARMS}
        savings = []
        for i in range(6):
            order = ARMS if i % 2 == 0 else ARMS[::-1]
            delta = 0.0
            for arm in (*order, *reversed(order)):
                elapsed = measure(engine, arm, n, expected)
                samples[arm].append(elapsed)
                delta += elapsed if arm == "indexed" else -elapsed
            savings.append(delta / 2)
    return {
        "frame": frame,
        "n": n,
        "commands": commands,
        "samples_ms": samples,
        "median_ms": {k: statistics.median(v) for k, v in samples.items()},
        "p95_ms": {k: sorted(v)[math.ceil(len(v) * 0.95) - 1] for k, v in samples.items()},
        "paired_ms_saved": statistics.median(savings),
        "faster_blocks": sum(delta > 0 for delta in savings),
    }


def main():
    if playwright_wait._driver_version != "1.62.0":
        raise RuntimeError("Command sequence requires Playwright Python 1.62.0")
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        for frame in (False, True):
            for n in (1, 3, 20, 100):
                print(json.dumps(study(engine, frame, n), allow_nan=False), flush=True)
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
