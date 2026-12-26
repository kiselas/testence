"""Invisible separators cannot complete visible words in a rendered-text check."""

import pytest
from playwright.sync_api import Error

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.engine.protocol import RowCheck

FIELD = Target("css", "#status")
WANTED = "Order saved"


@pytest.fixture(scope="module")
def engine():
    browser = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        browser.start()
        yield browser
    finally:
        browser.stop()


def check(engine, mode, wanted=WANTED, *, timeout=1500):
    if mode == "unique":
        engine.expect_unique_text(FIELD, wanted, timeout_ms=timeout)
    else:
        engine.expect_text(FIELD, wanted, timeout_ms=timeout, exact=mode == "exact")


@pytest.mark.parametrize("mode", ["exact", "contains", "unique"])
@pytest.mark.parametrize(
    "gap",
    [
        "<i hidden> </i>",
        '<i style="visibility:hidden"> </i>',
        '<i style="opacity:0"> </i>',
        '<i style="opacity:0"><b> </b></i>',
        '<i style="display:none"> </i>',
    ],
)
def test_gap_needs_its_own_layout_even_when_the_box_is_visible(engine, mode, gap):
    page = engine.native_page()
    page.set_content(f'<div id="status">Order{gap}saved</div>')
    assert page.locator("#status").text_content() == WANTED
    engine.expect_visible(FIELD)
    with pytest.raises(AssertionError, match="expected text"):
        check(engine, mode, timeout=240)
    assert not engine.wait_ledger()[-1]["ok"]
    page.locator("#status").evaluate("el=>el.querySelector('i').replaceWith(' ')")
    check(engine, mode)


@pytest.mark.parametrize("mode", ["exact", "contains", "unique"])
@pytest.mark.parametrize(
    "markup",
    [
        "Order saved",
        "\n  Order saved\n",
        "<b>Order</b> <strong>saved</strong>",
        "Order<span> </span>saved",
        "<b>Ord</b>er <i>sa</i>ved",
        '<span style="display:contents">Order saved</span>',
        '<span style="visibility:hidden"><i style="visibility:visible">Order saved</i></span>',
    ],
)
def test_positive_paths_preserve_real_spaces(engine, mode, markup):
    engine.native_page().set_content(f'<div id="status">{markup}</div>')
    check(engine, mode)


@pytest.mark.parametrize("mode", ["exact", "contains", "unique"])
def test_painted_space_at_line_wrap_is_still_checked(engine, mode):
    page = engine.native_page()
    page.set_content(
        '<div id="status" style="font:16px monospace;width:7ch"><span>Order</span>'
        '<span id="gap" style="display:inline-block;white-space:pre"> </span>'
        '<span style="display:inline-block">saved</span></div>'
    )
    assert page.locator("#gap").evaluate("""el=>{
        const range=document.createRange();
        range.selectNodeContents(el.firstChild);
        return range.getBoundingClientRect().width>0 &&
            el.nextElementSibling.getBoundingClientRect().top >
            el.previousElementSibling.getBoundingClientRect().top;
    }""")
    check(engine, mode)
    page.locator("#gap").evaluate("el=>el.style.opacity='0'")
    with pytest.raises(AssertionError, match="expected text"):
        check(engine, mode, timeout=240)


@pytest.mark.parametrize("kind", ["shadow-text", "slot"])
@pytest.mark.parametrize("mode", ["exact", "contains", "unique"])
def test_hidden_composed_text_never_supplies_a_visible_match(engine, kind, mode):
    page = engine.native_page()
    page.set_content('<div id="status" style="min-height:32px"><span id="host"></span></div>')
    page.evaluate(
        """kind=>{
        const host=document.getElementById("host");
        const root=host.attachShadow({mode:"open"});
        if(kind==="slot"){
            host.textContent="Order saved";
            root.innerHTML='<slot style="visibility:hidden"></slot>';
        } else {
            root.textContent="Order saved";
            host.style.visibility="hidden";
        }
    }""",
        kind,
    )
    with pytest.raises(AssertionError, match="expected text"):
        check(engine, mode, timeout=240)
    page.evaluate("""()=>{
        const host=document.getElementById("host");
        (host.shadowRoot.querySelector('slot') || host).style.visibility="visible";
    }""")
    check(engine, mode)


@pytest.mark.parametrize("mode", ["exact", "contains", "unique"])
def test_visible_space_is_rechecked_after_replacement_in_the_same_document(engine, mode):
    page = engine.native_page()
    page.set_content('<div id="status">Order<span> </span>saved</div>')
    check(engine, mode)
    page.locator("#status span").evaluate("el=>el.outerHTML='<span hidden> </span>'")
    with pytest.raises(AssertionError, match="expected text"):
        check(engine, mode, timeout=240)
    page.locator("#status").evaluate("el=>el.textContent='Order saved'")
    check(engine, mode)


@pytest.mark.parametrize("mode", ["exact", "contains"])
def test_ambiguous_raw_matches_stay_ambiguous_before_filtering_the_gap(engine, mode):
    engine.native_page().set_content(
        '<div id="status">Order saved</div><div id="status">Order<i hidden> </i>saved</div>'
    )
    with pytest.raises(Error, match="strict mode violation"):
        check(engine, mode)


@pytest.mark.parametrize("mode", ["exact", "contains", "unique"])
@pytest.mark.parametrize("where", ["parent", "root", "second", "nested"])
def test_opacity_chain_never_leaks_across_siblings_or_queries(engine, mode, where):
    page = engine.native_page()
    page.set_content(
        '<section id="parent"><div id="status"><i>Order </i>'
        '<span id="second"><b id="nested">saved</b></span></div></section>'
    )
    selector = "#status" if where == "root" else "#" + where
    check(engine, mode)
    page.locator(selector).evaluate("el=>el.style.opacity='0'")
    with pytest.raises(AssertionError, match="expected text"):
        check(engine, mode, timeout=240)
    page.locator(selector).evaluate("el=>el.style.opacity='1'")
    check(engine, mode)


def test_scoped_row_cannot_borrow_the_visible_space_from_a_neighbour(engine):
    page = engine.native_page()
    page.set_content(
        '<article id="one"><p>Order<i hidden> </i>saved</p><b>Yes</b></article>'
        '<article id="two"><p>Order saved</p><b>No</b></article>'
    )
    row = Target("css", "#one")
    checks = [
        RowCheck("state", "saved", "expect_text", Target("css", "p", within=row), WANTED),
        RowCheck("flag", "saved", "expect_text", Target("css", "b", within=row), "Yes"),
    ]
    assert engine.observe_together(row, checks, timeout_ms=450) == ["mismatch", None]
    page.locator("#one i").evaluate("el=>el.replaceWith(' ')")
    assert engine.observe_together(row, checks, timeout_ms=1500) == [None, None]


@pytest.mark.parametrize("mode", ["exact", "contains", "unique"])
def test_live_frame_spacer_cannot_be_borrowed_from_parent_page(engine, mode):
    page = engine.native_page()
    page.set_content('<div id="status">Order saved</div><iframe></iframe>')
    with engine.frame(Target("css", "iframe")):
        engine.eval_js("""()=>{
            document.body.innerHTML='<div id="status">Order<span hidden> </span>saved</div>';
        }""")
        with pytest.raises(AssertionError, match="expected text"):
            check(engine, mode, timeout=240)
        engine.eval_js("()=>document.querySelector('span').replaceWith(' ')")
        check(engine, mode)


@pytest.mark.parametrize("value", ["Save.* (1)", 'OK >> "done"', "A  B", "Готово", "4"])
def test_single_text_node_still_compares_literal_content(engine, value):
    page = engine.native_page()
    page.set_content('<div id="status"></div>')
    page.locator("#status").evaluate("(el,text)=>el.textContent=text", value)
    check(engine, "exact", value)
    page.locator("#status").evaluate("(el,text)=>el.textContent=text+'8'", value)
    with pytest.raises(AssertionError, match="expected text"):
        check(engine, "exact", value, timeout=240)
