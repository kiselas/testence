"""Time strict three-way reads in Chromium. Select a checkout via PYTHONPATH."""

from __future__ import annotations

import json
import math
import statistics
import time
from contextlib import nullcontext
from pathlib import Path

import testence
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine

LABELS = ("saved", "error", "rejected")
HTML = """<section data-testid="panel">
  <span data-testid="saved" role="status" aria-label="Saved">Saved</span>
  <span data-testid="error">Error</span>
  <span data-testid="rejected">Rejected</span>
</section>"""


def measure(engine, shape):
    page = engine._require_page()
    frame = shape in ("frame", "css-frame")
    if frame:
        page.set_content('<iframe data-testid="child"></iframe><p data-testid="saved">Outside</p>')
        doc = page.frames[1]
    else:
        doc = page
    doc.set_content(HTML)
    panel = Target("testid", "panel") if shape == "within" else None
    if panel:
        doc.evaluate("""() => document.body.insertAdjacentHTML("beforeend",
            '<p data-testid="saved">Outside</p>')""")
    targets = {key: Target("testid", key, within=panel) for key in LABELS}
    if shape == "mixed":
        targets["saved"] = Target("role", "status", name="Saved")
    elif shape in ("css", "css-frame"):
        targets = {key: Target("css", f'[data-testid="{key}"]') for key in LABELS}
    elif shape == "css-mixed":
        targets["error"] = Target("css", 'span[data-testid="error"]')
    samples = []
    with engine.frame(Target("testid", "child")) if frame else nullcontext():
        for i in range(-9, 120):
            key = LABELS[i % len(LABELS)]
            doc.evaluate(
                """key => {
                for (const el of document.querySelectorAll("span"))
                    el.hidden = el.dataset.testid !== key;
            }""",
                key,
            )
            start = time.perf_counter_ns()
            result = engine.visible_outcomes(targets)
            elapsed = (time.perf_counter_ns() - start) / 1e6
            if result != [key]:
                raise AssertionError((shape, i, key, result))
            if i >= 0:
                samples.append(elapsed)
    return {
        "p50_ms": statistics.median(samples),
        "p95_ms": sorted(samples)[math.ceil(len(samples) * 0.95) - 1],
        "samples_ms": samples,
    }


def main():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        shapes = ("plain", "mixed", "within", "frame", "css", "css-mixed", "css-frame")
        results = {shape: measure(engine, shape) for shape in shapes}
        print(json.dumps({"source": str(Path(testence.__file__).resolve()), "results": results}))
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
