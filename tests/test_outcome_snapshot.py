"""Cross-outcome races. Change only the synthetic page, after a real browser read."""

from __future__ import annotations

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


def test_conflict_never_disappears_between_reads(ex, monkeypatch):
    page = ex.engine._require_page()
    page.evaluate("window.response = ['saved', 'rejected']")
    with pytest.raises(StepFailed, match="conflicting outcomes visible"):
        with ex.expect_outcome(OUTCOMES, expected="saved"):
            ex.click(Target("role", "button", name="Save"))
            reads = switch_after_read(monkeypatch, page, 2, ["saved", "error"])
    assert reads == ["combined"]
    assert page.evaluate("hits") == 1


def test_two_successive_screens_are_not_simultaneous(ex, monkeypatch):
    page = ex.engine._require_page()
    page.evaluate("window.response = ['saved']")
    with ex.expect_outcome(OUTCOMES, expected="saved"):
        ex.click(Target("role", "button", name="Save"))
        reads = switch_after_read(monkeypatch, page, 1, ["error"])
    assert reads == ["combined"]
    assert page.evaluate("hits") == 1


def test_precondition_never_empty_between_reads(ex, monkeypatch):
    page = ex.engine._require_page()
    page.evaluate("show(['error']); window.response = ['saved']")
    reads = switch_after_read(monkeypatch, page, 1, ["saved"])
    with pytest.raises(StepFailed, match="already visible"):
        with ex.expect_outcome(OUTCOMES, expected="saved"):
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
