"""Explore direct, case-sensitive ID lookup in one fresh fingerprint at a time."""

import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch
from urllib.parse import quote

from testence.engine import Target, playwright_cdp

HERE = Path(__file__).resolve().parent
LAB = HERE.parent / "ND-LAB-34"
sys.path.insert(0, str(LAB))
import snapshots as controls  # noqa: E402

Engine = playwright_cdp.PlaywrightCdpEngine
cycle = controls.cycle
BASE = Engine._DIRECT_FINGERPRINT
LOOKUP = "const node = api.querySelector.call(root, selector);"
assert BASE.count(LOOKUP) == 1
FAST = BASE.replace(
    LOOKUP,
    """const node = document.compatMode === 'CSS1Compat'
                    && /^#[A-Za-z_][A-Za-z0-9_-]*$/.test(selector)
                    ? api.getElementById.call(root, selector.slice(1))
                    : api.querySelector.call(root, selector);""",
)
VERSIONS = {"aa": BASE, "ab": FAST}


def expected(node, text):
    if node is None:
        return {}
    return dict(
        tag="button",
        id=node,
        classes=["pick"],
        testid="buy",
        ariaLabel="receipt",
        role="button",
        text=text,
    )


def guard(engine):
    page = engine.native_page()
    n = 0
    for standard in (True, False, True):
        prefix = "<!doctype html>" if standard else ""

        def button(key, label):
            return f'<button id="{key}" class="pick" data-testid="buy" aria-label="receipt">{label}</button>'

        markup = (
            prefix
            + f"""<main><article></article>{button("ITEM", "upper")}{button("item", "first")}{button("item", "second")}</main>
        <script>
        const outer=document.querySelector('article').attachShadow({{mode:'open'}});
        outer.innerHTML='<section></section>{button("item", "outer")}';
        const inner=outer.querySelector("section").attachShadow({{mode:"open"}});
        inner.innerHTML='{button("item", "inner")}';
        for(const root of [document,outer,inner]) {{
            root.getElementById = () => null;
            root.querySelector = () => null;
            root.querySelectorAll = () => [];
        }}
        </script>"""
        )
        page.goto("data:text/html," + quote(markup))
        assert page.evaluate("document.compatMode") == ("CSS1Compat" if standard else "BackCompat")
        locator = page.locator("#item")
        # In quirks mode the first uppercase ID also matches the lowercase CSS selector.
        assert page.evaluate("""() => [
            Document.prototype.querySelector.call(document,'#item').textContent,
            Document.prototype.getElementById.call(document,'item').textContent
        ]""") == ["first" if standard else "upper", "first"]
        labels = [] if standard else ["upper"]
        for label in [*labels, "first", "changed", "second", "outer", "inner", None]:
            key = "ITEM" if label == "upper" else "item" if label else None
            wanted = expected(key, label)
            assert locator.first.get_attribute("id") == key if label else locator.count() == 0
            for script in (BASE, FAST):
                with patch.object(engine, "_DIRECT_FINGERPRINT", script):
                    actual = engine.element_fingerprint(Target("css", "#item"))
                    assert actual == wanted, (standard, label, actual)
                    n += 1
            if label == "first":
                locator.first.evaluate("(el,html)=>el.outerHTML=html", button("item", "changed"))
            elif label:
                locator.first.evaluate("el=>el.remove()")
        print("guard", page.evaluate("document.compatMode"), n)
    for value in (
        "#a-b_2",
        "#_A",
        ".pick",
        "button.pick",
        "#a-b_2.pick",
        "button#a-b_2",
        '[data-testid="buy"]',
    ):
        page.goto("about:blank")
        key = "_A" if value == "#_A" else "a-b_2"
        page.set_content("<!doctype html>" + button(key, "ok"))
        for script in (BASE, FAST):
            with patch.object(engine, "_DIRECT_FINGERPRINT", script):
                assert engine.element_fingerprint(Target("css", value)) == expected(key, "ok")
                n += 1
    print("verified", n, "direct results")


def ready(engine):
    page = engine.native_page()
    targets = [Target("css", f"#preview{k}") for k in range(30)]
    for size in (2, 100):
        page.goto("about:blank")
        page.set_content((cycle.form.form(size, 0, "ok") + cycle.EXTRA).decode())
        assert page.evaluate("document.compatMode") == "CSS1Compat"
        for mode, second in VERSIONS.items():
            rows = []
            for direction, i, first in cycle.schedule(True):
                text = f"row {size} {direction} {i}"
                page.locator("#unit0").fill(text)
                times = [None, None]
                for arm in (first, 1 - first):
                    with patch.object(engine, "_DIRECT_FINGERPRINT", (BASE, second)[arm]):
                        begin = perf_counter_ns()
                        results = [engine.element_fingerprint(t) for t in targets]
                        times[arm] = (perf_counter_ns() - begin) / 1e6
                    assert results == [
                        controls.checks.receipts.preview(k, f"{k} {text}") for k in range(30)
                    ]
                assert page.evaluate("window.audit.at(-1)") == ["unit0", True]
                if i >= 0:
                    rows.append(times)
            left, right = zip(*rows, strict=True)
            diffs = [b - a for a, b in rows]
            assert len(diffs) == 20
            print(
                "ready",
                size,
                mode,
                controls.checks.summary(left),
                controls.checks.summary(right),
                round(median(diffs), 3),
                sum(d < 0 for d in diffs),
                round(100 * sum(diffs) / sum(left), 2),
            )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    engine = Engine(headed=False, debug_port=0, timeout_ms=1800)
    try:
        engine.start()
        guard(engine)
        ready(engine)
    finally:
        engine.stop()
