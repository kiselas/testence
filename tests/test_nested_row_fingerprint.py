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
    owner = outcome_snapshot._OWNER.fullmatch(ROW)
    assert owner and owner.groups() == (
        ".row",
        ".source",
        'span:text-is("Item 1")',
    )
    direct = outcome_snapshot._LIST.fullmatch('.row:has(span:text-is("A B")) button')
    assert direct and direct.groups() == (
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


@pytest.mark.parametrize("container", [".source", "#box", "aside", "ASIDE", ".part-2", "#_owner"])
def test_container_lookup_uses_one_parent_walk_per_marker(browser, page, monkeypatch, container):
    owner = Target("css", f'.row:has({container} span:text-is("Item 1"))')
    target = replace(BUTTON, within=owner)
    page.set_content(f"""
        <aside id="unrelated" class="source part-2">{MARK}</aside>
        <section class="row"><button id="outside">Save</button></section>
        <section class="row">
            <aside id="{container[1:] if container.startswith("#") else "box"}" class="source part-2">{MARK}{MARK}</aside>
            <button id="real">Save</button>
        </section>""")
    queries = []
    locate = page.locator

    def track(selector, *args, **kwargs):
        queries.append(selector)
        return locate(selector, *args, **kwargs)

    monkeypatch.setattr(page, "locator", track)
    compare(browser, target, ["real"])
    assert container not in queries
    if playwright_wait._driver_version == "1.62.0":
        assert ".row" in queries and 'span:text-is("Item 1")' in queries


def test_container_can_itself_be_a_row_below_a_second_container(browser, page):
    page.set_content(f"""
        <article class="row"><button id="outside">Save</button>
          <div class="row source"><button id="both">Save</button>
            <div class="source" id="inner">{MARK}</div>
          </div>
        </article>""")
    compare(browser, BUTTON, ["outside", "both"])
    # The outer row still qualifies when the inner container loses its class.
    # Its descendant buttons both belong to the outer row's result.
    page.locator("#inner").evaluate("el => el.className = ''")
    query = outcome_snapshot._rows(page, ".row", 'span:text-is("Item 1")', ".source")
    assert query.evaluate_all("els => els.map(el => el.tagName)") == ["ARTICLE"]
    compare(browser, BUTTON, ["outside", "both"])
    page.locator("article").evaluate("el => el.className = ''")
    compare(browser, BUTTON, [])


@pytest.mark.parametrize("host_is_container", [True, False])
def test_container_and_row_on_opposite_sides_of_shadow_boundary(browser, page, host_is_container):
    page.set_content(
        '<section class="row"><button id="save">Save</button><div id="host"></div></section>'
    )
    page.locator("#host").evaluate(
        """(host,onHost) => {
        host.className=onHost ? "source" : "";
        const root=host.attachShadow({mode:"open"});
        root.innerHTML=onHost ? '<span>Item 1</span>' : '<div class="source"><span>Item 1</span></div>';
    }""",
        host_is_container,
    )
    compare(browser, BUTTON, ["save"])
    page.locator("#host").evaluate("""host => {
        host.className='';
        host.shadowRoot.innerHTML='<span>Item 1</span>';
    }""")
    compare(browser, BUTTON, [])


@pytest.mark.parametrize("token", ["ancestors", "above:.source"])
def test_parent_walk_does_not_follow_named_html_properties(page, token):
    # Check the diagnostic primitive in isolation. Playwright's own ancestor
    # search can encounter named properties too.
    page.set_content(f"""<!doctype html><article id="outer">
        <form id="box" name="host" class="source">
            <input name="parentNode"><input name="parentElement"><input name="matches">
            {MARK}
        </form></article>""")
    assert page.evaluate("""() => document.host === document.querySelector("form") &&
        document.host.parentNode instanceof HTMLInputElement""")
    query = page.locator("span").locator("testence_scan=" + token)
    expected = ["outer", "BODY", "HTML"]
    if token == "ancestors":
        expected.insert(0, "box")
    assert query.evaluate_all("els => els.map(el => el.id || el.tagName)") == expected


def test_ancestor_filter_is_fresh_after_the_click_moves_the_marker(browser, page):
    page.set_content(f"""
        <section class="row"><div class="source" id="first">{MARK}</div>
            <button id="before">Save</button></section>
        <section class="row"><div class="source" id="last"></div>
            <button id="after">Save</button></section>
        <script>
        window.clicks=[];
        document.addEventListener("click", e => {{
            window.clicks.push([e.target.id,e.isTrusted]);
            document.querySelector("#last").append(document.querySelector("#first span"));
        }});
        </script>""")
    compare(browser, BUTTON, ["before"])
    browser.click(BUTTON)
    assert page.locator("#last span").is_visible()
    assert page.locator("#last span").inner_text() == "Item 1"
    compare(browser, BUTTON, ["after"])
    assert page.evaluate("window.clicks") == [["before", True]]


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
