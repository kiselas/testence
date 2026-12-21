"""Measure visibility detection lag on synthetic pages with host/renderer clock brackets."""

import argparse
import json
import math
import random
import statistics
import time
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine

TARGET = Target("css", "#signal")
METER = Target("css", "meter=signal")
SETUP = """([mode, delay]) => {
  document.body.innerHTML='<div id="signal">Saved</div>';
  const el=document.querySelector('#signal');
  el.hidden=mode==='visible';
  window.polls=0;
  window.changed=null;
  const change=()=>{
    if(mode==='removed') el.remove();
    else el.hidden=mode==='hidden';
    const visible=!!el.getBoundingClientRect().width;
    if(visible!==(mode==='visible')) throw Error("wrong state");
    window.changed=performance.now();
  };
  if(delay===0) change();
  else setTimeout(change,delay);
}"""
# A separate workload counts in-browser selector calls. Do not mix its
# timings with those for the uninstrumented CSS selector.
SELECTOR = """({
 query(root,id) {window.polls++;return root.querySelector('#'+id)},
 queryAll(root,id) {window.polls++;return Array.from(root.querySelectorAll('#'+id))}
})"""


def tick():
    return time.monotonic_ns() / 1e6


def bracket(page):
    return [(tick(), page.evaluate("performance.now()"), tick()) for _ in range(3)]


WINDOWS = {
    "wide": (100, 245, 245, 245, 250, 250, 250, 250),
    "single": (100, 100, 100, 245, 250, 250, 250, 250, 250),
    "merged": (100, 200, 245, 250, 250, 250, 250, 250),
}


def replay(engine, locator, budget, state, candidate):
    """Replay an experimental schedule against the unchanged engine cadence."""
    assert not engine._tracing and budget >= 500 and state in ("visible", "hidden")
    deadline = time.monotonic() + budget / 1000
    remaining = budget
    for window in WINDOWS[candidate]:
        if remaining <= window:
            break
        try:
            engine._wait_for_node(locator, state, window, text=False)
            return
        except PlaywrightTimeout:
            remaining = math.ceil((deadline - time.monotonic()) * 1000)
            if remaining <= 0:
                raise
    engine._wait_for_node(locator, state, remaining, text=False)


def schedule(engine, old, candidate):
    if old:
        return engine._wait_for_visibility

    def wait(locator, budget, state="visible"):
        replay(engine, locator, budget, state, candidate)

    return wait


def sample(engine, page, mode, delay, old, meter, candidate):
    check = engine.expect_visible if mode == "visible" else engine.expect_hidden
    target = METER if meter else TARGET
    probe = engine._wait_for_node
    calls = []

    def record(locator, state, timeout_ms, *, text):
        calls.append((timeout_ms, tick() - start))
        return probe(locator, state, timeout_ms, text=text)

    with (
        patch.object(engine, "_wait_for_visibility", schedule(engine, old, candidate)),
        patch.object(engine, "_wait_for_node", record),
    ):
        page.evaluate(SETUP, [mode, delay])
        start = tick()
        try:
            check(target, timeout_ms=2200)
        except Exception:
            print(
                "failed",
                mode,
                delay,
                old,
                meter,
                "calls (budget, start ms)",
                calls,
                "elapsed",
                tick() - start,
                flush=True,
            )
            try:
                print(
                    "renderer (changed, now)",
                    page.evaluate("[window.changed, performance.now()]"),
                    flush=True,
                )
            except PlaywrightError:
                print("renderer unavailable", flush=True)
            raise
        end = tick()
    changed, visible, count, polls = page.evaluate("""() => [
        window.changed,!!document.querySelector('#signal')?.getBoundingClientRect().width,
        document.querySelectorAll('#signal').length,window.polls]""")
    assert changed is not None and visible == (mode == "visible") and count == (mode != "removed")
    assert calls and all(budget > 0 for budget, _ in calls)
    assert (polls > 0) == meter
    return dict(
        mode=mode,
        delay=delay,
        old=old,
        candidate=candidate,
        meter=meter,
        ms=end - start,
        end=end,
        changed=changed,
        calls=len(calls),
        polls=polls,
    )


def controls(engine, page, candidate):
    for old in (True, False):
        with patch.object(engine, "_wait_for_visibility", schedule(engine, old, candidate)):
            page.set_content('<div id="signal">One</div><div id="signal">Two</div>')
            for check in (engine.expect_visible, engine.expect_hidden):
                try:
                    check(TARGET, timeout_ms=650)
                except (PlaywrightError, AssertionError) as exc:
                    assert "strict mode violation" in str(exc)
                else:
                    raise AssertionError("ambiguous selector accepted")
            # A brief visible state is a valid observation, never evidence of persistence.
            page.set_content('<div id="signal" hidden>Saved</div>')
            page.evaluate("""() => setTimeout(()=>{
                signal.hidden=false; setTimeout(()=>signal.hidden=true,150)
            },390)""")
            engine.expect_visible(TARGET, timeout_ms=1000)
            engine.expect_hidden(TARGET, timeout_ms=1000)
            # A renderer stuck beyond the deadline must not yield success.
            page.evaluate("""() => setTimeout(()=>{
                const until=performance.now()+900;
                while(performance.now()<until) {}
                signal.hidden=false
            },40)""")
            try:
                engine.expect_visible(TARGET, timeout_ms=600)
            except AssertionError as exc:
                assert isinstance(exc.__cause__, PlaywrightTimeout)
            else:
                raise AssertionError("blocked renderer accepted")
            assert page.evaluate("!signal.hidden")
    page.set_content('<div id="signal">Saved</div>')
    engine._context.tracing.start()
    try:
        with (
            patch.object(engine, "_tracing", True),
            patch.object(engine, "_wait_for_node", side_effect=AssertionError("trace split")),
        ):
            engine.expect_visible(TARGET, timeout_ms=1000)
            page.evaluate("signal.hidden=true")
            engine.expect_hidden(TARGET, timeout_ms=1000)
    finally:
        engine._context.tracing.stop()
    print("controls passed", flush=True)


def quantiles(values):
    return [
        round(statistics.median(values), 2),
        round(sorted(values)[math.ceil(len(values) * 0.95) - 1], 2),
    ]


def report(rows):
    for label, group in (
        ("ready", [r for r in rows if not r["delay"]]),
        ("short", [r for r in rows if 0 < r["delay"] < 300 and not r["meter"]]),
        ("late", [r for r in rows if r["delay"] >= 300 and not r["meter"]]),
        ("meter", [r for r in rows if r["meter"]]),
    ):
        for old in (True, False):
            arm = [r for r in group if r["old"] == old]
            if arm:
                print(
                    label,
                    "old" if old else "new",
                    len(arm),
                    "ms",
                    quantiles([r["ms"] for r in arm]),
                    "lag",
                    quantiles([r["lag"] for r in arm]),
                    "calls",
                    sum(r["calls"] for r in arm),
                    "polls",
                    sum(r["polls"] for r in arm),
                )
        if group:
            pairs = list(
                zip([r for r in group if r["old"]], [r for r in group if not r["old"]], strict=True)
            )
            assert all(a[k] == b[k] for a, b in pairs for k in ("block", "mode", "delay", "meter"))
            gains = [a["lag"] - b["lag"] for a, b in pairs]
            saved = sum(a["ms"] - b["ms"] for a, b in pairs)
            print(
                label,
                "saved ms",
                round(saved, 2),
                "percent",
                round(100 * saved / sum(a["ms"] for a, b in pairs), 2),
            )
            print(
                label,
                "paired lag reduction ms",
                round(statistics.median(gains), 2),
                "faster",
                sum(v > 0 for v in gains),
            )
    print("max clock uncertainty ms", round(max(r["uncertainty"] for r in rows), 2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--candidate", choices=("single", "wide", "merged"), default="single")
    parser.add_argument("--holdout", action="store_true")
    parser.add_argument("--seed", type=int, default=8140)
    parser.add_argument("--blocks", type=int, default=3)
    args = parser.parse_args()
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    rows = []
    engine.start()
    try:
        page = engine._require_page()
        engine._pw.selectors.register("meter", SELECTOR)
        controls(engine, page, args.candidate)
        for old in (True, False):
            for meter in (True, False):
                sample(engine, page, "visible", 0, old, meter, args.candidate)
        modes = ("visible", "hidden", "removed")
        rng = random.Random(args.seed)
        for block in range(args.blocks + 1):
            meter = block == args.blocks
            delays = (
                [135, 378, 485, 635, 740, 945]
                if meter
                else [0, 0, 45, 129, 162, 315, 375, 449, 510, 571, 639, 713, 790, 956]
            )
            if not meter and args.holdout:
                delays = [
                    0,
                    0,
                    rng.randrange(1, 100),
                    rng.randrange(100, 200),
                    rng.randrange(200, 300),
                ]
                delays.extend(rng.randrange(start, start + 80) for start in range(300, 1020, 80))
            for i, delay in enumerate(delays):
                for j, mode in enumerate(modes):
                    clocks = bracket(page)
                    order = (False, True) if (block + i + j + args.reverse) % 2 else (True, False)
                    pair = [
                        sample(engine, page, mode, delay, old, meter, args.candidate)
                        for old in order
                    ]
                    clocks += bracket(page)
                    lo = max(a - b - 1 for a, b, _ in clocks)
                    hi = min(c - b + 1 for _, b, c in clocks)
                    assert lo <= hi
                    for row in pair:
                        row.update(
                            block=block,
                            lag=row["end"] - row["changed"] - (lo + hi) / 2,
                            uncertainty=(hi - lo) / 2,
                        )
                        assert row["lag"] >= -row["uncertainty"]
                        rows.append(row)
            print("block", block, "samples", len(rows), flush=True)
    finally:
        engine.stop()
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(rows, output)
    report(rows)


if __name__ == "__main__":
    main()
