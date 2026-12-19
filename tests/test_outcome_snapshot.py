"""Cross-outcome races. Change only the synthetic page, after a real browser read."""

from __future__ import annotations

import json
import zipfile

import pytest
from playwright.sync_api import Locator

from testence.dsl import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

OUTCOMES = {key: Target("testid", key) for key in ("saved", "error", "rejected")}


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.fixture
def ex(browser, tmp_path):
    writer = EvidenceWriter(tmp_path / "evidence")
    try:
        browser.reset_taps()
        page = browser._require_page()
        page.goto("about:blank")
        page.set_content("""<!doctype html>
            <button>Save</button>
            <span data-testid="saved" hidden>Saved</span>
            <span data-testid="error" hidden>Error</span>
            <span data-testid="rejected" hidden>Rejected</span>
            <script>
            window.show = names => {
                for (const node of document.querySelectorAll('span'))
                    node.hidden = !names.includes(node.dataset.testid);
            };
            window.hits = 0;
            document.querySelector('button').onclick = e => {
                if (!e.isTrusted) return;
                ++hits;
                show(window.response);
            };
            </script>""")
        yield Actions(browser, writer, "outcome-snapshot")
    finally:
        writer.close()


def switch_after_read(monkeypatch, page, after, state):
    # The old path completes one is_visible per target. The combined path
    # returns all flags from a single get_attribute. Don't count wake-ups.
    reads = []
    original = Locator.is_visible
    attribute = Locator.get_attribute

    def change(kind):
        reads.append(kind)
        if len(reads) == after or kind == "combined":
            page.evaluate("names => show(names)", state)

    def separate(self, **kw):
        value = original(self, **kw)
        change("separate")
        return value

    def combined(self, name, **kw):
        value = attribute(self, name, **kw)
        if name == "data-scan":
            change("combined")
        return value

    monkeypatch.setattr(Locator, "is_visible", separate)
    monkeypatch.setattr(Locator, "get_attribute", combined)
    return reads


@pytest.fixture(params=["plain", "mixed", "within", "frame"])
def scoped(ex, request):
    page = ex.engine._require_page()
    outcomes = dict(OUTCOMES)
    if request.param == "frame":
        html = page.content()
        page.set_content(
            '<iframe data-testid="checkout"></iframe><div data-testid="error">Outside</div>'
        )
        child = page.frames[1]
        child.set_content(html)
        with ex.engine.frame(Target("testid", "checkout")):
            yield child, outcomes
        return
    if request.param == "within":
        page.evaluate("""() => {
            const panel = document.body.appendChild(document.createElement('section'));
            panel.dataset.testid = "panel";
            panel.append(...document.querySelectorAll("span"));
            document.body.insertAdjacentHTML("beforeend", '<div data-testid="error">Outside</div>');
        }""")
        panel = Target("testid", "panel")
        outcomes = {key: Target("testid", key, within=panel) for key in outcomes}
    elif request.param == "mixed":
        page.locator("[data-testid=saved]").evaluate("""el => {
            el.setAttribute('role', 'status');
            el.setAttribute('aria-label', 'Saved');
        }""")
        outcomes["saved"] = Target("role", "status", name="Saved")
    yield page, outcomes


def test_conflict_never_disappears_between_reads(ex, scoped, monkeypatch):
    page, outcomes = scoped
    page.evaluate("window.response = ['saved', 'rejected']")
    with pytest.raises(StepFailed, match="conflicting outcomes visible"):
        with ex.expect_outcome(outcomes, expected="saved"):
            ex.click(Target("role", "button", name="Save"))
            reads = switch_after_read(monkeypatch, page, 2, ["saved", "error"])
    assert reads == ["combined"]
    assert page.evaluate("hits") == 1


def test_two_successive_screens_are_not_simultaneous(ex, scoped, monkeypatch):
    page, outcomes = scoped
    page.evaluate("window.response = ['saved']")
    with ex.expect_outcome(outcomes, expected="saved"):
        ex.click(Target("role", "button", name="Save"))
        reads = switch_after_read(monkeypatch, page, 1, ["error"])
    assert reads == ["combined"]
    assert page.evaluate("hits") == 1


def test_precondition_never_empty_between_reads(ex, scoped, monkeypatch):
    page, outcomes = scoped
    page.evaluate("show(['error']); window.response = ['saved']")
    reads = switch_after_read(monkeypatch, page, 1, ["saved"])
    with pytest.raises(StepFailed, match="already visible"):
        with ex.expect_outcome(outcomes, expected="saved"):
            ex.click(Target("role", "button", name="Save"))
    assert page.evaluate("hits") == 0
    assert reads == ["combined"]


@pytest.mark.parametrize("hidden", [True, False])
def test_strict_across_shadow_roots_even_when_hidden(ex, hidden):
    page = ex.engine._require_page()
    page.evaluate(
        """hidden => {
        const host = document.body.appendChild(document.createElement('main'));
        const twin = document.querySelector('[data-testid="error"]').cloneNode(true);
        twin.hidden = hidden;
        host.attachShadow({mode:'open'}).appendChild(twin);
    }""",
        hidden,
    )
    with pytest.raises(StepFailed, match="outcome 'error' is ambiguous"):
        with ex.expect_outcome(OUTCOMES, expected="saved"):
            ex.click(Target("role", "button", name="Save"))
    assert page.evaluate("hits") == 0


def test_rechecks_shadow_visibility_and_aliases_without_mutating_page(ex):
    page = ex.engine._require_page()
    page.evaluate("""() => {
        const root = document.body.appendChild(document.createElement('main')).attachShadow({mode:'open'});
        const saved = document.querySelector('[data-testid="saved"]');
        saved.hidden = false;
        saved.style.display = 'contents';
        root.appendChild(saved);
        window.changes = 0;
        new MutationObserver(list => changes += list.length)
            .observe(document, {subtree:true, attributes:true, childList:true});
    }""")
    outcomes = {**OUTCOMES, "alias": OUTCOMES["saved"]}
    assert ex.engine.visible_outcomes(outcomes) == ["saved", "alias"]
    with pytest.raises(AssertionError, match="conflicting outcomes visible"):
        ex.engine.wait_for_outcome(outcomes, 2000)
    page.evaluate("document.querySelector('main').shadowRoot.firstChild.style.display = 'none'")
    assert ex.engine.visible_outcomes(outcomes) == []
    assert page.evaluate("changes") == 0


def test_unsupported_target_shapes_keep_their_own_scope(ex, monkeypatch):
    from testence.engine import outcome_snapshot

    page = ex.engine._require_page()
    page.evaluate("show(['saved'])")
    monkeypatch.setattr(outcome_snapshot, "snapshot", lambda *args: pytest.fail("unscoped read"))
    for target in (
        Target("css", "[data-testid=saved]"),
        Target("testid", "saved", nth=0),
        Target("testid", "saved", within=Target("css", "body")),
    ):
        assert ex.engine.visible_outcomes({**OUTCOMES, "alias": target}) == ["saved", "alias"]


def test_snapshot_cannot_accept_late_success(ex, monkeypatch):
    from testence.engine import outcome_snapshot

    page = ex.engine._require_page()
    page.evaluate("show(['saved'])")
    original = Locator.get_attribute
    calls = []

    def delayed(self, name, **kw):
        if name == "data-scan":
            calls.append(kw["timeout"])
            assert 0 < kw["timeout"] <= 1000
            raise outcome_snapshot.PlaywrightTimeoutError("scan exceeded deadline")
        return original(self, name, **kw)

    monkeypatch.setattr(Locator, "get_attribute", delayed)
    with pytest.raises(AssertionError, match="outcome unobserved within 1000 ms"):
        ex.engine.wait_for_outcome(OUTCOMES, 1000)
    assert len(calls) == 1


def test_scoped_hidden_duplicates_block_dispatch(ex, scoped):
    doc, outcomes = scoped
    doc.locator("[data-testid=error]").first.evaluate("el => el.after(el.cloneNode(true))")
    with pytest.raises(StepFailed, match="outcome 'error' is ambiguous"):
        with ex.expect_outcome(outcomes):
            pytest.fail("hidden duplicates allowed dispatch")
    assert doc.evaluate("hits") == 0


def test_frame_replacement_and_ambiguity_are_observed_live(ex):
    page = ex.engine._require_page()
    page.set_content('<iframe data-testid="checkout"></iframe>')
    with ex.engine.frame(Target("testid", "checkout")):
        page.frames[1].set_content('<div data-testid="saved">Saved</div>')
        assert ex.engine.visible_outcomes(OUTCOMES) == ["saved"]
        page.locator("iframe").evaluate("el => el.replaceWith(el.cloneNode())")
        page.frames[1].set_content('<div data-testid="error">Error</div>')
        assert ex.engine.visible_outcomes(OUTCOMES) == ["error"]
        page.locator("iframe").evaluate("el => el.after(el.cloneNode())")
        with pytest.raises(StepFailed, match="strict mode violation|ambiguous"):
            with ex.expect_outcome(OUTCOMES):
                pytest.fail("ambiguous frame allowed dispatch")


def test_trace_nested_frame_keeps_semantic_scope_without_dom_changes(
    browser, monkeypatch, tmp_path
):
    monkeypatch.setattr(browser, "trace", "on")
    engine = browser.sibling()
    try:
        page = engine._require_page()
        page.set_content('<iframe title="outer"></iframe>')
        page.frames[1].set_content('<iframe title="inner"></iframe><p>Saved</p>')
        doc = page.frames[2]
        doc.set_content("""<section aria-label="Order">
            <label>Order number<input placeholder="ID"></label>
            <p>Saved</p>
        </section><div>Rejected</div>""")
        doc.evaluate("""() => {
            window.changes = 0;
            new MutationObserver(list => changes += list.length)
                .observe(document, {subtree:true, attributes:true, childList:true});
        }""")
        panel = Target("role", "region", name="Order")
        outcomes = {
            "saved": Target("text", "Saved", within=panel),
            "rejected": Target("text", "Rejected", within=panel),
        }
        with engine.frame(Target("css", "iframe")), engine.frame(Target("css", "iframe")):
            assert engine.wait_for_outcome(outcomes, 2000) == "saved"
            aliases = {
                "label": Target("label", "Order number", within=panel),
                "placeholder": Target("placeholder", "ID", within=panel),
            }
            with pytest.raises(AssertionError, match="conflicting outcomes visible"):
                engine.wait_for_outcome(aliases, 2000)
        assert doc.evaluate("changes") == 0
        engine.finish_recording(failed=False, directory=tmp_path)
        with zipfile.ZipFile(tmp_path / "trace.zip") as trace:
            events = [json.loads(line) for line in trace.read("trace.trace").splitlines()]
        # The registered selector source can also contain "data-scan". Require
        # completed calls and the actual flags for both observations.
        scans = {
            event["callId"]
            for event in events
            if event["type"] == "before"
            and event["method"] == "getAttribute"
            and event["params"].get("name") == "data-scan"
        }
        assert len(scans) == 2
        assert [
            event["result"]["value"]
            for event in events
            if event["type"] == "after" and event["callId"] in scans
        ] == ["v0", "v0,v1"]
    finally:
        engine.stop()
