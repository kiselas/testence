"""Opt-in S8-141. Bound long native reads on synthetic Chromium pages."""

import argparse
import json
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from probe import METER, SELECTOR, TARGET, bracket, report, tick

from testence.engine import Target, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine

SETUP = """([text,delay])=>{
  document.body.innerHTML='<div id="signal">Pending</div>';
  const el=document.querySelector('#signal');
  el.hidden=!text;
  window.changed=null;
  window.polls=0;
  setTimeout(()=>{
    el.hidden=false;
    el.textContent='Ready';
    if (!el.getBoundingClientRect().width) throw Error('missing layout');
    window.changed=performance.now();
  },delay);
}"""


@contextmanager
def cap_tail(engine, old):
    """Keep the original schedule in the baseline and run the actual engine in the other arm."""
    original = engine._wait_for_node
    calls = []

    def node(locator, state, timeout_ms, *, text):
        calls.append(timeout_ms)
        return original(locator, state, timeout_ms, text=text)

    windows = () if old else playwright_cdp._LONG_VISIBILITY_WINDOWS
    with (
        patch.object(engine, "_wait_for_node", node),
        patch.object(playwright_cdp, "_LONG_VISIBILITY_WINDOWS", windows),
    ):
        yield calls


def controls(engine, page):
    for old in (True, False):
        with cap_tail(engine, old) as calls:
            page.set_content('<div id="signal">Ready</div><iframe></iframe>')
            with engine.frame(Target("css", "iframe")):
                engine.eval_js("""() => {
                    document.body.innerHTML='<div id="signal">Pending</div>'
                    setTimeout(()=>document.querySelector('#signal').textContent='Ready',2750)
                }""")
                start = tick()
                engine.expect_text(TARGET, "Ready", timeout_ms=10000)
                assert tick() - start >= 2700
                assert (2450 in calls) != old
            page.set_content('<div id="signal" hidden>Pending</div>')
            page.evaluate("""() => setTimeout(()=>{
              signal.hidden=false;
              signal.insertAdjacentHTML('afterend','<div id="signal">Ready</div>');
            },2550)""")
            try:
                engine.expect_visible(TARGET, timeout_ms=10000)
            except PlaywrightError as exc:
                assert "strict mode violation" in str(exc)
            else:
                raise AssertionError("late ambiguous match accepted")
            page.set_content('<div id="signal" style="height:25px"><span hidden>Ready</span></div>')
            try:
                engine.expect_text(TARGET, "Ready", timeout_ms=5000)
            except AssertionError as exc:
                assert isinstance(exc.__cause__, PlaywrightTimeout)
            else:
                raise AssertionError("hidden text accepted")
            page.set_content('<div id="signal" hidden>Ready</div>')
            calls.clear()
            page.evaluate("() => setTimeout(()=>signal.hidden=false,5150)")
            try:
                engine.expect_visible(TARGET, timeout_ms=5000)
            except AssertionError as exc:
                assert isinstance(exc.__cause__, PlaywrightTimeout)
            else:
                raise AssertionError("deadline exceeded")
            assert (2450 in calls) != old and min(calls) > 0
            page.wait_for_function("() => !signal.hidden", timeout=2000)
            page.set_content('<div id="signal">Ready</div>')
            calls.clear()
            engine._context.tracing.start()
            try:
                with patch.object(engine, "_tracing", True):
                    engine.expect_visible(TARGET, timeout_ms=10000)
                    engine.expect_text(TARGET, "Ready", timeout_ms=10000)
                    assert not calls
            finally:
                engine._context.tracing.stop()
        print("controls passed", "baseline" if old else "candidate", flush=True)


def sample(engine, page, mode, delay, old, meter):
    target = METER if meter else TARGET
    with cap_tail(engine, old) as calls:
        page.evaluate(SETUP, [mode == "text", delay])
        start = tick()
        try:
            if mode == "text":
                engine.expect_text(target, "Ready", timeout_ms=10000)
            else:
                engine.expect_visible(target, timeout_ms=10000)
        except Exception:
            print("failed", mode, delay, old, meter, tick() - start, calls, flush=True)
            raise
        end = tick()
    changed, ready, polls = page.evaluate("""() => [
        window.changed,document.querySelectorAll('#signal').length===1
        && signal.innerText==='Ready' && !!signal.getBoundingClientRect().width,
        window.polls]""")
    assert changed is not None and ready and (polls > 0) == meter
    assert (2450 in calls) != old and min(calls) > 0
    return dict(
        block=0,
        mode=mode,
        delay=delay,
        old=old,
        meter=meter,
        ms=end - start,
        end=end,
        changed=changed,
        calls=len(calls),
        polls=polls,
        windows=calls,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--holdout", action="store_true")
    args = parser.parse_args()
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    rows = []
    engine.start()
    try:
        page = engine._require_page()
        engine._pw.selectors.register("meter", SELECTOR)
        controls(engine, page)
        for mode, delays in (
            ("text", [2761, 2892, 2971, 3025, 3114, 3198, 3294, 3372]),
            ("visible", [7711, 7844, 7977, 8038, 8172, 8265]),
        ):
            if args.holdout:
                delays = (
                    [2694, 2816, 2917, 3078, 3166, 3222, 3348, 3441]
                    if mode == "text"
                    else [7676, 7809, 7892, 8081, 8114, 8322]
                )
            for i, delay in enumerate([*delays, 3000 if mode == "text" else 8000]):
                meter = i == len(delays)
                order = (False, True) if (i + args.reverse) % 2 else (True, False)
                clocks = bracket(page)
                pair = [sample(engine, page, mode, delay, old, meter) for old in order]
                clocks += bracket(page)
                lo = max(a - b - 1 for a, b, _ in clocks)
                hi = min(c - b + 1 for _, b, c in clocks)
                assert lo <= hi
                for row in pair:
                    row.update(
                        lag=row["end"] - row["changed"] - (lo + hi) / 2, uncertainty=(hi - lo) / 2
                    )
                    assert row["lag"] >= -row["uncertainty"]
                    rows.append(row)
                print("pair", mode, delay, [round(r["lag"], 1) for r in pair], flush=True)
    finally:
        engine.stop()
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(rows, output)
    for mode in ("text", "visible"):
        print(mode)
        report([r for r in rows if r["mode"] == mode])
    print("combined")
    report(rows)


if __name__ == "__main__":
    main()
