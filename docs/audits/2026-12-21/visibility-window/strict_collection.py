"""Paired renderer measurements for native collection strictness, including late pulses."""

import argparse
import json
import random
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from collection import controls
from cost import SETUP, TARGET, Renderer
from early import ARM
from early_summary import summarize
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from probe import bracket, tick

from testence.engine import Target, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine

ARMS = ["two", "combined"]

# A separate live column updates at about 30 Hz. No busy loop and no
# mutation of the checked list. The earlier series has a static page.
REDRAW = """() => {
    clearInterval(window.redraw);
    const side = document.createElement('aside');
    side.style.cssText='position:fixed;right:0;top:0;width:180px';
    const cells = Array.from({length: 32}, () => side.appendChild(document.createElement('div')));
    document.body.append(side);
    window.framesSeen = 0;
    window.redraw = setInterval(() => {
        ++window.framesSeen;
        cells.forEach((c,i) => {c.textContent = 'Queue ' + ((window.framesSeen + i) % 100);});
    },33);
}"""


def select(name):
    if name == "combined":
        return nullcontext()
    assert name == "two"
    # Same native locator and original two-stage implementation, chosen
    # once before the wait. No error or application action is retried.
    return patch.object(playwright_cdp, "text_collection", lambda *args: None)


def pulse(engine, page, delay, name):
    page.set_content("<output>Pending</output>")
    page.evaluate(
        """delay=>{
        window.seen=[];
        const el=document.querySelector("output");
        function show(text){
            el.textContent=text;
            window.seen.push([performance.now(),el.innerText,!!el.getBoundingClientRect().width]);
        }
        setTimeout(()=>{show("Ready");setTimeout(()=>show("Expired"),220)},delay)
    }""",
        delay,
    )
    field = Target("css", "output")
    with select(name):
        try:
            engine.expect_text(field, "Ready", timeout_ms=delay + 2000)
        except AssertionError as exc:
            assert isinstance(exc.__cause__, PlaywrightTimeout)
            detected = False
        else:
            detected = True
        page.wait_for_function("()=>seen.length===2", timeout=2000)
        engine.expect_text(field, "Expired", timeout_ms=1000)
    marks = page.evaluate("window.seen")
    assert [r[1:] for r in marks] == [["Ready", True], ["Expired", True]]
    print("pulse", name, delay, round(marks[1][0] - marks[0][0], 2), detected, flush=True)
    return detected


def sample(engine, page, meter, size, delay, name):
    calls = []
    original = engine._wait_for_node

    def record(locator, state, timeout_ms, *, text):
        calls.append(timeout_ms)
        return original(locator, state, timeout_ms, text=text)

    with select(name), patch.object(engine, "_wait_for_node", record):
        meter.js("statusReads=0")
        before = meter.counters()
        page.evaluate(ARM, delay)
        start = tick()
        engine.expect_text(TARGET, "Ready", timeout_ms=1500)
        end = tick()
        work = meter.delta(before)
        reads = meter.js("statusReads")
    changed, ok = page.evaluate("""()=>[window.changed,
        cell.innerText==="Ready" && !!cell.getBoundingClientRect().width
        && cell.parentElement.querySelector("strong").innerText==="Wanted"]""")
    assert changed is not None and ok and calls[0] == 15 and min(calls) > 0
    assert min(len(calls), reads) >= (2 if name == "two" else 1)
    return dict(
        name=name,
        size=size,
        delay=delay,
        ms=end - start,
        end=end,
        changed=changed,
        windows=calls,
        reads=reads,
        **work,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("letters")
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--summary", action="store_true")
    parser.add_argument("--pulse", action="store_true")
    parser.add_argument("--redraw", action="store_true")
    parser.add_argument("--seed", type=int, default=8149)
    args = parser.parse_args()
    if args.summary:
        summarize(args.root, args.letters, ARMS)
        return
    path = args.root / f"early-{args.letters[int(args.reverse)]}.jsonl"
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        page = engine._require_page()
        print("Chromium", engine._browser.version, flush=True)
        for arm in ARMS:
            with select(arm):
                controls(engine, page)
        if args.pulse:
            detections = []
            for delay in (2750, 5250):
                for name in reversed(ARMS) if args.reverse else ARMS:
                    detections.append(pulse(engine, page, delay, name))
            assert all(detections), detections
            return
        assert page.evaluate(SETUP, 1) == 1
        engine.expect_visible(TARGET)
        meter = Renderer(engine, page)
        with select("two"):
            meter.calibrate(engine, page)
        meter.js("statusReads=0")
        engine.expect_text(TARGET, "Pending")
        assert meter.js("statusReads") == 1
        with path.open("x", encoding="utf-8") as stream:
            for n in (1000, 50, 1) if args.reverse else (1, 50, 1000):
                assert page.evaluate(SETUP, n) == n
                if args.redraw:
                    page.evaluate(REDRAW)
                for arm in ARMS:
                    sample(engine, page, meter, n, 0, arm)
                for block in range(4):
                    rng = random.Random(args.seed + block)
                    delays = (
                        0,
                        0,
                        0,
                        0,
                        *[rng.randrange(t, t + 15) for t in range(1, 91, 15)],
                        *[rng.randrange(t, t + 60) for t in range(100, 400, 60)],
                    )
                    for slot, delay in enumerate(delays):
                        names = ARMS[::-1] if bool((slot + block) % 2) != args.reverse else ARMS
                        clocks = bracket(page)
                        group = [sample(engine, page, meter, n, delay, name) for name in names]
                        clocks += bracket(page)
                        lo = max(a - b - 1 for a, b, _ in clocks)
                        hi = min(c - b + 1 for _, b, c in clocks)
                        assert lo <= hi
                        for row in group:
                            row.update(
                                block=block,
                                slot=slot,
                                reverse=args.reverse,
                                uncertainty=(hi - lo) / 2,
                                lag=row["end"] - row["changed"] - (lo + hi) / 2,
                            )
                            assert row["lag"] >= -row["uncertainty"]
                            print(json.dumps(row), file=stream, flush=True)
                    print(n, block, flush=True)
                if args.redraw:
                    updates = page.evaluate("()=>{clearInterval(window.redraw);return framesSeen}")
                    assert updates > 0
                    print("updated", n, updates, flush=True)
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
