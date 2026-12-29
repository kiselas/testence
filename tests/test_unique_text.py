"""An expected value must not hide an ambiguous address in a unique text check."""

import json
from types import SimpleNamespace

import pytest
from playwright.sync_api import Error, Locator

from testence.dsl import Actions, StepFailed
from testence.engine import Target, UnsupportedCapability, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

ROW = Target("css", "li", within=Target("testid", "history"))
STATUS = Target("css", "b", within=ROW)
READY = '<ul data-testid="history"><li><b>Ready</b></li></ul>'


@pytest.fixture(scope="module", params=["off", "on"])
def engine(request):
    browser = PlaywrightCdpEngine(headed=False, debug_port=0, trace=request.param, timeout_ms=1500)
    browser.start()
    try:
        yield browser
    finally:
        browser.stop()


@pytest.mark.parametrize(
    "extra,level",
    [
        ("<b>Pending</b>", 0),
        ("<b hidden>Pending</b>", 0),
        ("<b>Ready</b>", 0),
        ("</li><li>", 1),
        ("</li><li><b>Pending</b>", 1),
        ('</li></ul><ul data-testid="history"><li>', 2),
    ],
)
def test_conflicting_targets_stop_the_bound_step(engine, tmp_path, extra, level):
    page = engine._require_page()
    page.set_content(READY.replace("</b>", "</b>" + extra))
    if "Pending" in extra:
        engine.expect_text(STATUS, "Ready")  # collection mode still works
    writer = EvidenceWriter(tmp_path, worker="")
    try:
        ex = Actions(engine, writer, "report")
        with pytest.raises(StepFailed) as exc:
            ex.expect_text(STATUS, "Ready", unique=True, assertion_id="ready", claim_id="state")
        assert isinstance(exc.value.__cause__, Error)
        assert f"ambiguous text target at depth {level}" in str(exc.value)
    finally:
        writer.close()
    events = [json.loads(line) for line in writer.path.read_text(encoding="utf-8").splitlines()]
    (check,) = [e for e in events if e["kind"] == "assertion"]
    assert check["outcome"] == "inconclusive" and check["expected"]["unique"] is True
    assert check["assertion_id"] == "ready" and check["claim_id"] == "state"
    (end,) = [e for e in events if e["kind"] == "step.end"]
    assert end["status"] == "fail" and end["operation"]["dispatch"] == "raised"


def test_replacement_hidden_and_substring(engine):
    page = engine._require_page()
    page.set_content(READY.replace("Ready", "<span hidden>Ready</span>"))
    with pytest.raises(AssertionError, match="expected text"):
        engine.expect_unique_text(STATUS, "Ready", timeout_ms=250)
    page.set_content(READY.replace("Ready", "Already"))
    with pytest.raises(AssertionError, match="expected text"):
        engine.expect_unique_text(STATUS, "Ready", timeout_ms=250)
    engine.expect_unique_text(STATUS, "ready", exact=False)
    page.evaluate("""() => setTimeout(() => {
        document.querySelector("li").outerHTML="<li><b>Re<span>ady</span></b></li>"
    },120)""")
    engine.expect_unique_text(STATUS, "Ready")
    assert page.locator("b").inner_text() == "Ready"
    literal = 'OK >> "test" [1] (.*)'
    page.locator("b").evaluate("(el,text)=>el.textContent=text", literal)
    engine.expect_unique_text(STATUS, literal)
    page.locator("b").evaluate("el=>el.style.opacity=0")
    with pytest.raises(AssertionError, match="expected text"):
        engine.expect_unique_text(STATUS, literal, timeout_ms=250)


def test_scoped_live_frame_and_shadow(engine):
    page = engine._require_page()
    page.set_content(READY * 2 + "<iframe></iframe>")
    with engine.frame(Target("css", "iframe")):
        engine.eval_js("""()=>document.body.attachShadow({mode:"open"}).innerHTML=
            '<ul data-testid="history"><li><b>Ready</b></li></ul>'""")
        engine.expect_unique_text(STATUS, "Ready")
        engine.eval_js("""()=>document.body.shadowRoot.querySelector("li")
            .insertAdjacentHTML("beforeend","<b>Pending</b>")""")
        with pytest.raises(Error, match="ambiguous text target"):
            engine.expect_unique_text(STATUS, "Ready")
        page.evaluate("""() => {
            const frame=document.createElement("iframe");
            frame.srcdoc='<ul data-testid="history"><li><b>Ready</b></li></ul>';
            document.querySelector("iframe").replaceWith(frame);
        }""")
        engine.expect_unique_text(STATUS, "Ready")
        page.evaluate("()=>document.body.append(document.querySelector('iframe').cloneNode(true))")
        with pytest.raises(Error, match="strict mode violation"):
            engine.expect_unique_text(STATUS, "Ready")


@pytest.mark.parametrize("elapsed", [250, 251])
def test_one_native_read_under_the_original_deadline(engine, monkeypatch, elapsed):
    page = engine._require_page()
    page.set_content(READY)
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now / 1000))
    original = Locator.get_attribute
    reads = []

    def confirm(locator, name, *, timeout):
        reads.append(timeout)
        result = original(locator, name, timeout=timeout)
        clock.now = elapsed
        return result

    monkeypatch.setattr(Locator, "get_attribute", confirm)
    if elapsed == 250:
        engine.expect_unique_text(STATUS, "Ready", timeout_ms=250)
    else:
        with pytest.raises(AssertionError, match="expected text"):
            engine.expect_unique_text(STATUS, "Ready", timeout_ms=250)
    assert reads == [250]


def test_unique_text_never_waits_with_an_exhausted_setup_budget(engine, monkeypatch):
    engine._require_page().set_content(READY)
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now / 1000))
    original = Locator.or_

    def build(locator, other):
        clock.now = 250
        return original(locator, other)

    monkeypatch.setattr(Locator, "or_", build)
    monkeypatch.setattr(Locator, "get_attribute", lambda *a, **kw: pytest.fail("late dispatch"))
    with pytest.raises(AssertionError, match="expected text") as exc:
        engine.expect_unique_text(STATUS, "Ready", timeout_ms=250)
    assert "no time to confirm unique text" in str(exc.value.__cause__)


def test_duplicate_appearing_during_a_wait_is_not_a_text_match(engine):
    page = engine._require_page()
    page.set_content(READY.replace("Ready", "Pending"))
    page.evaluate("""() => setTimeout(() => {
        document.querySelector("li").insertAdjacentHTML("beforeend", "<b>Ready</b>")
    }, 120)""")
    with pytest.raises(Error, match="ambiguous text target at depth 0"):
        engine.expect_unique_text(STATUS, "Ready")
    assert page.locator("b").all_inner_texts() == ["Pending", "Ready"]


def test_nth_cannot_fulfill_uniqueness(engine):
    with pytest.raises(ValueError, match="nth"):
        engine.expect_unique_text(Target("css", "b", within=Target("css", "li", nth=0)), "Ready")


def test_guard_resets_between_polls_and_after_ambiguous_role(engine):
    page = engine._require_page()
    region = Target("role", "region", name="Jobs")
    status = Target("role", "status", within=region)
    page.set_content("""<section aria-label="Jobs"><output>Busy</output><output>Pending</output></section>
        <section aria-label="Other"><output>Ready</output></section>""")
    # Neither candidate has the desired text. The guard still has to run.
    with pytest.raises(Error, match="ambiguous text target at depth 0"):
        engine.expect_unique_text(status, "Ready")
    page.evaluate("""() => {
        document.querySelector("output").remove();
        setTimeout(() => document.querySelector("output").textContent="Ready",120);
    }""")
    engine.expect_unique_text(status, "Ready")
    assert page.locator("output").first.inner_text() == "Ready"
    page.evaluate("""() => {
        const row = document.querySelector("section");
        row.insertAdjacentHTML("beforebegin", '<section aria-label="Jobs">Empty</section>');
    }""")
    with pytest.raises(Error, match="ambiguous text target at depth 1"):
        engine.expect_unique_text(status, "Ready")
    page.locator("section").first.evaluate("node => node.remove()")
    engine.expect_unique_text(status, "Ready")


def test_unfiltered_status_must_have_a_visible_box(engine):
    page = engine._require_page()
    page.set_content(READY.replace("<b>", '<b style="display:block;width:0;height:0">'))
    assert page.locator("b").inner_text() == "Ready"
    assert not page.locator("b").is_visible()
    with pytest.raises(AssertionError, match="expected text"):
        engine.expect_unique_text(STATUS, "Ready", timeout_ms=250)


def test_unsupported_engine_cannot_downgrade_to_collection_search(engine, monkeypatch, tmp_path):
    engine._require_page().set_content(READY)
    monkeypatch.setattr(engine, "expect_unique_text", None)
    writer = EvidenceWriter(tmp_path, worker="")
    try:
        ex = Actions(engine, writer, "legacy")
        with pytest.raises(UnsupportedCapability, match="expect_unique_text"):
            ex.expect_text(STATUS, "Ready", unique=True, assertion_id="ready", claim_id="state")
        with pytest.raises(TypeError, match="unique"):
            ex.expect_text(STATUS, "Ready", unique=1)
    finally:
        writer.close()
