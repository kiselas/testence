"""Measure diagnostic test-id snapshots against known fixtures and Playwright's locator."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine

# Keep the host order different from the preferred match order. A light DOM
# match takes precedence even if an earlier host has the same test id.
BUILD = """({size, stride}) => {
    document.body.replaceChildren();
    function append(root, id, key) {
        const el = document.createElement('button');
        el.id = id;
        el.className = 'action green';
        el.dataset.testid = key;
        el.setAttribute('aria-label', 'Change ' + id);
        el.textContent = 'Save ' + id;
        root.append(el);
    }
    function shadow(root) {
        const host = document.createElement('div');
        root.append(host);
        return host.attachShadow({mode: 'open'});
    }
    const outer = shadow(document.body);
    const inner = shadow(outer);
    append(inner, 'shadow', 'save');
    append(inner, 'deep', 'nested');
    append(shadow(document.body), 'later', 'nested');
    for (let i=0; i<size; i++) {
        const node = document.createElement('span');
        if (stride && i%stride === 0) node.dataset.testid = 'other-' + i;
        document.body.append(node);
    }
    append(document.body, 'case', 'Save');
    append(document.body, 'plain', 'save');
    append(document.body, 'duplicate', 'save');
}"""


def expected(key, node):
    if node is None:
        return {}
    return dict(
        tag="button",
        role="button",
        testid=key,
        id=node,
        ariaLabel="Change " + node,
        text="Save " + node,
        classes=["action", "green"],
    )


def measure(engine, rounds):
    page = engine._require_page()
    page.goto("about:blank")
    results = []
    for size in (100, 1000, 10000):
        for stride in (0, 10, 1):
            page.evaluate(BUILD, dict(size=size, stride=stride))
            for key, node in (("save", "plain"), ("nested", "deep"), ("absent", None)):
                target = Target("testid", key)
                reference = expected(key, node)
                # Validate both paths, including missing targets, before measuring.
                locator = engine._locate(target)
                first = locator.evaluate_all(engine._FIRST_FINGERPRINT)
                if first != (reference or None):
                    raise ValueError(f"locator mismatch: {key} {first!r}")
                samples = []
                for i in range(rounds + 1):
                    start = perf_counter_ns()
                    value = engine.element_fingerprint(target)
                    elapsed = perf_counter_ns() - start
                    if value != reference:
                        raise ValueError(f"snapshot mismatch: {size} {stride} {key} {value!r}")
                    if i:
                        samples.append(elapsed)
                results.append(
                    dict(
                        size=size,
                        stride=stride,
                        key=key,
                        fingerprint=reference,
                        p50_ms=median(samples) / 1e6,
                        p95_ms=sorted(samples)[math.ceil(0.95 * rounds) - 1] / 1e6,
                        ns=samples,
                    )
                )
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", default=60, type=int)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.rounds < 20:
        parser.error("p95 needs at least 20 rounds")
    if args.out.exists():
        parser.error("use a new output file")
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        results = measure(engine, args.rounds)
    finally:
        engine.stop()
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
        f.write("\n")
    print(args.out, len(results), "fixtures,", args.rounds, "recorded reads each")


if __name__ == "__main__":
    main()
