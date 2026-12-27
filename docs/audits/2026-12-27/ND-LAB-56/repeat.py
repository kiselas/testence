"""Check identity after mutation, then alternate fresh documents for every arm."""

import json
import os
import statistics
import sys
import time
from pathlib import Path
from unittest.mock import patch

from variant import MODES, instrument, snapshot

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine

CSS = (
    "#catalog > .selected > button",
    'button.pick[data-testid="buy"]:has-text("Order")',
    "div.selected > button.pick:not(.gone)",
)
SIZES = (3, 1000)


def expected(name, suffix):
    if name is None:
        return {}
    return dict(
        tag="button",
        role="button",
        id=name,
        text=f"Order {name} {suffix}",
        classes=["pick", "extra"],
        testid="buy",
        ariaLabel="purchase",
    )


def button(name, suffix):
    return f'<div class="selected"><button id="{name}" class="pick extra" aria-label="purchase" data-testid="buy">Order {name} {suffix}</button></div>'


def controls(root, engine, page):
    for suffix in ("one", "two"):
        path = root / f"{suffix}.html"
        path.write_text(f"""<!doctype html><main id=catalog><article></article>{button("first", suffix)}{button("second", suffix)}</main>
        <script>
        const outer=document.querySelector('article').attachShadow({{mode:'open'}});
        outer.innerHTML='<section></section>{button("outer", suffix)}';
        outer.querySelector('section').attachShadow({{mode:'open'}}).innerHTML='{button("inner", suffix)}';
        </script>""")
        page.goto(path.as_uri())
        for name in ("first", "replacement", "second", "outer", "inner", None):
            for css in CSS:
                # The child combinator cannot cross article/section here.
                wanted = None if css == CSS[0] and name in ("outer", "inner") else name
                native = page.locator(css)
                assert native.evaluate_all("els=>els[0]?.id ?? null") == wanted, (name, css)
                for mode in MODES:
                    receipts = []
                    with patch.object(snapshot, "fingerprint", instrument(mode, receipts)):
                        actual = engine.element_fingerprint(Target("css", css))
                    assert actual == expected(wanted, suffix), (mode, name, css, actual)
                    assert receipts == [(css, actual or None)]
            if name == "first":
                page.locator("#first").evaluate(
                    "(el,text)=>el.parentElement.outerHTML=text", button("replacement", suffix)
                )
            elif name:
                page.locator("#" + name).evaluate("el=>el.remove()")
    print("identity controls passed", len(CSS) * len(MODES) * 6 * 2, flush=True)


def trial(engine, page, uri, mode, size, repeats):
    receipts = []
    targets = [Target("css", css) for css in CSS]
    with patch.object(snapshot, "fingerprint", instrument(mode, receipts)):
        start = time.perf_counter_ns()
        page.goto(uri)
        ready = time.perf_counter_ns()
        timings = []
        for i in range(repeats + 1):
            t = time.perf_counter_ns()
            values = [engine.element_fingerprint(target) for target in targets]
            timings.append((time.perf_counter_ns() - t) / 1e6)
            assert values == [expected("choice", str(size))] * len(targets)
        total = (time.perf_counter_ns() - start) / 1e6
    assert receipts == [(css, expected("choice", str(size))) for css in CSS] * (repeats + 1)
    return dict(nav=(ready - start) / 1e6, first=timings[0], again=sum(timings[1:]), cycle=total)


def main(root, pairs):
    root.mkdir()
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.defer_render_probe = True
    try:
        engine.start()
        page = engine.native_page()
        print(page.context.browser.version, flush=True)
        controls(root, engine, page)
        for size in SIZES:
            p = root / f"{size}.html"
            p.write_text(
                "<!doctype html><main id=catalog>"
                + "<div><button class=pick data-testid=buy>Other</button></div>" * (size - 1)
                + button("choice", str(size))
                + "</main>"
            )
        rows = []
        for i in range(-2, pairs):
            for size in SIZES[:: (-1 if i % 2 else 1)]:
                pair = {}
                reverse = (i // 2 + (size == 3)) % 2
                for mode in MODES[:: (-1 if reverse else 1)]:
                    pair[mode] = trial(
                        engine, page, (root / f"{size}.html").as_uri(), mode, size, 6
                    )
                rows.append(dict(size=size, i=i, arms=pair))
            print("pair", i, flush=True)
        (root / "rows.json").write_text(json.dumps(rows, indent=2))
        for size in SIZES:
            selected = [s["arms"] for s in rows if s["size"] == size and s["i"] >= 0]
            for k in ("nav", "first", "again", "cycle"):
                a, b = [[r[mode][k] for r in selected] for mode in MODES]
                d = [x - y for x, y in zip(a, b, strict=True)]
                print(
                    size,
                    k,
                    *(round(statistics.median(v), 3) for v in (a, b, d)),
                    sum(t > 0 for t in d),
                )
    finally:
        engine.stop()


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    main(Path(sys.argv[1]).resolve(), int(sys.argv[2]))
