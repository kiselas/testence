"""Cross-outcome races. Change only the synthetic page, after a real browser read."""

from __future__ import annotations

import json
import zipfile
from types import SimpleNamespace

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Locator
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from testence.dsl import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

OUTCOMES = {key: Target("testid", key) for key in ("saved", "error", "rejected")}
CSS_OUTCOMES = {key: Target("css", f'[data-testid="{key}"]') for key in OUTCOMES}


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


@pytest.fixture(params=["plain", "mixed", "within", "frame", "css", "css-mixed", "css-frame"])
def scoped(ex, request):
    page = ex.engine._require_page()
    outcomes = dict(OUTCOMES)
    if request.param in ("css", "css-frame"):
        outcomes = dict(CSS_OUTCOMES)
    elif request.param == "css-mixed":
        page.evaluate("""() => {
            document.querySelector('[data-testid="saved"]').id = 'saved';
            document.querySelector('[data-testid="error"]').className = 'error';
        }""")
        outcomes["saved"] = Target("css", "#saved")
        outcomes["error"] = Target("css", "span.error")
    if request.param in ("frame", "css-frame"):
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


def test_live_probe_tracks_visibility_and_unfiltered_twins(ex, scoped):
    doc, outcomes = scoped
    probe = ex.engine._outcome_probe(outcomes)
    assert probe.count() == 0
    doc.evaluate("show(['saved'])")
    assert probe.count() == 1
    doc.evaluate("show([])")
    assert probe.count() == 0
    doc.locator("[data-testid=error]").first.evaluate("el => el.after(el.cloneNode(true))")
    assert probe.count() == 1
    with pytest.raises(AssertionError, match="outcome 'error' is ambiguous"):
        ex.engine.wait_for_outcome(outcomes, 1500)


def test_probe_applies_position_before_visibility(ex):
    page = ex.engine._require_page()
    targets = {"second": Target("css", "span", nth=1), "missing": Target("testid", "missing")}
    probe = ex.engine._outcome_probe(targets)
    page.evaluate("show(['saved', 'rejected'])")
    assert probe.count() == 0
    page.evaluate("show(['error'])")
    assert probe.count() == 1
    assert ex.engine.wait_for_outcome(targets, 1500) == "second"


def test_signal_never_overrides_a_conflict_at_confirmation(ex, scoped, monkeypatch):
    doc, outcomes = scoped
    doc.evaluate("window.response = ['saved']")
    wait = ex.engine._wait_for_visibility
    signals = []

    def switch(*args, **kwargs):
        result = wait(*args, **kwargs)
        if kwargs.get("outcome"):
            signals.append(result)
            doc.evaluate("show(['saved', 'rejected'])")
        return result

    monkeypatch.setattr(ex.engine, "_wait_for_visibility", switch)
    with pytest.raises(StepFailed, match="conflicting outcomes visible"):
        with ex.expect_outcome(outcomes, expected="saved"):
            ex.click(Target("role", "button", name="Save"))
    assert len(signals) == 1
    assert doc.evaluate("hits") == 1


@pytest.mark.parametrize("fault", ["conflict", "duplicate"])
def test_bad_signal_cannot_turn_into_success_before_confirmation(ex, scoped, monkeypatch, fault):
    doc, outcomes = scoped
    doc.evaluate("window.response = ['saved', 'rejected']")
    message = "conflicting outcomes visible at first observation"
    if fault == "duplicate":
        doc.evaluate("""() => {
            window.response = ['saved'];
            document.querySelector('button').addEventListener('click', e => {
                if (!e.isTrusted) return;
                const error = document.querySelector('span[data-testid="error"]');
                const twin = error.cloneNode(true);
                twin.id = "twin";
                error.after(twin);
            });
        }""")
        message = "outcome 'error' is ambiguous at first observation"
    wait = ex.engine._wait_for_visibility
    attribute = Locator.get_attribute
    samples: list[str | None] = []

    def observe(self, name, **kwargs):
        value = attribute(self, name, **kwargs)
        if name == "data-wake" or (name == "data-scan" and samples):
            samples.append(value)
        return value

    def clear_fault(*args, **kwargs):
        # Clear even on the previous engine, which returned no flags.
        result = wait(*args, **kwargs)
        if kwargs.get("outcome"):
            doc.evaluate("() => {document.querySelector('#twin')?.remove(); show(['saved']);}")
        return result

    monkeypatch.setattr(Locator, "get_attribute", observe)
    monkeypatch.setattr(ex.engine, "_wait_for_visibility", clear_fault)
    with pytest.raises(StepFailed, match=message):
        with ex.expect_outcome(outcomes, expected="saved"):
            ex.click(Target("role", "button", name="Save"))
    assert samples == ["v0,d1" if fault == "duplicate" else "v0,v2", "v0"]
    assert doc.evaluate("hits") == 1


def test_single_signal_does_not_choose_the_result(ex, scoped, monkeypatch):
    doc, outcomes = scoped
    doc.evaluate("show(['saved'])")
    attribute = Locator.get_attribute
    samples = []

    def replace_signal(self, name, **kwargs):
        value = attribute(self, name, **kwargs)
        if name in {"data-wake", "data-scan"}:
            samples.append(value)
        if name == "data-wake":
            doc.evaluate("show(['error'])")
        return value

    monkeypatch.setattr(Locator, "get_attribute", replace_signal)
    assert ex.engine.wait_for_outcome(outcomes, 2000) == "error"
    assert samples == ["v0", "v1"]


def test_build_once_per_wait_and_resolve_every_read(ex, scoped, monkeypatch):
    from testence.engine import outcome_snapshot

    doc, outcomes = scoped
    arms = outcome_snapshot._arms
    attribute = Locator.get_attribute
    builds = []
    reads = []

    def build(scope, locators):
        builds.append(len(locators))
        return arms(scope, locators)

    def read(self, name, **kwargs):
        value = attribute(self, name, **kwargs)
        if name in {"data-wake", "data-scan"}:
            reads.append((name, value))
        return value

    monkeypatch.setattr(outcome_snapshot, "_arms", build)
    monkeypatch.setattr(Locator, "get_attribute", read)
    doc.evaluate("show(['saved'])")
    assert ex.engine.wait_for_outcome(outcomes, 2000) == "saved"
    doc.evaluate("show(['error'])")
    assert ex.engine.wait_for_outcome(outcomes, 2000) == "error"
    assert builds == [3, 3]
    assert reads == [
        ("data-wake", "v0"),
        ("data-scan", "v0"),
        ("data-wake", "v1"),
        ("data-scan", "v1"),
    ]


@pytest.mark.parametrize("outcomes", [OUTCOMES, CSS_OUTCOMES])
def test_replace_frame_between_wake_and_confirmation(ex, outcomes, monkeypatch):
    page = ex.engine._require_page()
    page.set_content(
        '<iframe data-testid="checkout"></iframe><span data-testid="saved">Outside</span>'
    )
    attribute = Locator.get_attribute
    samples = []

    def swap(self, name, **kwargs):
        value = attribute(self, name, **kwargs)
        if name in {"data-wake", "data-scan"}:
            samples.append(value)
        if name == "data-wake":
            page.locator("iframe").evaluate("el => el.replaceWith(el.cloneNode())")
            page.frames[1].set_content('<div data-testid="rejected">Rejected</div>')
        return value

    with ex.engine.frame(Target("testid", "checkout")):
        page.frames[1].set_content('<div data-testid="saved">Saved</div>')
        monkeypatch.setattr(Locator, "get_attribute", swap)
        assert ex.engine.wait_for_outcome(outcomes, 2000) == "rejected"
    assert samples == ["v0", "v2"]


@pytest.mark.parametrize("when", ["data-wake", "data-scan", "late", "timeout"])
@pytest.mark.parametrize("change", ["order", "target", "scope"])
def test_do_not_relabel_results_after_a_callback(ex, monkeypatch, when, change):
    from testence.engine import playwright_cdp

    page = ex.engine._require_page()
    page.evaluate("show(['saved'])")
    outcomes = dict(OUTCOMES)
    attribute = Locator.get_attribute
    clock = SimpleNamespace(now=0.0)
    if when in {"late", "timeout"}:
        monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now))

    def change_binding(self, name, **kwargs):
        value = attribute(self, name, **kwargs)
        if name == when or (when in {"late", "timeout"} and name == "data-wake"):
            if change == "order":
                outcomes["saved"] = outcomes.pop("saved")
            elif change == "target":
                outcomes["saved"] = Target("testid", "other")
            else:
                monkeypatch.setattr(ex.engine, "_scope", page.frame_locator("iframe"))
            if when in {"late", "timeout"}:
                clock.now = 2.001
                if when == "timeout":
                    raise PlaywrightTimeoutError("expired during wake")
        return value

    monkeypatch.setattr(Locator, "get_attribute", change_binding)
    with pytest.raises(AssertionError, match="outcome scope or declaration changed"):
        ex.engine.wait_for_outcome(outcomes, 2000)


@pytest.mark.parametrize("poll", [False, True])
@pytest.mark.parametrize("conflict", [False, True])
@pytest.mark.parametrize("interrupt", [0, 1, 2])
def test_positional_outcome_stops_after_the_last_in_budget_read(
    ex, monkeypatch, poll, conflict, interrupt
):
    from contextlib import nullcontext

    from testence.engine import playwright_cdp

    page = ex.engine._require_page()
    states = {**OUTCOMES, "saved": Target("testid", "saved", nth=0)}
    page.evaluate(
        "names => { window.response = names; }", ["saved", "error"] if conflict else ["saved"]
    )
    original = Locator.is_visible
    reads: list[bool] = []
    real_time = playwright_cdp.time
    offset = 0.0

    def observe(self, **kw):
        nonlocal offset
        value = original(self, **kw)
        reads.append(value)
        if len(reads) == interrupt:
            offset = 3.0
        return value

    unknown = interrupt == 1 or (interrupt == 2 and not conflict)
    error = "outcome unobserved" if unknown else "conflicting outcomes"
    failed = bool(interrupt or conflict)
    with pytest.raises(StepFailed, match=error) if failed else nullcontext():
        with ex.expect_outcome(states, expected="saved", timeout_ms=2000) as result:
            ex.click(Target("role", "button", name="Save"))
            # Only the host clock moves. The click, signal and visibility
            # checks use the browser. Force the polling path independently
            # of recording a trace so the same fixture can cover both.
            monkeypatch.setattr(ex.engine, "_tracing", poll)
            clock = SimpleNamespace(**vars(real_time))
            clock.monotonic = lambda: real_time.monotonic() + offset
            monkeypatch.setattr(playwright_cdp, "time", clock)
            monkeypatch.setattr(Locator, "is_visible", observe)
    assert result.name == (None if failed else "saved")
    assert reads == [True, conflict, False][: interrupt or 3]
    assert page.evaluate("hits") == 1


@pytest.mark.parametrize("poll", [True, False])
@pytest.mark.parametrize("before", [True, False])
def test_separate_outcomes_cannot_hide_a_visible_error_in_another_frame(
    ex, monkeypatch, poll, before
):
    page = ex.engine._require_page()
    page.evaluate("""() => {
        document.body.appendChild(document.createElement("iframe"));
        window.response = ["saved", "error"];
    }""")
    if before:
        page.evaluate("show(['error'])")
    states = {**OUTCOMES, "saved": Target("testid", "saved", nth=0)}
    monkeypatch.setattr(ex.engine, "_tracing", poll)
    original = Locator.is_visible
    seen: list[bool] = []

    def switch(self, **kw):
        value = original(self, **kw)
        seen.append(value)
        if len(seen) == 1:
            monkeypatch.setattr(ex.engine, "_scope", page.frame_locator("iframe"))
        return value

    if before:
        monkeypatch.setattr(Locator, "is_visible", switch)
    with pytest.raises(StepFailed, match="outcome scope or declaration changed"):
        with ex.expect_outcome(states, expected="saved"):
            ex.click(Target("role", "button", name="Save"))
            if not before:
                monkeypatch.setattr(Locator, "is_visible", switch)
    assert seen == [not before]
    assert page.evaluate("hits") == int(not before)
    assert page.evaluate("!document.querySelector('[data-testid=error]').hidden")


@pytest.mark.parametrize("poll", [True, False])
def test_separate_reads_keep_the_live_frame_after_replacement(ex, monkeypatch, poll):
    page = ex.engine._require_page()
    page.set_content('<iframe data-testid="checkout"></iframe>')
    page.frames[1].set_content('<span data-testid="rejected">Old</span>')
    states = {**OUTCOMES, "saved": Target("testid", "saved", nth=0)}
    original = Locator.is_visible
    seen: list[bool] = []

    def replace(self, **kw):
        value = original(self, **kw)
        seen.append(value)
        if len(seen) == 1:
            page.locator("iframe").evaluate("el => el.replaceWith(el.cloneNode())")
            page.frames[1].set_content('<span data-testid="error">New</span>')
        return value

    with ex.engine.frame(Target("testid", "checkout")):
        monkeypatch.setattr(ex.engine, "_tracing", poll)
        monkeypatch.setattr(Locator, "is_visible", replace)
        assert ex.engine.wait_for_outcome(states, 2000) == "error"
        assert seen == [False, True, False]


def test_traced_poll_reuses_only_selectors_after_empty_read(ex, monkeypatch):
    from testence.engine import outcome_snapshot

    page = ex.engine._require_page()
    arms = outcome_snapshot._arms
    attribute = Locator.get_attribute
    builds = []
    reads = []

    def build(scope, locators):
        builds.append(len(locators))
        return arms(scope, locators)

    def read(self, name, **kwargs):
        assert name != "data-wake"
        value = attribute(self, name, **kwargs)
        if name == "data-scan":
            reads.append(value)
            if len(reads) == 1:
                page.evaluate("show(['error'])")
        return value

    monkeypatch.setattr(outcome_snapshot, "_arms", build)
    monkeypatch.setattr(Locator, "get_attribute", read)
    monkeypatch.setattr(ex.engine, "_tracing", True)
    assert ex.engine.wait_for_outcome(OUTCOMES, 2000) == "error"
    assert reads == ["", "v1"]
    assert builds == [3]


def test_empty_confirmation_needs_another_live_signal(ex, monkeypatch):
    page = ex.engine._require_page()
    page.evaluate("window.response = ['saved']")
    attribute = Locator.get_attribute
    reads: list[tuple[str, str | None]] = []

    def disappear(self, name, **kwargs):
        value = attribute(self, name, **kwargs)
        if name == "data-wake" or (reads and name == "data-scan"):
            reads.append((name, value))
            if len(reads) == 1:
                page.evaluate("show([])")
            elif len(reads) == 2:
                page.evaluate("show(['rejected'])")
        return value

    monkeypatch.setattr(Locator, "get_attribute", disappear)
    with ex.expect_outcome(OUTCOMES, expected="rejected") as result:
        ex.click(Target("role", "button", name="Save"))
    assert result.name == "rejected"
    assert reads == [
        ("data-wake", "v0"),
        ("data-scan", ""),
        ("data-wake", "v2"),
        ("data-scan", "v2"),
    ]
    assert page.evaluate("hits") == 1


@pytest.mark.parametrize("flags", [None, "", "v3", "v0,v0", "v1,d1", "v1,v0", "v00", "x"])
def test_short_wait_rejects_missing_or_malformed_signal(ex, monkeypatch, flags):
    page = ex.engine._require_page()
    page.evaluate("show(['saved'])")
    attribute = Locator.get_attribute
    calls = []

    def damaged(self, name, **kwargs):
        if name == "data-wake":
            calls.append(kwargs["timeout"])
            return flags
        return attribute(self, name, **kwargs)

    monkeypatch.setattr(Locator, "get_attribute", damaged)
    with pytest.raises(AssertionError, match="missing outcome signal|invalid outcome snapshot"):
        ex.engine.wait_for_outcome(OUTCOMES, 499)
    assert len(calls) == 1 and 0 < calls[0] <= 499


@pytest.mark.parametrize("reason", ["deadline", "timeout", "closed"])
def test_observed_conflict_survives_interrupted_confirmation(ex, monkeypatch, reason):
    from testence.engine import playwright_cdp

    page = ex.engine._require_page()
    page.evaluate("show(['saved', 'error'])")
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now))
    monkeypatch.setattr(playwright_cdp.outcome_snapshot, "time", playwright_cdp.time)
    attribute = Locator.get_attribute
    reads = []
    error = PlaywrightTimeoutError("timeout") if reason == "timeout" else PlaywrightError("closed")

    def interrupt(self, name, **kwargs):
        if name == "data-scan":
            reads.append(name)
            raise error
        value = attribute(self, name, **kwargs)
        if name == "data-wake":
            reads.append(name)
            if reason == "deadline":
                clock.now = 2.001
        return value

    monkeypatch.setattr(Locator, "get_attribute", interrupt)
    with pytest.raises(AssertionError, match="conflicting outcomes visible") as failure:
        ex.engine.wait_for_outcome(OUTCOMES, 2000)
    if reason == "deadline":
        assert reads == ["data-wake"]
    else:
        assert reads == ["data-wake", "data-scan"]
        assert failure.value.__cause__ is error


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


@pytest.mark.parametrize("css", [False, True])
def test_rechecks_shadow_visibility_and_aliases_without_mutating_page(ex, css):
    page = ex.engine._require_page()
    page.evaluate("""() => {
        const root = document.body.appendChild(document.createElement('main')).attachShadow({mode:'open'});
        const saved = document.querySelector('[data-testid="saved"]');
        root.host.className = 'receipt';
        saved.className = 'saved';
        saved.hidden = false;
        saved.style.display = 'contents';
        root.appendChild(saved);
        window.changes = 0;
        new MutationObserver(list => changes += list.length)
            .observe(document, {subtree:true, attributes:true, childList:true});
    }""")
    outcomes = {**OUTCOMES, "alias": OUTCOMES["saved"]}
    if css:
        outcomes["alias"] = Target("css", ".receipt .saved")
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
        Target("css", "span", nth=0),
        Target("css", "span:first-of-type"),
        Target("css", "css=span >> nth=0"),
        Target("css", '[data-testid="saved"]', within=Target("css", "body")),
    ):
        assert ex.engine.visible_outcomes({**OUTCOMES, "alias": target}) == ["saved", "alias"]


@pytest.mark.parametrize("hidden", [True, False])
def test_css_shadow_twin_is_ambiguous_before_dispatch(ex, hidden):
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
    states = {**OUTCOMES, "error": Target("css", 'span[data-testid="error"]')}
    with pytest.raises(StepFailed, match="outcome 'error' is ambiguous"):
        with ex.expect_outcome(states):
            ex.click(Target("role", "button", name="Save"))
    assert page.evaluate("hits") == 0


def test_css_aliases_and_replacement_use_one_fresh_read_each(ex, monkeypatch):
    page = ex.engine._require_page()
    page.evaluate("""() => {
        const saved=document.querySelector('[data-testid="saved"]');
        saved.id='saved';
        document.body.className='panel';
        show(['saved']);
    }""")
    states = {
        "saved": Target("css", ".panel #saved"),
        "alias": OUTCOMES["saved"],
        "error": OUTCOMES["error"],
    }
    reads = switch_after_read(monkeypatch, page, 1, ["error"])
    assert ex.engine.visible_outcomes(states) == ["saved", "alias"]
    page.evaluate("""() => {
        const error=document.querySelector('[data-testid="error"]');
        error.replaceWith(error.cloneNode(true));
    }""")
    assert ex.engine.visible_outcomes(states) == ["error"]
    assert reads == ["combined", "combined"]


def test_snapshot_cannot_accept_late_success(ex, scoped, monkeypatch):
    from testence.engine import outcome_snapshot

    page, outcomes = scoped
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
        ex.engine.wait_for_outcome(outcomes, 1000)
    assert len(calls) == 1


def test_scoped_hidden_duplicates_block_dispatch(ex, scoped):
    doc, outcomes = scoped
    doc.locator("[data-testid=error]").first.evaluate("el => el.after(el.cloneNode(true))")
    with pytest.raises(StepFailed, match="outcome 'error' is ambiguous"):
        with ex.expect_outcome(outcomes):
            pytest.fail("hidden duplicates allowed dispatch")
    assert doc.evaluate("hits") == 0


def test_missing_css_frame_cannot_be_mistaken_for_an_empty_precondition(ex, monkeypatch):
    page = ex.engine._require_page()
    page.set_content('<iframe data-testid="checkout"></iframe>')
    with ex.engine.frame(Target("testid", "checkout")):
        page.locator("iframe").evaluate("el => el.remove()")
        monkeypatch.setattr(ex.engine, "timeout_ms", 150)
        with pytest.raises(PlaywrightTimeoutError):
            ex.engine.preexisting_outcomes(CSS_OUTCOMES)


@pytest.mark.parametrize("outcomes", [OUTCOMES, CSS_OUTCOMES], ids=["semantic", "css"])
def test_frame_replacement_and_ambiguity_are_observed_live(ex, outcomes):
    page = ex.engine._require_page()
    page.set_content('<iframe data-testid="checkout"></iframe>')
    with ex.engine.frame(Target("testid", "checkout")):
        page.frames[1].set_content('<div data-testid="saved">Saved</div>')
        assert ex.engine.visible_outcomes(outcomes) == ["saved"]
        page.locator("iframe").evaluate("el => el.replaceWith(el.cloneNode())")
        page.frames[1].set_content('<div data-testid="error">Error</div>')
        assert ex.engine.visible_outcomes(outcomes) == ["error"]
        page.locator("iframe").evaluate("el => el.after(el.cloneNode())")
        with pytest.raises(StepFailed, match="strict mode violation|ambiguous"):
            with ex.expect_outcome(outcomes):
                pytest.fail("ambiguous frame allowed dispatch")


@pytest.mark.parametrize("css", [False, True])
def test_trace_nested_frame_keeps_semantic_scope_without_dom_changes(
    browser, monkeypatch, tmp_path, css
):
    monkeypatch.setattr(browser, "trace", "on")
    engine = browser.sibling()
    try:
        page = engine._require_page()
        page.set_content('<iframe title="outer"></iframe>')
        page.frames[1].set_content('<iframe title="inner"></iframe><p>Saved</p>')
        doc = page.frames[2]
        doc.set_content("""<section class="order" aria-label="Order">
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
        if css:
            outcomes["saved"] = Target("css", ".order p")
            outcomes["rejected"] = Target("css", ".order div")
        with engine.frame(Target("css", "iframe")), engine.frame(Target("css", "iframe")):
            assert engine.wait_for_outcome(outcomes, 2000) == "saved"
            aliases = {
                "label": Target("label", "Order number", within=panel),
                "placeholder": Target("placeholder", "ID", within=panel),
            }
            if css:
                aliases["placeholder"] = Target("css", 'input[placeholder="ID"]')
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
