"""Compare text windows on the same small and large synthetic lists as cost.py."""

import argparse
import json
import math
import random
import statistics
import time
from pathlib import Path
from unittest.mock import patch

from cost import SETUP, TARGET, Renderer
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from probe import bracket, tick

from testence.engine.playwright_cdp import PlaywrightCdpEngine

ARM = """delay=>{
    cell.hidden=false;
    cell.textContent="Pending";
    window.changed=null;
    void cell.offsetWidth;
    const show=()=>{
        cell.textContent='Ready';
        if (!cell.getBoundingClientRect().width) throw Error('missing layout');
        window.changed=performance.now();
    };
    if(delay) setTimeout(show,delay); else show();
}"""
SCHEDULES = {
    "baseline": (15, 85, 100, 100),
    "dense": (95, 105, 100),
    "short": (65, 135, 100),
    "balanced": (50, 50, 100, 100),
    "shifted": (75, 25, 100, 100),
}


def sample(engine, page, meter, size, delay, name):
    wait = engine._wait_for_visibility
    original = engine._wait_for_node
    calls = []

    def record(locator, state, timeout_ms, *, text):
        calls.append(timeout_ms)
        return original(locator, state, timeout_ms, text=text)

    def candidate(locator, timeout_ms, state="visible", *, text=False, outcome=False):
        if not text or name == "baseline":
            return wait(locator, timeout_ms, state, text=text, outcome=outcome)
        assert (
            not engine._tracing and state == "visible" and not outcome and 500 <= timeout_ms <= 1500
        )
        remaining = timeout_ms
        deadline = time.monotonic() + timeout_ms / 1000
        for window in (*SCHEDULES[name], 250, 250, 250, 250, 250, 250):
            if remaining <= window:
                break
            try:
                record(locator, state, window, text=True)
                return
            except PlaywrightTimeout:
                remaining = math.ceil((deadline - time.monotonic()) * 1000)
                if remaining <= 0:
                    raise
        record(locator, state, remaining, text=True)

    with (
        patch.object(engine, "_wait_for_visibility", candidate),
        patch.object(engine, "_wait_for_node", record),
    ):
        meter.js("statusReads=0")
        before = meter.counters()
        page.evaluate(ARM, delay)
        start = tick()
        engine.expect_text(TARGET, "Ready", timeout_ms=1500)
        end = tick()
        work = meter.delta(before)
        reads = meter.js("statusReads")
    changed, ok = page.evaluate("""()=>[window.changed,
        cell.innerText==="Ready" && !!cell.getBoundingClientRect().width && cell.parentElement.querySelector("strong").innerText==="Wanted"]""")
    assert changed is not None and ok and reads >= 2 and len(calls) >= 2
    assert min(calls) > 0 and calls[0] == SCHEDULES[name][0]
    return dict(
        size=size,
        delay=delay,
        name=name,
        ms=end - start,
        end=end,
        changed=changed,
        reads=reads,
        windows=calls,
        **work,
    )


def report(rows):
    for size in sorted({r["size"] for r in rows}):
        for label, lo, hi in (
            ("ready", 0, 0),
            ("early", 1, 99),
            ("later", 100, 500),
            ("all", 0, 500),
        ):
            for name in SCHEDULES:
                subset = [
                    row
                    for row in rows
                    if row["name"] == name and row["size"] == size and lo <= row["delay"] <= hi
                ]
                if not subset:
                    continue
                lag = sorted(r["lag"] for r in subset)
                print(
                    size,
                    label,
                    name,
                    len(subset),
                    *[round(sum(r[k] for r in subset), 1) for k in ("ms", "task", "cpu", "reads")],
                    round(statistics.median(lag), 2),
                    round(lag[math.ceil(0.95 * len(lag)) - 1], 2),
                    sum(len(r["windows"]) for r in subset),
                )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--holdout", action="store_true")
    parser.add_argument("--pair", choices=("shifted", "balanced"))
    parser.add_argument("--jitter", action="store_true")
    args = parser.parse_args()
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    rows = []
    try:
        page = engine._require_page()
        page.evaluate(SETUP, 1)
        engine.expect_visible(TARGET)
        meter = Renderer(engine, page)
        meter.calibrate(engine, page)
        with args.out.open("x", encoding="utf-8") as stream:
            sizes = (1, 50, 1000) if args.holdout else (1, 1000)
            delays = (
                (0, 0, 0, 0, 17, 33, 54, 67, 81, 98, 108, 124, 187, 276, 345)
                if args.holdout
                else (0, 0, 0, 10, 28, 37, 45, 70, 90, 119, 169, 315)
            )
            for size in reversed(sizes) if args.reverse else sizes:
                assert page.evaluate(SETUP, size) == size
                engine.expect_text(TARGET, "Pending")
                variants = ["baseline", args.pair] if args.pair else ["baseline", "dense", "short"]
                for name in variants:
                    sample(engine, page, meter, size, 0, name)
                for block in range(4 if args.pair else 3):
                    if args.jitter:
                        rng = random.Random(8145 + block)
                        delays = (
                            0,
                            0,
                            0,
                            0,
                            *[rng.randrange(n, n + 15) for n in range(1, 91, 15)],
                            *[rng.randrange(n, n + 60) for n in range(100, 400, 60)],
                        )
                    for i, delay in enumerate(delays):
                        names = list(variants)
                        cut = (block + i) % len(names)
                        names = names[cut:] + names[:cut]
                        if args.reverse:
                            names.reverse()
                        clocks = bracket(page)
                        group = [sample(engine, page, meter, size, delay, name) for name in names]
                        clocks += bracket(page)
                        lo = max(a - b - 1 for a, b, _ in clocks)
                        hi = min(c - b + 1 for _, b, c in clocks)
                        assert lo <= hi
                        for row in group:
                            row.update(
                                block=block,
                                slot=i,
                                reverse=args.reverse,
                                uncertainty=(hi - lo) / 2,
                                lag=row["end"] - row["changed"] - (lo + hi) / 2,
                            )
                            assert row["lag"] >= -row["uncertainty"]
                            print(json.dumps(row), file=stream, flush=True)
                            rows.append(row)
                    print("block", size, block, flush=True)
    finally:
        engine.stop()
    report(rows)


if __name__ == "__main__":
    main()
