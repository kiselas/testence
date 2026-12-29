"""A collection text read keeps native ambiguity diagnostics before layout filtering."""

import json
from types import SimpleNamespace

import pytest
from playwright.sync_api import Error, Locator
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.engine import Target, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.engine.rendered_text import rendered_text, text_collection


@pytest.fixture(scope="module", params=["on", "off"])
def engine(request):
    browser = PlaywrightCdpEngine(headed=False, debug_port=0, trace=request.param, timeout_ms=1500)
    browser.start()
    try:
        yield browser
    finally:
        browser.stop()


FIELD = Target("css", "output")


@pytest.mark.parametrize("exact,mode", [(True, "x"), (False, "s")])
@pytest.mark.parametrize(
    "label",
    [
        "",
        "Ready",
        " Сохранено\u00a0№ 1 ",
        'a" >> internal:or=\\x',
        "a\t\rb\n\x00\x1f",
        "Ω\u2028🍲",
        "4" * 8192,
    ],
)
def test_selector_data_preserves_wire_encoding(monkeypatch, exact, mode, label):
    class Chain:
        def __init__(self):
            self.selectors = []

        def locator(self, value):
            self.selectors.append(value)
            return self

        def or_(self, other):
            assert self is other
            return self

    import testence.engine.rendered_text as module

    monkeypatch.setattr(module, "Locator", Chain)
    chain = Chain()
    for text in (label, "other", label):
        chain.selectors.clear()
        token = mode + json.dumps(text, ensure_ascii=False)
        assert rendered_text(text, exact) == "testence_rendered=" + token
        assert text_collection(chain, FIELD, chain, text, exact) is chain
        assert chain.selectors == [
            "testence_rendered=start",
            "testence_rendered=add",
            "testence_rendered=f" + token,
        ]


def test_same_address_gets_fresh_content_after_replacement(engine):
    page = engine.native_page()
    page.set_content("<output>Saved</output>")
    engine.expect_text(FIELD, "Saved")
    page.locator("output").evaluate("el=>el.outerHTML='<output>Pending</output>'")
    with pytest.raises(AssertionError, match="expected text"):
        engine.expect_text(FIELD, "Saved", timeout_ms=250)
    engine.expect_text(FIELD, "Pending")
    page.locator("output").evaluate("el=>el.outerHTML='<output>Saved</output>'")
    engine.expect_unique_text(FIELD, "Saved")


@pytest.mark.parametrize("exact", [True, False])
def test_native_strictness_includes_all_matching_nodes_before_layout(engine, exact):
    page = engine._require_page()
    page.set_content("""<output id="other">Pending</output>
        <output id="one" hidden>Saved</output>
        <output id="two">Saved</output>
        <output id="three"><span hidden>Saved</span></output>""")
    with pytest.raises(Error, match="strict mode violation") as exc:
        engine.expect_text(FIELD, "Saved", exact=exact)
    message = str(exc.value)
    assert "resolved to 3 elements" in message
    for name in ("one", "two", "three"):
        assert f'id="{name}"' in message
    assert 'id="other"' not in message
    page.locator("#one, #three").evaluate_all("els=>els.forEach(el=>el.remove())")
    engine.expect_text(FIELD, "Saved", exact=exact)
    assert len(engine._waits) >= 2 and not engine._waits[-2]["ok"] and engine._waits[-1]["ok"]


def test_replacement_live_frame_and_shadow(engine):
    page = engine._require_page()
    page.set_content("<output>Saved</output><iframe></iframe>")
    with engine.frame(Target("css", "iframe")):
        engine.eval_js("""()=>document.body.attachShadow({mode:"open"}).innerHTML=
            '<output>Pending</output><output><b hidden>Saved</b></output>'""")
        with pytest.raises(AssertionError, match="expected text") as exc:
            engine.expect_text(FIELD, "Saved", timeout_ms=250)
        assert isinstance(exc.value.__cause__, PlaywrightTimeout)
        page.evaluate("""() => setTimeout(()=>{
            const frame=document.createElement("iframe");
            frame.srcdoc="<output>Pending</output><output>S<b>ave</b>d</output>";
            document.querySelector("iframe").replaceWith(frame);
        },120)""")
        engine.expect_text(FIELD, "Saved")
        assert page.frame_locator("iframe").locator("output").all_inner_texts() == [
            "Pending",
            "Saved",
        ]
        page.evaluate("()=>document.body.append(document.querySelector('iframe').cloneNode(true))")
        with pytest.raises(Error, match="strict mode violation"):
            engine.expect_text(FIELD, "Saved")


def test_hidden_fragment_and_unrelated_visible_text_cannot_combine(engine):
    page = engine._require_page()
    page.set_content("<output><span hidden>Saved</span>Pending</output><output>Other</output>")
    with pytest.raises(AssertionError, match="expected text"):
        engine.expect_text(FIELD, "saved", exact=False, timeout_ms=250)
    page.set_content("<output>ΟΣ<i hidden>!</i>Α</output>")
    with pytest.raises(AssertionError, match="expected text"):
        engine.expect_text(FIELD, "ος", exact=False, timeout_ms=250)
    for literal in ('Оплачено >> "x" [1] (.*)', "是 ✓ \\ end", "Σ 42", "رقم ٤"):
        page.locator("output").evaluate("(el,text)=>el.textContent=text", literal)
        engine.expect_text(FIELD, literal)


def test_raw_frame_transitions_stay_on_the_frame_specific_path(engine):
    page = engine._require_page()
    page.set_content(
        """<output>Other</output><iframe srcdoc="<main><output>Saved</output></main>"></iframe>"""
    )
    frame = "iframe >> internal:control=enter-frame >> "
    for field in (
        Target("css", frame + "output"),
        Target("css", "output", within=Target("css", frame + "main")),
    ):
        engine.expect_text(field, "Saved")
        with pytest.raises(AssertionError, match="expected text"):
            engine.expect_text(field, "Other", timeout_ms=250)


def test_open_shadow_root_and_duplicates_while_waiting_for_layout(engine):
    page = engine._require_page()
    page.set_content("<main></main>")
    page.evaluate("""() => {
        const root = document.querySelector("main").attachShadow({mode:"open"});
        root.innerHTML = '<output style="display:block;height:20px"><i hidden>Saved</i></output>';
        setTimeout(() => root.querySelector("i").hidden=false, 120);
    }""")
    engine.expect_text(FIELD, "Saved")
    assert page.locator("output").inner_text() == "Saved"
    page.evaluate("""() => {
        const root = document.querySelector("main").shadowRoot;
        root.querySelector("i").hidden=true;
        setTimeout(() => root.append(root.querySelector("output").cloneNode(true)), 120);
    }""")
    with pytest.raises(Error, match="strict mode violation") as exc:
        engine.expect_text(FIELD, "Saved")
    assert "resolved to 2 elements" in str(exc.value)
    page.locator("output").first.evaluate("node=>node.remove()")
    page.locator("i").evaluate("node=>node.hidden=false")
    engine.expect_text(FIELD, "Saved")


@pytest.mark.parametrize("elapsed", [250, 251])
def test_ready_collection_uses_one_read_and_rejects_late_confirmation(engine, monkeypatch, elapsed):
    page = engine._require_page()
    page.set_content("<output>Pending</output><output>Saved</output>")
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now / 1000))
    original = Locator.wait_for
    calls = []

    def record(locator, *, state, timeout):
        calls.append((state, timeout))
        original(locator, state=state, timeout=timeout)
        clock.now = elapsed

    monkeypatch.setattr(Locator, "wait_for", record)
    if elapsed == 250:
        engine.expect_text(FIELD, "Saved", timeout_ms=250)
    else:
        with pytest.raises(AssertionError, match="expected text") as exc:
            engine.expect_text(FIELD, "Saved", timeout_ms=250)
        assert isinstance(exc.value.__cause__, PlaywrightTimeout)
    assert calls == [("visible", 250)]


def test_collection_setup_exhaustion_never_dispatches_zero_timeout(engine, monkeypatch):
    engine._require_page().set_content("<output>Saved</output>")
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now / 1000))
    # Both the compiled page selector and the public Locator.or_ path
    # must charge setup time before issuing the first wait.
    original = playwright_cdp.text_collection

    def setup(*args, **kwargs):
        combined = original(*args, **kwargs)
        assert combined is not None
        clock.now = 250
        return combined

    monkeypatch.setattr(playwright_cdp, "text_collection", setup)
    monkeypatch.setattr(Locator, "wait_for", lambda *a, **kw: pytest.fail("late dispatch"))
    with pytest.raises(AssertionError, match="expected text") as exc:
        engine.expect_text(FIELD, "Saved", timeout_ms=250)
    assert "no time" in str(exc.value.__cause__)
