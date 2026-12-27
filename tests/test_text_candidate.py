"""The shortcut must produce the binding's selector and preserve strictness."""

import re
from types import SimpleNamespace
from typing import cast

import pytest
from playwright.sync_api import Error, Locator

from testence.engine import Target, playwright_wait
from testence.engine.playwright_cdp import PlaywrightCdpEngine


class Recorder:
    def __init__(self):
        self.calls = []

    def filter(self, *, has_text):
        self.calls.append(("filter", has_text))
        return self

    def locator(self, selector):
        self.calls.append(("locator", selector))
        return self


@pytest.mark.parametrize(
    "text", ["Saved", "4", "№ 1 — 50 ₽", "[a]+(b)?", " Σ\u00a0🍲 ", "a.#$^{}|*"]
)
def test_plain_exact_text_skips_python_compilation(monkeypatch, text):
    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    monkeypatch.setattr(playwright_wait, "Locator", Recorder)
    monkeypatch.setattr(playwright_wait, "re", SimpleNamespace(escape=re.escape))
    target = Recorder()
    assert playwright_wait.text_candidate(cast(Locator, target), text, exact=True) is target
    assert target.calls == [("locator", rf"internal:has-text=/^\s*{re.escape(text)}\s*$/")]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "a'",
        'a"',
        "a\x60",
        "a >> internal:or=css",
        "a/b",
        "x\\y",
        "\t",
        "\n",
        "a\r",
        "\0",
        "\x7f",
        "\u2028",
        "\u2029",
        "\ud800",
    ],
)
def test_special_literals_keep_playwright_escaping(monkeypatch, text):
    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    monkeypatch.setattr(playwright_wait, "Locator", Recorder)
    target = Recorder()
    assert playwright_wait.text_candidate(cast(Locator, target), text, exact=True) is target
    assert target.calls == [("filter", re.compile(rf"^\s*{re.escape(text)}\s*$"))]


@pytest.mark.parametrize("mode", ["wrapper", "substring", "unknown", "older", "newer", "subclass"])
def test_only_the_known_native_binding_uses_a_selector(monkeypatch, mode):
    version = {"unknown": "", "older": "1.61.0", "newer": "1.62.1"}.get(mode, "1.62.0")
    monkeypatch.setattr(playwright_wait, "_driver_version", version)
    if mode != "wrapper":
        monkeypatch.setattr(playwright_wait, "Locator", Recorder)

    class Derived(str):
        pass

    text = Derived("A+B") if mode == "subclass" else "A+B"
    target = Recorder()
    exact = mode != "substring"
    playwright_wait.text_candidate(cast(Locator, target), text, exact=exact)
    assert target.calls == [("filter", re.compile(r"^\s*A\+B\s*$") if exact else text)]


def test_a_failed_selector_is_never_replayed(monkeypatch):
    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    monkeypatch.setattr(playwright_wait, "Locator", Recorder)
    target = Recorder()

    def failed(value):
        target.calls.append(("error", value))
        raise RuntimeError("construction failed")

    monkeypatch.setattr(target, "locator", failed)
    with pytest.raises(RuntimeError, match="construction failed"):
        playwright_wait.text_candidate(cast(Locator, target), "Ready", exact=True)
    assert target.calls == [("error", r"internal:has-text=/^\s*Ready\s*$/")]


@pytest.fixture(scope="module")
def engine():
    browser = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1500)
    try:
        browser.start()
        yield browser
    finally:
        browser.stop()


@pytest.mark.parametrize(
    "text",
    [
        "4",
        " 12 ₽ ",
        "Σ\u00a0🍲",
        "a+b?",
        "(fee)[1]",
        "#4*.^$|~&",
        'He said "yes"',
        "a\x60b",
        "A >> B",
        "a/b",
        "x\\y",
        "x\tb",
        "x\u2028b",
        "",
        "a" * 8192,
    ],
)
@pytest.mark.parametrize("exact", [False, True])
def test_exact_native_selector_includes_all_escaping(engine, text, exact):
    page = engine.native_page()
    for locator in (page.locator("output"), page.frame_locator("iframe").locator(".notice")):
        expected = locator.filter(
            has_text=re.compile(rf"^\s*{re.escape(text)}\s*$") if exact else text
        )
        selected = playwright_wait.text_candidate(locator, text, exact=exact)
        assert selected._impl_obj._selector == expected._impl_obj._selector
        assert selected._impl_obj._frame is expected._impl_obj._frame


@pytest.mark.parametrize(
    ("literal", "other"),
    [("4", "48"), ("A+B", "AAAB"), ("a.b", "axb"), ("[ok]", "o"), ("1 ₽", "1  ₽")],
)
@pytest.mark.parametrize("unique", [True, False])
def test_live_exact_literal_keeps_layout_and_fresh_reads(engine, literal, other, unique):
    page = engine.native_page()
    page.set_content("<output style='display:block;min-height:20px'></output>")
    target = Target("css", "output")
    check = engine.expect_unique_text if unique else engine.expect_text
    page.locator("output").evaluate("(e,t)=>e.textContent=t", literal)
    check(target, literal)
    page.locator("output").evaluate(
        "(e,t)=>{const b=e.cloneNode(); b.textContent=t; e.replaceWith(b)}", other
    )
    with pytest.raises(AssertionError, match="expected text"):
        check(target, literal, timeout_ms=250)
    page.locator("output").evaluate(
        "(e,t)=>{let b=document.createElement('span'); b.hidden=true; b.textContent=t; e.replaceChildren(b)}",
        literal,
    )
    with pytest.raises(AssertionError, match="expected text"):
        check(target, literal, timeout_ms=250)
    page.set_content("<output></output><output></output>")
    page.locator("output").evaluate_all("(els,t)=>els.forEach(e=>e.textContent=t)", literal)
    with pytest.raises(Error, match="ambiguous text target" if unique else "strict mode violation"):
        check(target, literal, timeout_ms=500)
