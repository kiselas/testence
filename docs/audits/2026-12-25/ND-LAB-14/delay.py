"""Check sensitivity to short updates including the old 15 ms split."""

import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from waits import WINDOW, replay, schedule

from testence.engine.playwright_cdp import PlaywrightCdpEngine


def main(path, n):
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    target = replay["TARGETS"]["report"]
    try:
        engine.start()
        page = engine.native_page()
        with path.open("x", encoding="utf-8") as stream:
            for size in (1, 1000):
                page.set_content("<!doctype html>" + replay["markup"]("report", size))
                engine.expect_text(target, "Order")
                for delay in (0, 10, 20, 60):
                    pairs = []
                    for i in range(n):
                        first = i % 2
                        arms = [None, None]
                        for arm in (first, 1 - first):
                            with schedule(engine, arm) as windows:
                                start = perf_counter_ns()
                                page.evaluate(
                                    """delay=>{
                                    const node=document.getElementById("picked")
                                    node.textContent="Pending"
                                    setTimeout(()=>node.textContent="Ready",delay)
                                }""",
                                    delay,
                                )
                                engine.expect_text(target, "Ready", timeout_ms=1500)
                                elapsed = (perf_counter_ns() - start) / 1e6
                            assert page.locator("#picked").inner_text() == "Ready"
                            assert windows[0][0] == (WINDOW if arm else 15)
                            arms[arm] = dict(ms=elapsed, windows=windows)
                        pairs.append(arms)
                        print(
                            json.dumps(dict(size=size, delay=delay, i=i, arms=arms)),
                            file=stream,
                            flush=True,
                        )
                    print(
                        size,
                        delay,
                        *(round(median(r[arm]["ms"] for r in pairs), 2) for arm in (0, 1)),
                        flush=True,
                    )
    finally:
        engine.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=int, default=10)
    args = parser.parse_args()
    main(args.out, args.pairs)
