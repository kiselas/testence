"""Compare single strict checks on a rendered text collection, independent of polling windows."""

import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

from playwright.sync_api import Error, TimeoutError, expect

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine, text_collection, wait_text_candidate

METER = Path(__file__).resolve().parents[2] / "2026-12-26" / "ND-LAB-25" / "meter.cjs"


def assertion(locator, ms):
    expect(locator).to_be_visible(timeout=ms)


def candidate(scope):
    target = Target("css", "output")
    source = scope.locator(target.value).filter(has_text=re.compile(r"^\s*Saved\s*$"))
    return text_collection(scope, target, source, "Saved", True)


def evaluate(check, locator, timeout_ms):
    start = perf_counter_ns()
    try:
        check(locator, timeout_ms)
    except TimeoutError:
        outcome = "timeout"
    except Error as exc:
        outcome = "strict" if "strict mode violation" in str(exc) else type(exc).__name__
    except AssertionError as exc:
        outcome = "assertion-strict" if "strict mode violation" in str(exc) else "assertion"
    else:
        outcome = "ok"
    return outcome, round((perf_counter_ns() - start) / 1e6, 3)


def cases(page, check):
    states = {
        "ready": "<output>Saved</output>",
        "hidden": "<output><i hidden>Saved</i><input></output>",
        "empty": "<output>Pending</output>",
        "duplicate": "<output>Saved</output><output hidden>Saved</output>",
        "transient": """<output>Saved</output><output>Saved</output>
        <script>setTimeout(()=>document.querySelector("output").remove(),180)</script>""",
        "delayed": """<output>Pending</output>
        <script>setTimeout(()=>document.querySelector("output").textContent="Saved",45)</script>""",
        "shadow": """<main></main><script>document.querySelector('main').attachShadow({mode:'open'}).innerHTML='<output>Saved</output>'</script>""",
        "frame": """<iframe srcdoc="<output>Pending</output>"></iframe>
        <script>setTimeout(()=>{let f=document.createElement("iframe");f.srcdoc="<output>Saved</output>";document.querySelector("iframe").replaceWith(f)},60)</script>""",
    }
    outcomes = {}
    for name, markup in states.items():
        page.set_content("<!doctype html>" + markup)
        scope = page.frame_locator("iframe") if name == "frame" else page
        result, ms = evaluate(
            check, candidate(scope), 650 if name in ("frame", "delayed", "transient") else 250
        )
        outcomes[name] = result
        print(check.__name__, name, result, ms)
    extra = page.context.new_page()
    locator = candidate(extra)
    extra.close()
    result, ms = evaluate(check, locator, 250)
    print(check.__name__, "closed", result, ms)
    outcomes["closed"] = result
    return outcomes


def pilot(root):
    path = root / "probe.json"
    env = {
        "NODE_OPTIONS": os.getenv("NODE_OPTIONS", "") + f' --require="{METER.as_posix()}"',
        "LAB25_TRACE": str(path),
    }
    checks = wait_text_candidate, assertion
    with patch.dict(os.environ, env):
        engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1800)
        try:
            engine.start()
            page = engine.native_page()
            page.set_content("<output>Saved</output>")
            locator = candidate(page)
            series = [[], []]
            for i in range(-2, 40):
                for arm in (i % 2, 1 - i % 2):
                    outcome, elapsed = evaluate(checks[arm], locator, 500)
                    assert outcome == "ok"
                    if i >= 0:
                        series[arm].append(elapsed)
            for batch in series:
                print("ready", len(batch), median(batch), sum(batch), max(batch))
            before, after = [cases(page, check) for check in checks]
            print("differences", {k: [v, after[k]] for k, v in before.items() if v != after[k]})
        finally:
            engine.stop()
    trace = json.loads(path.read_text())
    selected = [
        (key, m, a, b) for key, m, a, b in trace["calls"] if m in ("waitForSelector", "expect")
    ][:84]
    assert len(selected) == 84
    for name in ("waitForSelector", "expect"):
        shapes = Counter(
            tuple(op for _, op, u, v in trace["cdp"] if u < b and v > a)
            for _, m, a, b in selected[4:]
            if m == name
        )
        print(name, shapes)
        assert shapes.total() == 40


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    pilot(Path(sys.argv[1]).resolve())
