"""Rotate fresh isolated reads on mutable pages. Compare to the 4043416 engine."""

import argparse
import json
import runpy
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from paired import previous

from testence.engine import outcome_snapshot as scan
from testence.engine.playwright_cdp import PlaywrightCdpEngine

prior = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "2026-12-23/ND-LAB-10/repeated.py")
)


def prepare(page, css):
    row, marker, field = scan._LIST.fullmatch(css).groups()
    parents = page.locator(marker).locator("testence_scan=ancestors")
    rows = parents.and_(page.locator(row))
    locator = rows.locator(field).and_(page.locator(field))
    return (
        locator.first.locator("testence_scan=capture")
        .or_(page.locator("testence_scan=missing"))
        .first
    )


def run(path, n):
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        page = engine.native_page()
        print(page.context.browser.version, flush=True)
        with path.open("x", encoding="utf-8") as stream:
            for size in (1, 50, 1000):
                for name, target in prior["TARGETS"].items():
                    page.set_content("<!doctype html>" + prior["markup"](name, size))
                    css = target.value
                    cached = prepare(page, css)
                    rows = []
                    for i in range(-4, n):
                        page.locator("#picked").evaluate("(e,i)=>e.textContent='Order '+i", i)
                        reference = engine._locate(target).evaluate_all(engine._FIRST_FINGERPRINT)
                        assert reference["text"] == f"Order {i}" and reference["id"] == "picked"
                        arms = ["original", "current", "capture", "cached"]
                        if (i // 4) % 2:
                            arms.reverse()
                        values = {}
                        for arm in arms[i % 4 :] + arms[: i % 4]:
                            start = perf_counter_ns()
                            locator = engine._locate(target)
                            if arm in ("original", "current"):
                                result = previous(page, locator, css if arm == "current" else None)
                            else:
                                query = cached if arm == "cached" else prepare(page, css)
                                result = json.loads(query.get_attribute("data-scan", timeout=500))
                            values[arm] = (perf_counter_ns() - start) / 1e6
                            assert result == reference
                        if i >= 0:
                            rows.append(values)
                            print(
                                json.dumps(dict(size=size, name=name, i=i, values=values)),
                                file=stream,
                            )
                    print(
                        size,
                        name,
                        {key: round(median(r[key] for r in rows), 3) for key in sorted(arms)},
                        flush=True,
                    )
    finally:
        engine.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=int, default=40)
    args = parser.parse_args()
    run(args.out, args.pairs)
