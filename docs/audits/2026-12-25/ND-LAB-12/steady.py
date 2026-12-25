"""Interleave baseline and candidate reads on the same document after goto."""

import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

from paired import previous, prior

from testence.engine import outcome_snapshot as scan
from testence.engine.playwright_cdp import PlaywrightCdpEngine


def main(root, n, reverse):
    root.mkdir(exist_ok=False)
    browser = PlaywrightCdpEngine(headed=False, debug_port=0)
    browser.defer_render_probe = True
    try:
        browser.start()
        live = scan.fingerprint
        with (root / "steady.jsonl").open("x", encoding="utf-8") as stream:
            for size in (1000, 50, 1) if reverse else (1, 50, 1000):
                pairs = []
                for name, target in prior["TARGETS"].items():
                    path = root / f"{size}-{name}.html"
                    path.write_text(
                        "<!doctype html><meta charset=utf-8>" + prior["markup"](name, size),
                        encoding="utf-8",
                    )
                    browser.goto(path.as_uri())
                    browser.expect_text(target, "Order")
                    expected = None
                    for i in range(-4, n):
                        arms = [None, None]
                        first = (i + reverse) % 2
                        for arm in (first, 1 - first):
                            with patch.object(scan, "fingerprint", (previous, live)[arm]):
                                start = perf_counter_ns()
                                result = browser.element_fingerprint(target)
                                arms[arm] = (perf_counter_ns() - start) / 1e6
                            assert result["id"] == "picked" and result["text"] == "Order"
                            if expected is None:
                                expected = result
                            assert result == expected
                        if i >= 0:
                            pairs.append(arms)
                            print(
                                json.dumps(dict(size=size, name=name, i=i, first=first, arms=arms)),
                                file=stream,
                            )
                    assert (
                        browser._locate(target).evaluate_all(browser._FIRST_FINGERPRINT) == expected
                    )
                a, b = zip(*pairs, strict=True)
                print(
                    size,
                    len(a),
                    sum(y < x for x, y in pairs),
                    round(median(a), 3),
                    round(median(b), 3),
                    round(100 * (1 - sum(b) / sum(a)), 2),
                    flush=True,
                )
    finally:
        browser.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--pairs", type=int, default=80)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    main(args.root.resolve(), args.pairs, args.reverse)
