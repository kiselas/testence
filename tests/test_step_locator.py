"""A reused selector must still produce a fresh, strict browser observation."""

from __future__ import annotations

from contextvars import copy_context
from dataclasses import replace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Page

from testence.dsl.steps import Actions, StepFailed
from testence.engine import Target, _step_locator, secondary_waits
from testence.engine.playwright_cdp import PlaywrightCdpEngine

SAVE = Target("role", "button", name="Save")
ROW = Target("css", "section.panel")


def actions(engine):
    events = []
    writer = Mock()
    writer.emit.side_effect = lambda kind, **data: events.append(dict(kind=kind, **data))
    return Actions(engine, writer, "test"), events


@pytest.fixture
def local(monkeypatch):
    engine = PlaywrightCdpEngine()
    engine._page = engine._scope = object.__new__(Page)
    make = Mock(side_effect=lambda *args, **kwargs: object())
    monkeypatch.setattr(engine, "_build_locator", make)
    monkeypatch.setattr(engine, "element_fingerprint", lambda target: {})
    return engine, actions(engine)[0], make


@pytest.mark.parametrize(
    "target",
    [
        SAVE,
        ROW,
        Target("placeholder", "Type"),
        Target("text", "go", exact=False),
        Target("label", "Key", within=ROW),
        replace(SAVE, within=ROW),
    ],
)
def test_one_slot_per_step_and_no_reference_in_copied_contexts(local, target):
    engine, ex, make = local
    with ex.step("first", target):
        first = engine._locate(target)
        assert engine._locate(target) is first
        ctx = copy_context()
    slot = ctx.run(_step_locator.active.get)
    assert slot is not None
    assert (slot.engine, slot.target, slot.page, slot.locator) == (None,) * 4
    assert _step_locator.active.get() is None
    with ex.step("second", target):
        assert engine._locate(target) is not first
    assert make.call_count == 2
    assert engine._locate(target) is not engine._locate(target)


@pytest.mark.parametrize(
    "target",
    [
        Target("testid", "save"),
        replace(SAVE, within=Target("testid", "row")),
        replace(SAVE, nth=0),
        replace(SAVE, within=replace(ROW, nth=2)),
    ],
)
def test_runtime_settings_and_positions_keep_the_full_lookup(local, target):
    engine, ex, _ = local
    with ex.step("check", target):
        assert _step_locator.active.get() is None
        assert engine._locate(target) is not engine._locate(target)


@pytest.mark.parametrize("kind", ["trace", "frame", "equal", "engine", "unique", "page"])
def test_scopes_and_unique_scans_are_never_aliased(local, kind, monkeypatch):
    engine, ex, make = local
    with ex.step("check", SAVE):
        original = engine._locate(SAVE)
        owner = engine
        target = SAVE
        depth = None
        if kind == "trace":
            engine._tracing = True
        elif kind == "frame":
            engine._scope = object()
        elif kind == "equal":
            target = replace(SAVE)
        elif kind == "engine":
            owner = PlaywrightCdpEngine()
            owner._scope = owner._page = engine._page
            monkeypatch.setattr(owner, "_build_locator", make)
        elif kind == "unique":
            depth = 0
        else:
            engine._scope = engine._page = object.__new__(Page)
        other = owner._locate(target, unique_depth=depth)
        assert other is not original
        assert (owner._locate(target, unique_depth=depth) is other) == (kind == "page")


def test_failed_build_after_switch_cannot_relabel_the_previous_locator(local):
    engine, ex, make = local
    make.side_effect = [object(), RuntimeError("new page"), object()]
    with ex.step("switch", SAVE):
        initial = engine._locate(SAVE)
        engine._scope = engine._page = object.__new__(Page)
        with pytest.raises(RuntimeError, match="new page"):
            engine._locate(SAVE)
        assert engine._locate(SAVE) is not initial
    assert make.call_count == 3


def test_nested_steps_and_deferred_render_keep_their_own_boundaries(local, monkeypatch):
    engine, ex, _ = local
    flush = Mock()
    monkeypatch.setattr(engine, "wait_until_rendered", flush)
    with ex.step("parent", SAVE):
        outer = engine._locate(SAVE)
        with ex.step("child", SAVE):
            assert engine._locate(SAVE) is not outer
        with ex.step("other"):
            assert _step_locator.active.get() is None
        engine._render_due = True
        assert engine._locate(SAVE) is outer
        flush.assert_called_once_with()


@pytest.mark.parametrize("reason", ["interrupt", "error", "diagnostic", "soft"])
def test_slot_dropped_even_if_step_or_fingerprint_fails(local, reason, monkeypatch):
    engine, ex, _ = local
    captured = []

    def broken(_):
        raise ValueError("diagnostic")

    monkeypatch.setattr(engine, "element_fingerprint", broken)
    monkeypatch.setattr(engine, "describe_matches", lambda _: "")

    def run():
        with ex.step("check", SAVE, check=True):
            engine._locate(SAVE)
            captured.append(copy_context())
            if reason == "interrupt":
                raise KeyboardInterrupt
            if reason != "diagnostic":
                raise AssertionError("different")

    if reason == "soft":
        with pytest.raises(AssertionError):
            with ex.soft("check"):
                run()
                assert _step_locator.active.get() is None
    else:
        expected = {"interrupt": KeyboardInterrupt, "error": StepFailed, "diagnostic": ValueError}
        with pytest.raises(expected[reason]):
            run()
    assert _step_locator.active.get() is None
    slot = captured[0].run(_step_locator.active.get)
    assert slot is not None and slot.locator is None


def test_diagnostic_stays_outside_secondary_wait_capture(local, monkeypatch):
    engine, ex, _ = local
    ex._secondary_waits = (object(), [])
    seen = []

    def fingerprint(target):
        seen.append((secondary_waits.active.get(), engine._locate(target)))
        return {}

    monkeypatch.setattr(engine, "element_fingerprint", fingerprint)
    with ex.step("control", SAVE):
        locator = engine._locate(SAVE)
        capture = secondary_waits.active.get()
        assert capture is not None and capture[0] is engine
    assert seen == [(None, locator)]


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


def test_replacement_after_click_yields_new_fingerprint_and_duplicate_stays_strict(
    browser, monkeypatch
):
    page = browser.native_page()
    page.set_content("""<section class=panel><button id=old>Save</button></section>
        <script>window.count=0;document.onclick=e=>{
            if(e.target.tagName==="BUTTON"){
                count++; e.target.outerHTML='<button id="new">Save</button>'
            }
        }</script>""")
    ex, events = actions(browser)
    target = replace(SAVE, within=ROW)
    build = Mock(wraps=browser._build_locator)
    monkeypatch.setattr(browser, "_build_locator", build)
    ex.click(target)
    assert events[-1]["fingerprint"]["id"] == "new"
    assert sum(c.args[0] is target for c in build.call_args_list) == 1
    page.evaluate(
        "() => document.querySelector('section').append(document.querySelector('button').cloneNode(true))"
    )
    with pytest.raises(StepFailed, match="strict mode violation"):
        ex.click(target)
    assert page.evaluate("() => window.count") == 1


@pytest.mark.parametrize("enabled", [False, True])
def test_bound_state_does_not_reuse_the_first_visibility_result(browser, enabled, monkeypatch):
    page = browser.native_page()
    page.set_content('<button id="save">Save</button>')
    target = Target("css", "#save")
    ex, events = actions(browser)
    original = browser.expect_enabled

    def changed(t, wanted):
        page.evaluate(
            "v => {const b=document.querySelector('button');b.hidden=true;b.disabled=!v}", wanted
        )
        original(t, wanted, timeout_ms=1000)

    monkeypatch.setattr(browser, "expect_enabled", changed)
    check = ex.expect_enabled if enabled else ex.expect_disabled
    with pytest.raises(StepFailed, match="target no longer visible"):
        check(target, assertion_id="state.enabled", claim_id="state")
    assert [r["outcome"] for r in events if r["kind"] == "assertion"] == ["failed"]
