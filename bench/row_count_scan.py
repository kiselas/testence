"""Opt-in Playwright 1.62 lab. Count each raw CSS result before text and visibility."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
from contextlib import contextmanager
from importlib.metadata import version
from statistics import median
from time import perf_counter_ns

from playwright.sync_api import FrameLocator, Locator, Page

from testence.engine import rendered_text, row
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.engine.playwright_wait import visible_only
from testence.engine.protocol import RowCheck, Target
from testence.together import counted_list

# One synchronous selector query. Playwright passes each distinct result to
# the marker before filtering. Keep integers and flags only, never DOM nodes.
# Return the same element so Playwright still evaluates text and visibility.
SELECTOR = """(() => {
    let flags, seen, duplicates;
    function queryAll(root, token) {
        if (token === 'start') {
            seen = duplicates = 0;
            flags = [];
            return [];
        }
        if (!flags) throw new Error('incomplete counted scan');
        if (/^c[0-8]$/.test(token)) {
            const bit = 1 << Number(token[1]);
            duplicates |= seen & bit;
            seen |= bit;
            return [root];
        }
        if (token === 'end') {
            const result = root.createElement("span");
            const tags = [];
            for (let i = 0; i <= 8; ++i)
                if (duplicates & (1 << i)) tags.push('d' + i);
            result.setAttribute("data-scan", tags.concat(flags).join(","));
            flags = undefined;
            return [result];
        }
        if (!(token === 'row' || /^v[0-7]$/.test(token)))
            throw new Error('unknown counted scan marker');
        const index = token === 'row' ? 0 : Number(token[1]) + 1;
        if (!(seen & (1 << index))) throw new Error('missing counted scan marker');
        flags.push(token);
        return [];
    }
    return {queryAll, query(root, token) { return queryAll(root, token)[0] || null; }};
})()"""


def compact(
    scope: Page | FrameLocator,
    document: Locator,
    children: dict[Target, Locator],
    checks: list[RowCheck],
) -> Locator:
    """Only for bound document lists with distinct field targets, in plan order."""
    rules = [dict(target=c.target.describe(), check=c.method) for c in checks]
    if (
        not 2 <= len(checks) <= 8
        or list(children) != [c.target for c in checks]
        or not counted_list(rules)
    ):
        raise ValueError("expected distinct ordered fields of a counted list")
    scan = scope.locator("testence_row=start")
    parent = visible_only(document.locator("testence_row=c0"))
    scan = scan.or_(parent.first.locator("testence_row=row"))
    for i, check in enumerate(checks):
        candidate = children[check.target].locator(f"testence_row=c{i + 1}")
        if check.method == "expect_text":
            text = check.expected
            if not text:
                raise ValueError("missing exact row text")
            candidate = candidate.filter(
                has_text=re.compile(rf"^\s*{re.escape(text)}\s*$")
            ).locator(rendered_text.rendered_text(text, True))
        elif check.expected != "1":
            raise ValueError("expected a count of one")
        scan = scan.or_(visible_only(candidate).first.locator(f"testence_row=v{i}"))
    return scan.or_(scope.locator("testence_row=end"))


@contextmanager
def browser_engine():
    if version("playwright") != "1.62.0":
        raise RuntimeError("recheck selector order with the installed Playwright")
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, browser_channel="chromium")
    try:
        engine.start()
        if engine._pw is None:
            raise RuntimeError("no Playwright session")
        engine._pw.selectors.register("testence_row", SELECTOR, content_script=True)
        yield engine
    finally:
        engine.stop()


ROOT = "section.panel article.entry"
ENTRY = "<article class='entry'><a>Order</a><p>Ready</p><strong>10</strong></article>"
TITLE = "<h1>Orders</h1>"
READY = "row,v0,v1,v2,v3,v4"


def markup(entries=ENTRY, title=TITLE):
    return (
        f"<main style='min-height:100px'>{title}<section class='panel'>{entries}</section></main>"
    )


def fields():
    return [
        RowCheck(key, "listing", method, Target("css", selector), text)
        for key, method, selector, text in (
            ("heading", "expect_text", "main h1", "Orders"),
            ("count", "expect_count", ROOT, "1"),
            ("doc", "expect_text", ROOT + " a", "Order"),
            ("state", "expect_text", ROOT + " p", "Ready"),
            ("sum", "expect_text", ROOT + " strong", "10"),
        )
    ]


def queries(scope):
    checks = fields()
    children = {c.target: scope.locator(c.target.value) for c in checks}
    document = scope.locator("html")
    return [build(scope, document, children, checks) for build in (row.build_scan, compact)]


def read(query):
    return query.get_attribute("data-scan", timeout=2000)


def pairs(page, count, seed):
    rng = random.Random(seed)
    scans = queries(page)
    for label, html, flags in (
        ("ready", markup(), READY),
        ("empty", markup("", ""), "row"),
        ("wrong", markup(ENTRY.replace("Ready", "Pending")), "row,v0,v1,v2,v4"),
        ("duplicate", markup(ENTRY * 2), "d2,d3,d4,d5," + READY),
        ("many", markup(ENTRY * 32), "d2,d3,d4,d5," + READY),
    ):
        page.set_content(html)
        samples: list[list[float]] = [[], []]
        order = [0, 1] * (count // 2)
        rng.shuffle(order)
        for i, first in enumerate([0, 1] * 5 + order):
            for arm in (first, 1 - first):
                start = perf_counter_ns()
                observed = read(scans[arm])
                elapsed = perf_counter_ns() - start
                if observed != flags:
                    raise AssertionError((label, i, arm, observed, flags))
                if i >= 10:
                    samples[arm].append(elapsed / 1e6)
        result: dict[str, object] = {"label": label, "pairs": count, "seed": seed}
        for name, values in zip(("current", "compact"), samples, strict=True):
            result[name] = {
                "median_ms": median(values),
                "p95_ms": sorted(values)[math.ceil(0.95 * count) - 1],
            }
        print(json.dumps(result), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pairs", type=int, default=200)
    parser.add_argument("--seed", type=int, default=474)
    args = parser.parse_args()
    if args.pairs < 2 or args.pairs % 2:
        parser.error("use an even count of at least two")
    with browser_engine() as engine:
        pairs(engine.native_page(), args.pairs, args.seed)


if __name__ == "__main__":
    main()
