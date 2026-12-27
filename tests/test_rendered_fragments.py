"""Invisible separators cannot complete visible words in a rendered-text check."""

import pytest
from playwright.sync_api import Error

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.engine.protocol import RowCheck
from testence.engine.rendered_text import SELECTOR

FIELD = Target("css", "#status")
WANTED = "Order saved"
WRAP = '<div id="status" style="font:16px/2 monospace;width:6ch">'
WORDS = "<span>Order</span> <span>saved</span>"
LINES = """el=>el.lastChild.getBoundingClientRect().top >
             el.firstChild.getBoundingClientRect().bottom"""

# Only the standalone kernel control removes the rectangle. Browser checks
# below exercise the original selector and unmodified DOM geometry.
COLLAPSED = """token=>{
    const root=document.querySelector('#status');
    let gaps=0;
    function collapsedRange(){
        const range=document.createRange(), rects=range.getClientRects.bind(range);
        range.getClientRects=()=>{
            if (range.startContainer===root.childNodes[1]) { ++gaps; return []; }
            return rects();
        };
        return range;
    }
    const selector=__SELECTOR__;
    const matched=selector.query(root,token)===root;
    return [matched,gaps];
}"""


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
@pytest.mark.parametrize("key", ["assignedSlot", "parentNode", "nodeType"])
def test_named_controls_cannot_skip_a_transparent_ancestor(engine, mode, key):
    page = engine.native_page()
    page.set_content(
        '<section><form id="receipt"><output id="status">Order saved</output></form></section>'
        f'<input form="receipt" name="{key}">'
    )
    # Keep the decoy outside the transparent ancestor. Following it would
    # take a shortcut to the body, even though the text still has a box.
    assert page.evaluate("key => document.forms[0][key] === document.querySelector('input')", key)
    owner = "form" if key == "nodeType" else "section"
    page.evaluate("tag => document.querySelector(tag).style.opacity = '0'", owner)
    assert page.locator("#status").evaluate("el => el.getBoundingClientRect().width > 0")
    with pytest.raises(AssertionError, match="expected text"):
        check(engine, mode, timeout=240)
    assert not engine.wait_ledger()[-1]["ok"]
    page.evaluate("tag => document.querySelector(tag).style.opacity = '1'", owner)
    check(engine, mode)


@pytest.mark.parametrize("mode", ["exact", "contains", "unique"])
def test_document_named_host_does_not_extend_the_ancestor_chain(engine, mode):
    page = engine.native_page()
    # Opacity zero also terminates the previous walk if it reaches this
    # unrelated form, keeping the regression control bounded.
    page.set_content(
        '<form name="host" style="opacity:0"></form><output id="status"><b>Order</b> saved</output>'
    )
    assert page.evaluate("() => document.host === document.forms[0]")
    check(engine, mode)


@pytest.mark.parametrize("mode", ["exact", "contains", "unique"])
def test_real_slot_wins_over_a_control_with_the_same_name(engine, mode):
    page = engine.native_page()
    page.set_content(
        '<div id="box"><form id="receipt"><output id="status">Order saved</output></form></div>'
        '<input form="receipt" name="assignedSlot">'
    )
    page.evaluate("""() => {
        const root = document.querySelector('#box').attachShadow({mode:'open'});
        root.innerHTML = '<slot style="display:block;opacity:0"></slot>';
    }""")
    assert page.evaluate("""() => document.forms[0].assignedSlot === document.querySelector('input')
        && document.querySelector('#box').shadowRoot.querySelector('slot').assignedElements()[0]
            === document.forms[0]""")
    with pytest.raises(AssertionError, match="expected text"):
        check(engine, mode, timeout=240)
    page.locator("slot").evaluate("el => el.style.opacity = '1'")
    check(engine, mode)


@pytest.mark.parametrize("key", ["firstChild", "nextSibling", "shadowRoot"])
@pytest.mark.parametrize("match", ["x", "s"])
def test_fragment_walk_stays_inside_the_form(engine, key, match):
    page = engine.native_page()
    # Exercise the selector kernel directly, without Playwright's own
    # text-content prefilter deciding the candidate set.
    page.set_content(
        '<section><form id="receipt"><b>Pending</b></form></section>'
        f'<button form="receipt" name="{key}">Order saved</button>'
    )
    script = """([key, mode]) => {
        const selector = __SELECTOR__;
        const form = document.forms[0];
        const root = key === 'nextSibling' ? form.parentElement : form;
        const found = text => selector.query(root, mode + JSON.stringify(text)) === root;
        return [form[key] === document.querySelector('button'), found('Order saved'), found('Pending')];
    }""".replace("__SELECTOR__", SELECTOR)
    assert page.evaluate(script, [key, match]) == [True, False, True]


@pytest.mark.parametrize("key", ["shadowRoot", "innerText", "textContent"])
@pytest.mark.parametrize("match", ["x", "s"])
def test_soft_wrap_reads_the_form_and_not_its_named_control(engine, key, match):
    page = engine.native_page()
    page.set_content(
        WRAP.replace("<div", "<form") + WORDS + f'</form><input form="status" name="{key}">'
    )
    assert page.evaluate("key => document.forms[0][key] === document.querySelector('input')", key)
    assert page.evaluate("() => (" + LINES + ")(document.forms[0])")
    script = COLLAPSED.replace(
        "__SELECTOR__", SELECTOR.replace("document.createRange()", "collapsedRange()")
    )
    token = match + '"' + WANTED + '"'
    assert page.evaluate(script, token) == [True, 1]
    page.evaluate("() => document.forms[0].style.textTransform='uppercase'")
    assert page.evaluate(script, token) == [False, 1]


@pytest.mark.parametrize("mode", ["exact", "contains", "unique"])
def test_soft_wrap_reflows_without_a_new_document(engine, mode):
    page = engine.native_page()
    page.set_content(WRAP + WORDS + "</div>")
    field = page.locator("#status")
    assert field.evaluate(LINES)
    check(engine, mode)
    field.evaluate("el=>el.style.width='30ch'")
    assert not field.evaluate(LINES)
    check(engine, mode)
    field.evaluate("el=>el.style.width='6ch'")
    assert field.evaluate(LINES)
    check(engine, mode)


@pytest.mark.parametrize("mode", ["exact", "contains", "unique"])
@pytest.mark.parametrize("hidden", ["hidden", 'style="visibility:hidden"', 'style="opacity:0"'])
def test_forced_line_change_cannot_validate_an_invisible_gap(engine, mode, hidden):
    page = engine.native_page()
    page.set_content(
        WRAP + f'<span>Order</span><i {hidden}> </i><span style="display:block">saved</span></div>'
    )
    field = page.locator("#status")
    assert field.evaluate(LINES) and field.text_content() == WANTED
    with pytest.raises(AssertionError, match="expected text"):
        check(engine, mode, timeout=240)


@pytest.mark.parametrize("mode", ["exact", "unique"])
def test_nonbreaking_space_keeps_its_identity(engine, mode):
    page = engine.native_page()
    page.set_content(WRAP + WORDS.replace("</span> <span>", "</span>&nbsp;<span>") + "</div>")
    assert not page.locator("#status").evaluate(LINES)
    check(engine, mode, "Order\u00a0saved")
    with pytest.raises(AssertionError, match="expected text"):
        check(engine, mode, timeout=240)


@pytest.mark.parametrize(
    "kind", ["soft", "same-line", "blocks", "zero-font", "nbsp", "uppercase", "shifted"]
)
@pytest.mark.parametrize("match", ["x", "s"])
def test_zero_box_requires_both_line_geometry_and_rendered_spelling(engine, kind, match):
    page = engine.native_page()
    html = WRAP + WORDS + "</div>"
    wanted = WANTED
    if kind == "same-line":
        html = html.replace("6ch", "30ch")
    elif kind == "shifted":
        html = html.replace("6ch", "30ch").replace(
            "<span>saved", '<span style="position:relative;top:40px">saved'
        )
    elif kind == "blocks":
        html = html.replace("<span>", '<span style="display:block">')
    elif kind == "zero-font":
        html = html.replace("16px/2 monospace;width:6ch", "0px/2 monospace;width:50px").replace(
            "<span>", '<span style="font:16px/2 monospace">'
        )
    elif kind == "nbsp":
        html = html.replace("</span> <span>", "</span>&nbsp;<span>")
        wanted = "Order\u00a0saved"
    elif kind == "uppercase":
        html = html.replace("width:6ch", "width:6ch;text-transform:uppercase")
    page.set_content(html)
    assert page.locator("#status").text_content() == wanted
    if kind in {"soft", "shifted"}:
        assert page.locator("#status").evaluate(LINES)
    script = COLLAPSED.replace(
        "__SELECTOR__", SELECTOR.replace("document.createRange()", "collapsedRange()")
    )
    assert page.evaluate(script, match + '"' + wanted + '"') == [kind == "soft", 1]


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
