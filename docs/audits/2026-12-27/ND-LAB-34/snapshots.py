"""One worker, one fresh diagnostic for each successful UI observation."""

import json
import sys
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

from testence.engine import Target, playwright_cdp

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-33"))
from pairs import capture, checks, cycle  # noqa: E402
from stack_cost import observe  # noqa: E402

simple = playwright_cdp.is_simple_css


def scan(locator, css):
    assert simple(locator, css)
    assert playwright_cdp.is_scan_css(locator, css)
    return False


def expected(name, suffix):
    if name is None:
        return {}
    return dict(
        tag="button",
        id=name,
        classes=["pick", "extra"],
        testid="buy",
        ariaLabel="purchase",
        role="button",
        text=f"{name} {suffix}",
    )


def guards(baseline):
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1800)
    try:
        engine.start()
        page = engine.native_page()
        for suffix in ("one", "two"):

            def button(name):
                return f'<button class="pick extra" id="{name}" data-testid="buy" aria-label="purchase">{name} {suffix}</button>'

            html = f"""<!doctype html><main class=cart><article></article>{button("first")}{button("second")}</main>
            <script>
            let outer=document.querySelector('article').attachShadow({{mode:'open'}});
            outer.innerHTML='<section></section>{button("outer")}';
            outer.querySelector('section').attachShadow({{mode:'open'}}).innerHTML='{button("inner")}';
            </script>"""
            page.goto("data:text/html," + quote(html))
            for name in ("first", "replacement", "second", "outer", "inner", None):
                for css in (".cart button.pick", ".pick", 'button[data-testid="buy"]'):
                    target = Target("css", css)
                    for fn in (simple, scan):
                        with patch.object(playwright_cdp, "is_simple_css", fn):
                            actual = engine.element_fingerprint(target)
                            assert actual == expected(name, suffix), (
                                name,
                                css,
                                fn.__name__,
                                actual,
                            )
                if name == "first":
                    page.locator("#first").evaluate(
                        "(el,text)=>el.outerHTML=text", button("replacement")
                    )
                elif name:
                    page.locator("#" + name).evaluate("el=>el.remove()")
            page.set_content(button("first") + button("second"))
            page.evaluate("""() => {
                const native=document.querySelector.bind(document);
                document.querySelector=css=>native(css==='.pick'?'#second':css);
            }""")
            assert page.locator(".pick").first.get_attribute("id") == "first"
            for fn, wanted in ((simple, "second" if baseline else "first"), (scan, "first")):
                with patch.object(playwright_cdp, "is_simple_css", fn):
                    result = engine.element_fingerprint(Target("css", ".pick"))
                    print(suffix, fn.__name__, result.get("id"))
                    assert result == expected(wanted, suffix)
        print("checked 72 normal snapshots, 4 redirected lookups")
    finally:
        engine.stop()


def measure(root, size, reverse, mode, old):
    label = f"{mode}{size}-{reverse}Wire"
    original = cycle.run
    table = checks.browser.rules._ORDINARY_FIELDS

    def timed(context, direction, i, arm, fault):
        variant = arm ^ reverse
        engine = context[0]
        direct = old if variant == 0 else engine._DIRECT_FINGERPRINT
        with (
            patch.object(engine, "_DIRECT_FINGERPRINT", direct),
            patch.object(
                playwright_cdp, "is_simple_css", scan if mode == "scan" and variant else simple
            ),
        ):
            row = original(context, direction, i, arm, fault)
        row["variant"] = variant
        return row

    with (
        patch.object(checks.browser, "prepare", return_value=(table, table)),
        patch.object(cycle, "run", timed),
        observe() as spans,
    ):
        capture.capture(root, label, size, False, True)
    with (root / label / "spans.json").open("x", encoding="utf-8") as file:
        json.dump(spans, file)
    checks.receipts.challenge(root / label)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    old = (root / "base.js").read_text(encoding="utf-8")
    cls = playwright_cdp.PlaywrightCdpEngine
    assert old != cls._DIRECT_FINGERPRINT
    if sys.argv[2:] == ["--guards"]:
        with patch.object(cls, "_DIRECT_FINGERPRINT", old):
            guards(True)
        guards(False)
    else:
        mode, size, reverse = sys.argv[2:]
        assert mode in ("scan", "direct") and size in ("2", "100") and reverse in ("0", "1")
        measure(root, int(size), int(reverse), mode, old)
