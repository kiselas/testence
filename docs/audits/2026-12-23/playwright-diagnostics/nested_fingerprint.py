"""S8-397/416. Compare fresh diagnostic reads on settled and just-modified lists."""

import argparse
import json
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter_ns
from unittest.mock import patch

from testence.engine import Target, outcome_snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine


def body(size):
    rows = "".join(
        f'<article class="row"><div class="source"><span>Item {n}</span></div>'
        f'<button id="b{n}">Save</button><span>Other</span></article>'
        for n in range(size)
    )
    return (
        """<!doctype html><style>.saved{padding:1px}</style>
    <output>Waiting</output><main>"""
        + rows
        + """</main><script>
    window.actions = [];
    document.addEventListener("click", e=>{
        if (!e.target.matches("button")) return;
        actions.push([e.target.id, e.isTrusted]);
        const updated = e.target.cloneNode(true);
        updated.className = "saved";
        e.target.replaceWith(updated);
        document.querySelector("output").textContent="Saved " + updated.id;
    });
    </script>"""
    )


def two_pass(scope, row, marker, container):
    """Prior selector plan, using the same parent primitive as the candidate."""
    assert container == ".source"
    parents = scope.locator(marker).locator("testence_scan=ancestors")
    parents = parents.and_(scope.locator(container)).locator("testence_scan=ancestors")
    return parents.and_(scope.locator(row))


def measure(engine, html, index, action, candidate, *, container=False):
    page = engine.native_page()
    page.set_content(html)
    owner = Target("css", f'.row:has(.source span:text-is("Item {index}"))')
    target = Target("role", "button", name="Save", within=owner)
    original = engine._locate(target)
    assert engine._scope is page and not engine._tracing
    assert original.count() == 1
    assert original.is_visible()
    assert outcome_snapshot.scoped_row(page, original, target, engine._locate) is not None
    # The old grammar rejects this owner and dispatches native evaluate_all.
    assert outcome_snapshot._LIST.fullmatch(owner.value) is None
    grammar = outcome_snapshot._OWNER if candidate else outcome_snapshot._LIST
    expected = f"b{index}"
    with ExitStack() as stack:
        if container:
            rows = outcome_snapshot._rows if candidate else two_pass
            stack.enter_context(patch.object(outcome_snapshot, "_rows", rows))
        else:
            stack.enter_context(patch.object(outcome_snapshot, "_OWNER", grammar))
        chosen = outcome_snapshot.scoped_row(page, original, target, engine._locate)
        assert (chosen is not None) == bool(candidate or container)
        if chosen is not None:
            selector = chosen._impl_obj._selector
            assert ("testence_scan=above:.source" in selector) == bool(candidate)
            assert selector.count("testence_scan=ancestors") == (0 if candidate else 2)
        start = perf_counter_ns()
        if action:
            engine.click(target)
        before = perf_counter_ns()
        actual = engine.element_fingerprint(target)
        end = perf_counter_ns()
    reference = original.evaluate_all(engine._FIRST_FINGERPRINT)
    assert actual == reference and actual["id"] == expected
    assert actual["classes"] == (["saved"] if action else [])
    assert page.evaluate("window.actions") == ([[expected, True]] if action else [])
    assert page.locator("output").is_visible()
    assert page.locator("output").inner_text() == (f"Saved {expected}" if action else "Waiting")
    return {"read_ns": end - before, "total_ns": end - start}


def run(root, reverse, *, container=False):
    if not __debug__ or version("playwright") != "1.62.0":
        raise RuntimeError("Requires assertions and Playwright 1.62.0")
    root.mkdir(exist_ok=False)
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        for size in (500, 100, 10) if reverse else (10, 100, 500):
            html = body(size)
            for action in (False, True):
                pairs = []
                for i in range(-1, 20):
                    first = (i + reverse) % 2
                    pair = {}
                    for arm in (first, 1 - first):
                        pair[arm] = measure(
                            engine, html, (size // 2 + i) % size, action, arm, container=container
                        )
                    if i >= 0:
                        pairs.append(pair)
                label = f"{size}-{'after' if action else 'settled'}"
                (root / f"{label}.json").write_text(json.dumps(pairs), encoding="utf-8")
                for metric in ("read_ns", "total_ns"):
                    baseline, current = (sum(pair[arm][metric] for pair in pairs) for arm in (0, 1))
                    print(
                        label,
                        metric,
                        "saved_pct",
                        100 * (1 - current / baseline),
                        "wins",
                        sum(pair[1][metric] < pair[0][metric] for pair in pairs),
                    )
                    for arm in (0, 1):
                        ms = [pair[arm][metric] / 1e6 for pair in pairs]
                        print(
                            label,
                            metric,
                            arm,
                            "median_ms",
                            median(ms),
                            "p95_ms",
                            quantiles(ms, n=100, method="inclusive")[94],
                            flush=True,
                        )
    finally:
        engine.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument(
        "--container", action="store_true", help="compare two-pass and single-pass container lookup"
    )
    args = parser.parse_args()
    run(args.output, args.reverse, container=args.container)
