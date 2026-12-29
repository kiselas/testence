"""Compare fresh Chromium diagnostic reads with known CSS match counts."""

import argparse
import json
from importlib.metadata import version
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from typing import Any
from unittest.mock import patch

from testence.engine import Target, playwright_cdp, playwright_wait
from testence.engine.playwright_cdp import PlaywrightCdpEngine

CASES = {
    "summary": (
        ".summary .total dd",
        '<div class="summary"><dl class="total"><dd>{}</dd></dl></div>',
    ),
    "inspector": ("aside.inspector h3", '<aside class="inspector"><h3>{}</h3></aside>'),
}
PAIRS = 12
READS = 20


def measure(engine, shape, size, reverse):
    page = engine.native_page()
    selector, template = CASES[shape]
    target = Target("css", selector)
    page.set_content("<!doctype html>" + "".join(template.format(i) for i in range(size)))
    locator = page.locator(selector)
    assert locator.count() == size
    assert playwright_wait.is_simple_css(locator, selector)
    assert not playwright_wait.simple_css_syntax(selector)
    assert playwright_wait.is_scan_css(locator, selector)
    assert engine._scope is page and not engine._tracing

    # Keep both arms on the same live document. The control restores
    # the previous eligibility rule for this one audited selector.
    def prior(loc, value):
        return (
            playwright_wait._driver_version == "1.62.0"
            and type(loc) is playwright_wait.Locator
            and getattr(getattr(loc, "_impl_obj", None), "_selector", None) == value
            and playwright_wait.simple_css_syntax(value)
        )

    pairs = []
    for i in range(-1, PAIRS):
        # A new first match in every block catches stale diagnostic results.
        locator.first.evaluate("(node, n) => node.textContent = 'Value ' + n", i)
        reference = locator.evaluate_all(engine._FIRST_FINGERPRINT)
        assert reference["text"] == f"Value {i}"
        first = (i + int(reverse)) % 2
        record: dict[str, Any] = {"first": first}
        for index in (first, 1 - first):
            selected = playwright_wait.is_simple_css if index else prior
            samples = []
            with patch.object(playwright_cdp, "is_simple_css", selected):
                for _ in range(READS):
                    start = perf_counter_ns()
                    value = engine.element_fingerprint(target)
                    elapsed = perf_counter_ns() - start
                    assert value == reference and elapsed > 0
                    samples.append(elapsed)
            record["direct" if index else "scan"] = samples
        if i >= 0:
            pairs.append(record)

    def saving(quantile):
        return median(100 * (1 - quantile(row["direct"]) / quantile(row["scan"])) for row in pairs)

    return {
        "size": size,
        "shape": shape,
        "samples_ns": pairs,
        "paired_p50_saving_pct": saving(median),
        "paired_p95_saving_pct": saving(lambda xs: sorted(xs)[ceil(0.95 * len(xs)) - 1]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    if not __debug__ or version("playwright") != "1.62.0":
        raise RuntimeError("Enable validation and use the audited 1.62.0 binding")
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, trace="off")
    try:
        engine.start()
        report = [measure(engine, shape, n, args.reverse) for shape in CASES for n in (1, 50, 500)]
    finally:
        engine.stop()
    with args.out.open("x", encoding="utf-8") as file:
        json.dump(
            {"reverse": args.reverse, "playwright": version("playwright"), "results": report},
            file,
            allow_nan=False,
        )


if __name__ == "__main__":
    main()
