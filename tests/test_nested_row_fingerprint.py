"""A row must contain the marker container, not just its matching descendant."""

from dataclasses import replace

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Locator

from testence.engine import Target, outcome_snapshot, playwright_wait
from testence.engine._fingerprint import FingerprintFailure
from testence.engine.playwright_cdp import PlaywrightCdpEngine

ROW = '.row:has(.source span:text-is("Item 1"))'
OWNER = Target("css", ROW)
BUTTON = Target("role", "button", name="Save", within=OWNER)
MARK = "<span>Item 1</span>"
SOURCE = f'<div class="source">{MARK}</div>'


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.fixture
def page(browser):
    result = browser.native_page()
    result.goto("about:blank")
    return result


@pytest.mark.parametrize(
    "unsupported",
    [
        '.row:has(> .source span:text-is("Item 1"))',
        '.row:has(.source > span:text-is("Item 1"))',
        '.row:has(.source + span:text-is("Item 1"))',
        '.row:has(.source ~ span:text-is("Item 1"))',
        '.row:has(.source .group span:text-is("Item 1"))',
        '.row:has(.source span:text("Item 1"))',
        '.row:has(.source span:text-is(""))',
        '.row:has(.source span:text-is("Item 1")) button',
        '.row:has(.source span:text-is("Item 1")), .extra',
        '.row:has(.source span:text-is("Item 1")):nth-child(1)',
        '.row:has(:scope span:text-is("Item 1"))',
        '.row:has(.source span:text-is("line\nbreak"))',
        r'.row:has(.source span:text-is("escaped\\"quote"))',
        '.row:has(.source .mark[data-id]:text-is("Item 1"))',
    ],
)
def test_unproven_owner_is_excluded(unsupported):
    assert outcome_snapshot._OWNER.fullmatch(unsupported) is None


def test_direct_css_does_not_use_the_scoped_rewrite():
    assert not outcome_snapshot._LIST.fullmatch(ROW)
    assert not outcome_snapshot._LIST.fullmatch(ROW + " button")
    assert outcome_snapshot._OWNER.fullmatch(ROW).groups() == (
        ".row",
        ".source",
        'span:text-is("Item 1")',
    )
    assert outcome_snapshot._LIST.fullmatch('.row:has(span:text-is("A B")) button').groups() == (
        ".row",
        'span:text-is("A B")',
        "button",
    )


def compare(browser, target, expected):
    native = browser._locate(target)
    query = outcome_snapshot.scoped_row(browser.native_page(), native, target, browser._locate)
    ids = "els => els.map(el => el.id)"
    assert native.evaluate_all(ids) == expected
    if playwright_wait._driver_version == "1.62.0":
        assert query is not None
        assert query.evaluate_all(ids) == expected
    else:
        assert query is None
    reference = native.evaluate_all(browser._FIRST_FINGERPRINT) or {}
    assert reference.get("id") == (expected[0] if expected else None)
    actual = browser.element_fingerprint(target)
    assert not isinstance(actual, FingerprintFailure) and actual == reference


@pytest.mark.parametrize(
    "invalid",
    [
        f'<div class="source"><div class="row">{MARK}<button>Save</button></div></div>',
        f'<div class="row source">{MARK}<button>Save</button></div>',
        f'<div class="row"><div class="source"></div>{MARK}<button>Save</button></div>',
        f'<div class="row"><div class="source">Other</div><div>{MARK}</div><button>Save</button></div>',
        '<div class="row"><span class="source">Item 1</span><button>Save</button></div>',
        '<div class="row"><div class="source"><span>Item 10</span></div><button>Save</button></div>',
        f'<div class="row"><button>Save</button></div>{SOURCE}',
        f'<div class="row">{SOURCE}<button>Save now</button></div>',
    ],
)
def test_a_marker_in_the_wrong_scope_cannot_identify_a_button(browser, page, invalid):
    page.set_content(invalid)
    compare(browser, BUTTON, [])
    page.locator("body").evaluate(
        "(body, html) => body.insertAdjacentHTML('beforeend',html)",
        f'<div class="row">{SOURCE}<button id="real">Save</button></div>',
    )
    compare(browser, BUTTON, ["real"])


@pytest.mark.parametrize(
    ("target", "prefix"),
    [
        (BUTTON, "b"),
        (Target("label", "Qty", within=OWNER), "q"),
        (Target("css", "input", within=OWNER), "q"),
    ],
)
def test_duplicates_move_and_disappear_in_native_order(browser, page, target, prefix):
    def item(key):
        return f"""<div class="row" id="{key}">
            {SOURCE}{SOURCE}
            <label>Qty<input id="q{key}"></label>
            <button id="b{key}" aria-label="Save">Icon</button></div>"""

    page.set_content(item("a") + item("b"))
    compare(browser, target, [prefix + "a", prefix + "b"])
    page.locator("#b").evaluate("el=>el.parentElement.prepend(el)")
    compare(browser, target, [prefix + "b", prefix + "a"])
    page.locator("#a").evaluate("el=>el.remove()")
    compare(browser, target, [prefix + "b"])
    page.locator("#b").evaluate("el=>el.remove()")
    compare(browser, target, [])


def test_nested_rows_and_marker_containers_do_not_choose_only_the_nearest(browser, page):
    page.set_content(f"""
        <section class="row"><button id="outer">Save</button>
            <section class="row"><button id="inner">Save</button>
                <div class="source">{SOURCE}</div>
            </section>
        </section>""")
    compare(browser, BUTTON, ["outer", "inner"])
    page.locator(".row").last.evaluate("el=>el.classList.remove('row')")
    compare(browser, BUTTON, ["outer", "inner"])


def test_open_shadow_root_and_outside_source(browser, page):
    page.set_content('<article></article><aside class="source"></aside>')
    page.locator("article").evaluate(
        """(host,source)=>{
            host.className="row"
            host.attachShadow({mode:"open"}).innerHTML=source+'<button id="shadow">Save</button>'
        }""",
        SOURCE,
    )
    page.locator("aside").evaluate(
        """(host,marker)=>{
            host.attachShadow({mode:"open"}).innerHTML=
                '<div class="row">'+marker+'<button id="wrong">Save</button></div>'
        }""",
        MARK,
    )
    compare(browser, BUTTON, ["shadow"])


@pytest.mark.parametrize("mode", ["ordinary", "trace", "version", "nth", "owner_position", "chain"])
def test_dispatch_once_before_reading(browser, page, monkeypatch, mode):
    page.set_content(f'<div class="row">{SOURCE}<button id="ok">Save</button></div>')
    target = BUTTON
    if mode == "trace":
        monkeypatch.setattr(browser, "_tracing", True)
    if mode == "version":
        monkeypatch.setattr(playwright_wait, "_driver_version", "other")
    if mode == "nth":
        target = replace(BUTTON, nth=0)
    if mode == "owner_position":
        target = replace(BUTTON, within=replace(OWNER, nth=0))
    if mode == "chain":
        target = replace(BUTTON, within=replace(OWNER, within=Target("css", "body")))
    calls = []

    def track(name):
        original = getattr(Locator, name)

        def read(self, *args, **kwargs):
            calls.append(name)
            return original(self, *args, **kwargs)

        monkeypatch.setattr(Locator, name, read)

    track("input_value")
    track("evaluate_all")
    assert browser.element_fingerprint(target)["id"] == "ok"
    native = mode != "ordinary" or playwright_wait._driver_version != "1.62.0"
    assert calls == (["evaluate_all"] if native else ["input_value"])


def test_strict_action_is_unchanged_and_diagnostic_failure_does_not_replay(
    browser, page, monkeypatch
):
    def item(i):
        return f'<div class="row">{SOURCE}<button id="b{i}" onclick="window.clicked++">Save</button></div>'

    page.set_content("<script>window.clicked=0</script>" + item(1) + item(2))
    with pytest.raises(PlaywrightError, match="strict mode violation"):
        browser.click(BUTTON)
    assert page.evaluate("window.clicked") == 0
    page.locator("#b2").evaluate("el=>el.remove()")
    browser.click(BUTTON)
    calls = []

    def broken(*args, **kwargs):
        calls.append(1)
        raise RuntimeError("interrupted")

    monkeypatch.setattr(Locator, "input_value", broken)
    monkeypatch.setattr(Locator, "evaluate_all", broken)
    assert isinstance(browser.element_fingerprint(BUTTON), FingerprintFailure)
    assert calls == [1]
    assert page.evaluate("window.clicked") == 1
