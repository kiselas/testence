"""Literal row selectors should save allocation without hiding custom locators."""

import json
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error, Page

from testence.engine import outcome_snapshot, playwright_wait
from testence.engine.playwright_cdp import PlaywrightCdpEngine

MARKER = 'span:text-is("Блюдо 🍲")'


@pytest.mark.parametrize(
    "value",
    [
        "",
        '"',
        "\\",
        "🍲",
        "\n\r\x00",
        "\ud800",
        "\udfff",
        "\u2028\u2029",
        "e\u0301",
        ">> nth=0",
        'role=button[name="Save"]',
        MARKER,
    ],
)
def test_quote_matches_native_json_operands(value):
    assert outcome_snapshot.quote_selector(value) == json.dumps(value)


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=3000)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.mark.parametrize("layer", ["sync", "implementation", "frame"])
@pytest.mark.parametrize("override", ["class", "instance"])
def test_wrapped_factories_see_all_plain_css_parts(browser, monkeypatch, layer, override):
    page = browser.native_page()
    obj = {"sync": page, "implementation": page._impl_obj, "frame": page._impl_obj._main_frame}[
        layer
    ]
    build = obj.locator
    calls = []

    def intercept(selector, *args, **kwargs):
        calls.append(selector)
        return build(".custom" if selector == ".row" else selector, *args, **kwargs)

    if override == "class":
        monkeypatch.setattr(
            type(obj), "locator", lambda self, *args, **kwargs: intercept(*args, **kwargs)
        )
    else:
        monkeypatch.setitem(vars(obj), "locator", intercept)
    assert not playwright_wait.plain_page_locators(page)
    locator = outcome_snapshot._rows(page, ".row", MARKER, child="button")
    assert calls == [MARKER, ".row", "button"]
    assert locator._impl_obj._selector == (
        f'{MARKER} >> testence_scan=ancestors >> internal:and=".custom"'
        ' >> button >> internal:and="button"'
    )


@pytest.mark.parametrize("source", ["page", "impl", "frame"])
def test_rebinding_a_method_to_another_page_is_not_native(browser, monkeypatch, source):
    page = browser.native_page()
    other = page.context.new_page()
    try:

        def layers(p):
            return {"page": p, "impl": p._impl_obj, "frame": p._impl_obj._main_frame}

        monkeypatch.setitem(vars(layers(page)[source]), "locator", layers(other)[source].locator)
        assert not playwright_wait.plain_page_locators(page)
    finally:
        other.close()


@pytest.mark.parametrize("version", ["", "1.49.0", "1.62.1", "1.62.0"])
def test_only_the_audited_page_can_fold_arguments(browser, monkeypatch, version):
    page = browser.native_page()
    installed = playwright_wait._driver_version
    monkeypatch.setattr(playwright_wait, "_driver_version", version)
    assert playwright_wait.plain_page_locators(page) is (version == installed == "1.62.0")
    monkeypatch.setattr(playwright_wait, "_FACTORIES", None)
    assert not playwright_wait.plain_page_locators(page)


@pytest.mark.parametrize("bad", ["callable", "wrapper", "mock"])
def test_a_hook_installed_before_detection_disables_composition(monkeypatch, bad):
    from functools import wraps

    old = Page.locator

    def changed(*args, **kwargs):
        return old(*args, **kwargs)

    monkeypatch.setattr(
        Page,
        "locator",
        changed if bad == "callable" else wraps(old)(changed) if bad == "wrapper" else Mock(),
    )
    assert playwright_wait._locator_factories() is None


def test_foreign_child_still_fails_native_frame_check(browser):
    page = browser.native_page()
    other = page.context.new_page()
    try:
        with pytest.raises(Error, match="same frame"):
            outcome_snapshot._rows(page, ".row", MARKER, child=other.get_by_label("Name"))
    finally:
        other.close()


@pytest.mark.parametrize("private", [False, True])
def test_row_diagnostic_stays_fresh_and_private_after_owner_change(browser, private):
    page = browser.native_page()
    page.set_content("""<div class="row"><span>Блюдо 🍲</span><button id="a">One</button></div>
        <div class="row"><span>Other</span><button id="b">Two</button></div>""")
    raw = f".row:has({MARKER}) button"
    locator = page.locator(raw)
    for expected in ("a", "b"):
        sample = outcome_snapshot.fingerprint(page, locator, raw, omit_text=private)
        assert isinstance(sample, dict) and sample["id"] == expected
        assert sample["text"] == ("" if private else "One" if expected == "a" else "Two")
        if expected == "a":
            page.evaluate("""() => {
                const [a,b] = document.querySelectorAll('span');
                [a.textContent,b.textContent] = [b.textContent,a.textContent];
            }""")
