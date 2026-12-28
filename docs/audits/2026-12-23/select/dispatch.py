"""Paired local Chromium probe for native dropdown evidence and value/label collisions."""

import json
import statistics
import tempfile
from pathlib import Path
from time import perf_counter

from testence.dsl import Actions, StepFailed
from testence.engine import Capability, Target, require_capabilities
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

SLOT = Target("css", "select.slot")
FORM = """<select class="slot"><option value="day">Noon</option>
<option value="night">Evening</option></select>"""
COLLISION = """<select class="slot" onchange="window.changes++">
<option value="initial">Pick one</option><option value="other">wanted</option>
<option value="wanted">Correct</option></select><script>window.changes=0</script>"""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def collision(engine, ex):
    page = engine.native_page()
    page.set_content(COLLISION)
    locator = page.locator("select.slot")
    raw = locator.select_option("wanted")
    require(raw == ["other"], "Playwright collision behavior changed")
    page.set_content(COLLISION)
    try:
        ex.select(SLOT, "wanted")
        verdict = "returned"
    except StepFailed:
        verdict = "rejected"
    return {
        "raw_selected_wrong_value": raw == ["other"],
        "dsl": verdict,
        "dsl_selected_wrong_value": locator.input_value() == "other",
        "changes": page.evaluate("window.changes"),
    }


def pairs(engine, ex, mode):
    page = engine.native_page()
    page.set_content(FORM)
    timings = {False: [], True: []}
    # Use the old step envelope against the same current engine. Only the
    # instrumentation difference is timed, excluding the new value guard.
    for i in range(54):
        for typed in (False, True) if i % 2 else (True, False):
            engine.reset_taps()
            start = perf_counter()
            if typed:
                if mode == "label":
                    ex.select(SLOT, label="Evening")
                else:
                    ex.select(SLOT, "night")
            else:
                shown = "label 'Evening'" if mode == "label" else "'night'"
                with ex.step(f"select {shown} in {SLOT.describe()}", SLOT):
                    require_capabilities(engine, "select", Capability.DOM)
                    if mode == "label":
                        ex._engine_method("select_label")(SLOT, "Evening")
                    else:
                        engine.select(SLOT, "night")
            elapsed = (perf_counter() - start) * 1000
            require(page.locator("select.slot").input_value() == "night", "wrong field value")
            engine.select(SLOT, "day")
            require(page.locator("select.slot").input_value() == "day", "reset failed")
            if i >= 4:
                timings[typed].append(elapsed)
    return {
        "n": len(timings[True]),
        "median_ms": [round(statistics.median(timings[k]), 3) for k in (False, True)],
        "p95_ms": [round(sorted(timings[k])[47], 3) for k in (False, True)],
    }


def main():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    with tempfile.TemporaryDirectory() as root:
        writer = EvidenceWriter(Path(root))
        try:
            engine.start()
            engine.timeout_ms = 1500
            ex = Actions(engine, writer, "timing")
            rows = {k: pairs(engine, ex, k) for k in ("value", "label")}
            rows["collision"] = collision(engine, ex)
            print(json.dumps(rows))
        finally:
            writer.close()
            engine.stop()


if __name__ == "__main__":
    main()
