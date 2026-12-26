"""Verify selector identity, scope guards, and native decisions before timing."""

import re
from time import perf_counter_ns
from unittest.mock import patch
from urllib.parse import quote

from assembly import compare, direct, driver, original
from playwright.sync_api import Error

from testence.engine import Target


def keys(engine):
    page = engine.native_page()
    seed = [
        "box 0 1 ok",
        "Единица 😃",
        '"',
        "a/b\\c",
        "[v] + (a)?",
        'a >> internal:or="b"',
        "a\nb",
        "",
        "'byte'",
    ]
    jobs = []
    for selector in (
        "#unit",
        ".group div",
        'button[data-id="изделие"]',
        "fieldset >> input",
        'section:has-text("One")',
    ):
        target = Target("css", selector)
        for text in seed:
            for exact in (True, False):
                matcher = re.compile(rf"^\s*{re.escape(text)}\s*$") if exact else text
                candidates = page.locator(selector).filter(has_text=matcher)
                args = page, target, candidates, text, exact
                expected = original(*args)
                with patch("assembly.original", side_effect=AssertionError("unexpected fallback")):
                    actual = direct(*args)
                assert actual._impl_obj._selector == expected._impl_obj._selector
                assert actual._impl_obj._frame is expected._impl_obj._frame
                jobs.append(args)
    frame = page.frame_locator("iframe")
    for scope, target in (
        (frame, Target("css", "#unit")),
        (page, Target("css", "iframe >> internal:control=enter-frame >> #unit")),
        (page, Target("css", "#unit", nth=1)),
        (page, Target("css", "#unit", within=Target("css", "div"))),
        (page, Target("role", "button", name="Apply")),
    ):
        with patch("assembly.original", wraps=original) as fallback:
            direct(scope, target, engine._locate(target), "ok", True)
            fallback.assert_called_once()
    print("equal", len(jobs), "fallback", 5)
    pairs = []
    for i in range(-2, 40):
        pair = [0, 0]
        for j in (i % 2, 1 - i % 2):
            fn = (original, direct)[j]
            start = perf_counter_ns()
            for args in jobs:
                fn(*args)
            pair[j] = (perf_counter_ns() - start) / 1e6
        if i >= 0:
            pairs.append(pair)
    compare.stats("build-only", pairs)


def live(engine):
    page = engine.native_page()
    for fn in (original, direct):
        with patch.object(driver, "text_collection", fn):
            for value in ("one", "two"):
                markup = f"""<!doctype html><meta charset=utf-8>
                <div id=unit>{value}</div><div class=dup>Buy</div><div class=dup hidden>Buy</div>
                <div id=hidden><span hidden>Success</span><input></div>
                <div id=msg>Товар "Кофе"</div>
                <iframe srcdoc="<div id=unit>inside</div>"></iframe>"""
                page.goto("data:text/html," + quote(markup))
                engine.expect_text(Target("css", "#unit"), value)
                engine.expect_text(Target("css", "#msg"), 'Товар "Кофе"')
                engine.expect_text(Target("css", "#msg"), "кофе", exact=False)
                frame = page.frame_locator("iframe")
                with patch.object(engine, "_scope", frame):
                    engine.expect_text(Target("css", "#unit"), "inside")
                page.locator("#unit").evaluate("el=>el.outerHTML='<div id=unit>next</div>'")
                engine.expect_text(Target("css", "#unit"), "next")
                for selector, text in (("#unit", value), ("#hidden", "Success")):
                    try:
                        engine.expect_text(Target("css", selector), text, timeout_ms=160)
                    except AssertionError as exc:
                        assert "which did not appear" in str(exc)
                    else:
                        raise AssertionError("accepted stale or hidden")
                try:
                    engine.expect_text(Target("css", ".dup"), "Buy", timeout_ms=500)
                except Error as exc:
                    assert "strict mode violation" in str(exc)
                else:
                    raise AssertionError("accepted duplicate")
    print("live guards passed")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    engine = driver.PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1800)
    try:
        engine.start()
        keys(engine)
        live(engine)
    finally:
        engine.stop()
