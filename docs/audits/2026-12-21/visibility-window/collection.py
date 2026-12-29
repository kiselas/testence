"""S8-148. Compare the public text modes and a single-query collection prototype."""

import argparse
import json
import random
import re
import time
from pathlib import Path
from unittest.mock import patch

from cost import SETUP, TARGET, Renderer
from early import ARM
from early_summary import summarize
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from probe import bracket, tick

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.engine.playwright_wait import visible_only
from testence.engine.rendered_text import rendered_text

ARMS = ["ordinary", "unique", "prototype"]


def prototype(engine, target, text, timeout_ms, exact=True):
    # Guard the selected collection AFTER the content match, but BEFORE
    # layout filtering. This is deliberately separate from the shipped method.
    deadline = time.monotonic() + timeout_ms / 1000
    matcher = re.compile(rf"^\s*{re.escape(text)}\s*$") if exact else text
    match = engine._locate(target).filter(has_text=matcher).locator("testence_rendered=d0")
    result = visible_only(match.locator(rendered_text(text, exact)))
    scope = engine._scope or engine._require_page()
    both = scope.locator("testence_rendered=begin").or_(result)
    remaining = engine._remaining_read_budget(deadline, timeout_ms, "prototype")
    engine._wait_for_visibility(both, remaining, text=True)
    if time.monotonic() > deadline:
        raise PlaywrightTimeout("late prototype")


def controls(engine, page):
    field = Target("css", "b")
    for exact in (True, False):
        page.set_content("<b>Ready</b><b>Pending</b>")
        engine.expect_text(field, "Ready", exact=exact)
        prototype(engine, field, "Ready", 1000, exact)
        try:
            engine.expect_unique_text(field, "Ready", exact=exact)
        except PlaywrightError as exc:
            assert "ambiguous text target" in str(exc)
        else:
            raise AssertionError("mixed-state duplicate")
        for extra in ("<b>Ready</b>", "<b hidden>Ready</b>", "<b><i hidden>Ready</i></b>"):
            page.set_content("<b>Ready</b>" + extra)
            for name in ("ordinary", "prototype"):
                try:
                    if name == "ordinary":
                        engine.expect_text(field, "Ready", timeout_ms=1000, exact=exact)
                    else:
                        prototype(engine, field, "Ready", 1000, exact)
                except PlaywrightError as exc:
                    expected = (
                        "strict mode violation" if name == "ordinary" else "ambiguous text target"
                    )
                    assert expected in str(exc)
                else:
                    raise AssertionError(name + " missed duplicate")
        page.set_content('<b style="display:block;height:20px"><i hidden>Ready</i></b>')
        try:
            prototype(engine, field, "Ready", 300, exact)
        except PlaywrightTimeout:
            pass
        else:
            raise AssertionError("hidden text")
    print("collection controls passed", flush=True)


def sample(engine, page, meter, size, delay, name):
    calls = []
    original = engine._wait_for_node

    def record(locator, state, timeout_ms, *, text):
        calls.append(timeout_ms)
        return original(locator, state, timeout_ms, text=text)

    with patch.object(engine, "_wait_for_node", record):
        meter.js("statusReads=0")
        before = meter.counters()
        page.evaluate(ARM, delay)
        start = tick()
        if name == "ordinary":
            engine.expect_text(TARGET, "Ready", timeout_ms=1500)
        elif name == "unique":
            engine.expect_unique_text(TARGET, "Ready", timeout_ms=1500)
        else:
            assert name == "prototype"
            prototype(engine, TARGET, "Ready", 1500)
        end = tick()
        work = meter.delta(before)
        reads = meter.js("statusReads")
    changed, ok = page.evaluate("""()=>[window.changed,
        cell.innerText==="Ready" && !!cell.getBoundingClientRect().width
        && cell.parentElement.querySelector("strong").innerText==="Wanted"]""")
    assert changed is not None and ok and calls[0] == 15 and min(calls) > 0
    assert min(len(calls), reads) >= (2 if name == "ordinary" else 1)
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
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args()
    if args.summary:
        summarize(args.root, "kl", ARMS)
        return
    path = args.root / ("early-l.jsonl" if args.reverse else "early-k.jsonl")
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        page = engine._require_page()
        controls(engine, page)
        assert page.evaluate(SETUP, 1) == 1
        engine.expect_visible(TARGET)
        meter = Renderer(engine, page)
        meter.calibrate(engine, page)
        with path.open("x", encoding="utf-8") as stream:
            for n in (1000, 50, 1) if args.reverse else (1, 50, 1000):
                assert page.evaluate(SETUP, n) == n
                for arm in ARMS:
                    sample(engine, page, meter, n, 0, arm)
                for block in range(4):
                    rng = random.Random(8148 + block)
                    delays = (
                        0,
                        0,
                        0,
                        0,
                        *[rng.randrange(t, t + 15) for t in range(1, 91, 15)],
                        *[rng.randrange(t, t + 60) for t in range(100, 400, 60)],
                    )
                    for slot, delay in enumerate(delays):
                        cut = (slot + block) % 3
                        names = ARMS[cut:] + ARMS[:cut]
                        if args.reverse:
                            names.reverse()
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
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
