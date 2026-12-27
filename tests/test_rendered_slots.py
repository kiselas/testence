"""Visible text follows the flattened tree on each new locator resolution."""

import json

import pytest
from playwright.sync_api import Error

from testence.dsl import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.engine.rendered_text import rendered_text
from testence.evidence import EvidenceWriter


@pytest.fixture
def engine():
    browser = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=2000)
    browser.start()
    try:
        yield browser
    finally:
        browser.stop()


def test_text_in_a_hidden_default_slot_is_not_a_visible_receipt(engine, tmp_path):
    page = engine.native_page()
    page.set_content('<div id="state" style="min-height:20px">Saved</div>')
    page.evaluate("""() => {
        const host = document.querySelector("#state");
        host.attachShadow({mode:"open"}).innerHTML = '<slot style="visibility:hidden"></slot>';
    }""")
    target = Target("css", "#state")
    engine.expect_visible(target)
    assert page.locator("#state").inner_text() == ""
    with EvidenceWriter(tmp_path, worker="") as writer:
        actions = Actions(engine, writer, "slotted-result")
        with pytest.raises(StepFailed):
            actions.expect_text(target, "Saved", claim_id="unit", assertion_id="saved")
    events = [json.loads(row) for row in writer.path.read_text(encoding="utf-8").splitlines()]
    (check_event,) = [row for row in events if row["kind"] == "assertion"]
    assert check_event["claim_id"] == "unit" and check_event["assertion_id"] == "saved"
    assert check_event["oracle_kind"] == "ui" and check_event["outcome"] == "failed"
    for check in (engine.expect_text, engine.expect_unique_text):
        for text, exact in (("Saved", True), ("ave", False)):
            with pytest.raises(AssertionError, match="expected text"):
                check(target, text, timeout_ms=300, exact=exact)
    page.locator("slot").evaluate("el => el.style.visibility='visible'")
    engine.expect_text(target, "Saved")
    engine.expect_unique_text(target, "ave", exact=False)
    page.locator("slot").evaluate("el => el.style.opacity='0'")
    with pytest.raises(AssertionError, match="expected text"):
        engine.expect_text(target, "Saved", timeout_ms=300)


def test_fragment_visibility_is_scoped_to_one_query_and_composed_branch(engine):
    page = engine.native_page()
    target = Target("css", "#state")
    page.set_content('<div id="state"><span>Sa</span><span slot="status"><i>ve</i>d</span></div>')
    page.evaluate("""() => {
        const host = document.querySelector("#state");
        host.attachShadow({mode:"open"}).innerHTML =
            '<slot></slot><section style="opacity:0"><slot name="status"></slot></section>';
    }""")
    branch = page.locator("section")
    with pytest.raises(AssertionError, match="expected text"):
        engine.expect_text(target, "Saved", timeout_ms=350)
    # Visiting the hidden first fragment must not make its sibling opaque.
    with pytest.raises(AssertionError, match="expected text"):
        engine.expect_text(target, "d", exact=False, timeout_ms=300)
    branch.evaluate("el => el.style.opacity='1'")
    engine.expect_text(target, "Saved")
    branch.evaluate("el => el.style.opacity='0'")
    with pytest.raises(AssertionError, match="expected text"):
        engine.expect_unique_text(target, "Saved", timeout_ms=350)
    page.goto("data:text/html,<div id=state><span>Sa</span><span>ved</span></div>")
    engine.expect_text(target, "Saved")
    page.locator("#state").evaluate("el => el.after(el.cloneNode(true))")
    with pytest.raises(Error, match="strict mode violation"):
        engine.expect_text(target, "Saved")


def test_slot_order_cannot_turn_different_visible_text_into_success(engine):
    page = engine.native_page()
    page.set_content('<div id="state"><span>Sa</span><span slot="status">ve</span>d</div>')
    page.evaluate("""() => {
        document.querySelector("#state").attachShadow({mode:"open"}).innerHTML =
            '<slot></slot><slot name="status"></slot>';
    }""")
    target = Target("css", "#state")
    assert page.locator("#state").text_content() == "Saved"
    # innerText can still follow the light DOM here. Check physical order
    # independently on this single left-to-right line.
    assert (
        page.locator("#state").evaluate("""host => {
        const rect = node => {
            const range = document.createRange();
            range.selectNodeContents(node);
            return range.getBoundingClientRect();
        };
        return [...host.childNodes].filter(n => rect(n).width > 0)
            .sort((a,b) => rect(a).left - rect(b).left).map(n => n.textContent).join("");
    }""")
        == "Sadve"
    )
    for exact in (True, False):
        with pytest.raises(AssertionError, match="expected text"):
            engine.expect_text(target, "Saved", timeout_ms=300, exact=exact)
    page.locator("#state").evaluate("el => el.shadowRoot.innerHTML='<slot>Pending</slot>'")
    page.locator("[slot=status]").evaluate("el => el.removeAttribute('slot')")
    # The native content prefilter includes unused fallback text. Challenge
    # that combined value, and check the isolated rendering stage on its own.
    with pytest.raises(AssertionError, match="expected text"):
        engine.expect_text(target, "SavedPending", timeout_ms=300)
    assert page.locator("#state").locator(rendered_text("Saved", True)).count() == 1
    page.locator("slot").evaluate("slot => slot.textContent = ''")
    engine.expect_text(target, "Saved")
