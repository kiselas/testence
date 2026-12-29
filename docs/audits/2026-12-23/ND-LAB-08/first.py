"""Cost of requesting the first CSS diagnostic node without collecting every match."""

import argparse
import json
import runpy
import time
from pathlib import Path
from unittest.mock import patch

from testence.engine import Target, playwright_wait
from testence.engine.playwright_cdp import PlaywrightCdpEngine

report = runpy.run_path(str(Path(__file__).resolve().parents[1] / "ND-LAB-05/role.py"))["report"]
ONE = "root.querySelector(selector)"
ALL = "root.querySelectorAll(selector)[0]"
SELECTORS = (".menu .current", ".menu .row", ".menu .last", ".missing")
clock = time.perf_counter_ns


def main(root, reverse):
    root.mkdir(exist_ok=False)
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    script = engine._DIRECT_FINGERPRINT
    variants = [script.replace(ONE, ALL), script.replace(ALL, ONE)]
    assert variants[0] != variants[1]
    try:
        engine.start()
        page = engine.native_page()
        print(page.context.browser.version)
        for size in (10000, 50) if reverse else (50, 10000):
            page.goto("about:blank")
            page.set_content(
                """<!doctype html><main class=menu>
                <span class="row current" id=first>Opened</span>"""
                + "<span class=row>Other</span>" * size
                + '<span class="row last" id=last>Last</span></main>'
            )
            samples = {k: [] for k in SELECTORS}
            for selector in SELECTORS:
                assert playwright_wait.is_simple_css(page.locator(selector), selector)
            for i in range(-4, 40):
                page.locator("#first").evaluate("(el,n)=>el.textContent=String(n)", i)
                for selector in SELECTORS[i % 4 :] + SELECTORS[: i % 4]:
                    target = Target("css", selector)
                    times = [0, 0]
                    first = (i + reverse) % 2
                    for arm in (first, 1 - first):
                        with patch.object(engine, "_DIRECT_FINGERPRINT", variants[arm]):
                            start = clock()
                            result = engine.element_fingerprint(target)
                            times[arm] = (clock() - start) / 1e6
                        if selector == ".missing":
                            assert result == {}
                        elif selector.endswith(".last"):
                            assert result["id"] == "last" and result["text"] == "Last"
                        else:
                            assert result["id"] == "first" and result["text"] == str(i)
                    if i >= 0:
                        samples[selector].append(times)
            (root / f"{size}.json").write_text(json.dumps(samples, indent=2))
            for key, rows in samples.items():
                report(f"{size}/{key}", rows)
    finally:
        engine.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    main(args.out.resolve(), args.reverse)
