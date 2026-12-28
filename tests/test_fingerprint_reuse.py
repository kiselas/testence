"""``evidence.fingerprints: once``: a green replay takes no fingerprint it has.

A fingerprint is the baseline of a heal proposal, taken after every green step with a
target (CSS selectors included), one browser round trip each, so the store holds the
last green run. That stays the default. A project can opt into ``once``: a replay
whose store holds the fingerprint of a step and target skips the call, and a changed
target takes it again.
"""

from __future__ import annotations

import json
import urllib.parse
from collections.abc import Iterator
from typing import Any

import pytest

from testence.dsl import Actions
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore

PAGE = "data:text/html," + urllib.parse.quote(
    """<!doctype html>
<label for=name>Name</label><input id=name>
<button>Save</button><button>Cancel</button>
<p id=out>ready</p>
"""
)

NAME = Target("label", "Name")
SAVE = Target("role", "button", name="Save")
CANCEL = Target("role", "button", name="Cancel")
OUT = Target("css", "#out")


@pytest.fixture(scope="module")
def browser() -> Iterator[PlaywrightCdpEngine]:
    engine = PlaywrightCdpEngine(headed=False)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


class _Counting:
    """The engine, counting the separate fingerprint calls."""

    def __init__(self, engine: PlaywrightCdpEngine) -> None:
        self._engine = engine
        self.fingerprints = 0

    def element_fingerprint(self, target: Target) -> dict[str, Any]:
        self.fingerprints += 1
        return self._engine.element_fingerprint(target)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._engine, name)


def _replay(
    browser, tmp_path, store: FingerprintStore, save: Target = SAVE, policy: str = "once"
) -> tuple[int, int]:
    browser.goto(PAGE)
    counting = _Counting(browser)
    writer = EvidenceWriter(tmp_path / f"run-{id(counting)}")
    try:
        ex = Actions(  # type: ignore[arg-type]
            counting, writer, "test_fp.py::case", store=store, fingerprints=policy
        )
        ex.fill(NAME, "alice", "type the name")
        ex.click(save, "save")
        ex.click(CANCEL, "cancel")
        ex.expect_visible(NAME, "the name field stays")
        ex.expect_text(OUT, "ready", "the status reads ready")
        steps = [
            doc
            for doc in map(json.loads, writer.path.read_text(encoding="utf-8").splitlines())
            if doc["kind"] == "step.end"
        ]
    finally:
        writer.close()
    assert all(step["status"] == "ok" for step in steps)
    return counting.fingerprints, len(steps)


def test_by_default_every_green_step_is_fingerprinted(browser, tmp_path):
    store = FingerprintStore(tmp_path / "fingerprints.json")
    first, steps = _replay(browser, tmp_path, store, policy="every-green")
    again, _steps = _replay(browser, tmp_path, store, policy="every-green")
    assert first == again == steps == 5  # the last green run, CSS targets included
    assert store.get("test_fp.py::case", "the status reads ready")


def test_once_a_green_replay_takes_no_fingerprint_it_has(browser, tmp_path):
    store = FingerprintStore(tmp_path / "fingerprints.json")
    first, steps = _replay(browser, tmp_path, store)
    assert first == steps == 5
    store.flush()

    replay, steps = _replay(browser, tmp_path, FingerprintStore(tmp_path / "fingerprints.json"))
    assert replay / steps <= 0.10
    assert replay == 0


def test_once_a_changed_target_is_fingerprinted_again(browser, tmp_path):
    store = FingerprintStore(tmp_path / "fingerprints.json")
    _replay(browser, tmp_path, store)
    changed, _steps = _replay(
        browser, tmp_path, store, save=Target("role", "button", name="Save", nth=0)
    )
    assert changed == 1


def test_an_unknown_policy_is_refused(tmp_path):
    from testence.config import Settings

    with EvidenceWriter(tmp_path) as writer, pytest.raises(ValueError, match="fingerprints"):
        Actions(object(), writer, "t", fingerprints="never")  # type: ignore[arg-type]
    (tmp_path / "testence.json").write_text(
        json.dumps({"evidence": {"fingerprints": "sometimes"}}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="every-green or once"):
        Settings.load(tmp_path).evidence_config()


def test_fingerprint_and_diagnostic_scan_share_fresh_dom_data(browser):
    page = browser._require_page()
    page.goto("about:blank")
    page.set_content("""<button id="real" data-testid="save">Save</button>""")
    target = Target("testid", "save")
    for label in ("Save", "Save 'quoted' {value}"):
        page.locator("#real").evaluate("(el, text) => el.textContent = text", label)
        fp = browser.element_fingerprint(target)
        assert fp["id"] == "real" and fp["text"] == label
        assert browser.candidate_elements() == [
            {"target": {"kind": "testid", "value": "save", "name": None}, "fingerprint": fp}
        ]
    page.locator("#real").evaluate("el => el.remove()")
    assert browser.element_fingerprint(target) == {}
    assert browser.candidate_elements() == []


def test_malformed_page_result_cannot_replace_the_stored_fingerprint(
    browser, tmp_path, monkeypatch
):
    page = browser._require_page()
    page.goto("about:blank")
    page.set_content("""<button id="real" data-testid="save">Save</button>""")
    target = Target("testid", "save")
    store = FingerprintStore(tmp_path / "fingerprints.json")
    with EvidenceWriter(tmp_path) as writer:
        ex = Actions(browser, writer, "fp", store=store)
        ex.expect_visible(target, "save is visible")
        known = store.get("fp", "save is visible")
        assert known and known["id"] == "real"
        # Model the malformed result even on drivers that isolate page scripts.
        bad = {"id": "obsolete", "testid": "other", "text": "Old"}
        monkeypatch.setattr(type(page.locator("button")), "evaluate_all", lambda *args: bad)
        monkeypatch.setattr(page, "evaluate", lambda *args: bad)
        ex.expect_visible(target, "save is visible")
        assert store.get("fp", "save is visible") == known
        ends = [
            event
            for event in map(json.loads, writer.path.read_text(encoding="utf-8").splitlines())
            if event["kind"] == "step.end"
        ]
        assert len(ends) == 2 and ends[1]["status"] == "ok"
        assert not ends[1].get("fingerprint")


def test_invalid_candidate_cannot_leave_one_apparently_unique_match(browser, monkeypatch):
    page = browser._require_page()
    page.goto("about:blank")
    page.set_content("""<button id="real">Save</button>""")
    (good,) = browser.candidate_elements()
    bad_fp = {**good["fingerprint"], "classes": [False]}
    for data in (
        {"id": "obsolete"},
        [good, {**good, "fingerprint": bad_fp}],
        [good, {**good, "target": {"kind": "role"}}],
    ):
        monkeypatch.setattr(page, "evaluate", lambda *args, data=data: data)
        assert browser.candidate_elements() == []


def test_snapshot_matches_literal_test_ids_without_interpreting_css(browser):
    page = browser._require_page()
    page.goto("about:blank")
    page.set_content("""<button id="decoy" data-testid="Save">Other</button>
        <button id="real">Save</button>""")
    # Opaque values must not turn into selectors or match an earlier button.
    for key in ("save", "01-save_2", "сохранить", "a.b", 'x"], #decoy, [id="x', "a\\b"):
        page.locator("#real").evaluate("(el, key) => el.dataset.testid = key", key)
        expected: dict[str, Any] = {
            "tag": "button",
            "id": "real",
            "testid": key,
            "role": "button",
            "ariaLabel": None,
            "text": "Save",
            "classes": [],
        }
        assert browser.element_fingerprint(Target("testid", key)) == expected
        page.locator("#real").evaluate("el => el.removeAttribute('data-testid')")
        assert browser.element_fingerprint(Target("testid", key)) == {}


def test_testid_snapshot_tracks_shadow_trees_and_respects_locator_scope(browser):
    page = browser._require_page()
    page.goto("about:blank")
    page.set_content("""<main></main><button data-testid="save" id="first">Save</button>
        <section><button data-testid="save" id="second">Other</button></section>
        <iframe srcdoc="<button data-testid='save' id='inside'>Save</button>"></iframe>
        <script>
        const outer = document.querySelector("main").attachShadow({mode:"open"});
        outer.innerHTML = '<div></div><button data-testid="save" id="outer">Shadow</button>';
        outer.querySelector("div").attachShadow({mode:"open"}).innerHTML =
            '<button data-testid="save" id="inner">Nested</button>';
        </script>""")
    save = Target("testid", "save")
    assert browser.element_fingerprint(save)["id"] == "first"
    assert browser.element_fingerprint(Target("testid", "save", nth=1))["id"] == "second"
    scoped = Target("testid", "save", within=Target("css", "section"))
    assert browser.element_fingerprint(scoped)["id"] == "second"
    with browser.frame(Target("css", "iframe")):
        assert browser.element_fingerprint(save)["id"] == "inside"
    page.evaluate("() => document.querySelectorAll('button').forEach(el => el.remove())")
    assert browser.element_fingerprint(save)["id"] == "outer"
    page.locator("#outer").evaluate("el => el.remove()")
    assert browser.element_fingerprint(save)["id"] == "inner"
    page.locator("main").evaluate("el => el.remove()")
    assert browser.element_fingerprint(save) == {}


@pytest.mark.parametrize("traced", [False, True])
def test_testid_snapshot_uses_one_read_even_for_absence(browser, monkeypatch, traced):
    from testence.engine import playwright_cdp

    page = browser._require_page()
    page.goto("about:blank")
    page.set_content("""<button id="real" data-testid="save">Save</button>""")
    calls = []
    evaluate = page.evaluate
    locator_type = type(page.locator("button"))
    evaluate_all = locator_type.evaluate_all

    def direct(expression, value):
        calls.append("page")
        return evaluate(expression, value)

    def batch(locator, expression):
        calls.append("locator")
        return evaluate_all(locator, expression)

    monkeypatch.setattr(playwright_cdp, "is_default_test_id", lambda locator, value: True)
    monkeypatch.setattr(browser, "_tracing", traced)
    monkeypatch.setattr(page, "evaluate", direct)
    monkeypatch.setattr(locator_type, "evaluate_all", batch)
    assert browser.element_fingerprint(Target("testid", "save"))["id"] == "real"
    assert browser.element_fingerprint(Target("testid", "missing")) == {}
    assert calls == ["locator" if traced else "page"] * 2


@pytest.mark.parametrize(
    "selector", ["#pay", ".cta", "button.primary.cta", "button", "button#pay.cta"]
)
def test_simple_css_fingerprint_matches_playwright_including_shadows(
    browser, selector, monkeypatch
):
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser._require_page()
    page.goto("about:blank")
    page.set_content("""<!doctype html><main></main>
        <button id=pay class="primary cta">Light</button>
        <script>
        const outer=document.querySelector('main').attachShadow({mode:'open'});
        outer.innerHTML='<div></div><button id=pay class="primary cta">Outer</button>';
        outer.querySelector('div').attachShadow({mode:'open'}).innerHTML =
            '<button id=pay class="primary cta">Inner</button>';
        </script>""")
    evaluate = page.evaluate
    calls = []

    def count(expression, arg):
        calls.append(arg)
        return evaluate(expression, arg)

    monkeypatch.setattr(page, "evaluate", count)
    for expected in ("Light", "Outer", "Inner", None):
        locator = page.locator(selector)
        reference = locator.evaluate_all(browser._FIRST_FINGERPRINT) or {}
        assert reference.get("text") == expected
        assert browser.element_fingerprint(Target("css", selector)) == reference
        if expected:
            locator.first.evaluate("el=>el.remove()")
    assert len(calls) == 4


@pytest.mark.parametrize("parent", [".panel", "#cart"])
def test_descendant_css_across_shadow_hosts(browser, monkeypatch, parent):
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser._require_page()
    page.goto("about:blank")
    page.set_content("""<!doctype html>
        <button class="pick">Outside</button>
        <main class="panel" id="cart"><article></article>
          <button class="pick">Light</button>
        </main>
        <aside></aside>
        <script>
        const outer = document.querySelector("article").attachShadow({mode:"open"});
        outer.innerHTML = '<div></div><button class="pick">Outer</button>';
        outer.querySelector("div").attachShadow({mode:"open"}).innerHTML =
            '<button class="pick">Inner</button>';
        document.querySelector("aside").attachShadow({mode:"open"}).innerHTML =
            '<button class="pick">Decoy</button><section class="panel" id="cart">' +
            '<button class="pick">Local</button></section>';
        </script>""")
    selector = f"{parent} button.pick"
    locator = page.locator(selector)
    evaluate = page.evaluate
    reads = []

    def count(expression, arg):
        reads.append(arg)
        return evaluate(expression, arg)

    monkeypatch.setattr(page, "evaluate", count)
    for expected in ("Light", "Outer", "Inner", "Local", None):
        reference = locator.evaluate_all(browser._FIRST_FINGERPRINT) or {}
        assert reference.get("text") == expected
        assert browser.element_fingerprint(Target("css", selector)) == reference
        if expected:
            locator.first.evaluate("el=>el.remove()")
    assert len(reads) == 5


def test_descendant_css_rechecks_the_host_after_change(browser, monkeypatch):
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser._require_page()
    page.goto("about:blank")
    page.set_content("""<main class="card"></main>
        <script>
        document.querySelector('main').attachShadow({mode:'open'}).innerHTML =
          '<b>First</b><div class="card"><b>Second</b></div>';
        </script>""")
    target = Target("css", ".card b")
    locator = page.locator(target.value)
    assert playwright_wait.is_simple_css(locator, target.value)
    for expected in ("First", "Second"):
        reference = locator.evaluate_all(browser._FIRST_FINGERPRINT)
        assert reference["text"] == expected
        assert browser.element_fingerprint(target) == reference
        page.locator("main").evaluate("el=>el.classList.toggle('card')")


@pytest.mark.parametrize("outer", [".summary", "#box"])
@pytest.mark.parametrize("middle", [".total", "#group"])
def test_summary_descendants_across_two_shadow_boundaries(browser, monkeypatch, outer, middle):
    from testence.engine import outcome_snapshot, playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("""<!doctype html>
        <aside></aside><main id="box" class="summary"><article></article>
          <div id="group" class="total"><dd>Light</dd></div></main>
        <footer></footer>""")
    page.evaluate("""() => {
        const shadow = el => el.attachShadow({mode:'open'});
        shadow(document.querySelector('aside')).innerHTML =
            '<div class="total" id="group"><dd>Wrong branch</dd></div>';
        const root = shadow(document.querySelector('article'));
        root.innerHTML = '<dd>Wrong level</dd><section class="total" id="group"><dd>Outer</dd></section>';
        shadow(root.querySelector('section')).innerHTML = '<dd>Inner</dd>';
        shadow(document.querySelector('footer')).innerHTML =
            '<main class="summary" id="box"><div class="total" id="group"><dd>Local</dd></div></main>';
    }""")
    target = Target("css", f"{outer} {middle} dd")
    locator = page.locator(target.value)
    assert playwright_wait.is_simple_css(locator, target.value)
    assert not outcome_snapshot.supports_outcome(target)
    evaluate = page.evaluate
    reads = []

    def count(expression, arg):
        reads.append(arg)
        return evaluate(expression, arg)

    monkeypatch.setattr(page, "evaluate", count)
    for expected in ("Light", "Outer", "Inner", "Local", None):
        reference = locator.evaluate_all(browser._FIRST_FINGERPRINT) or {}
        assert reference.get("text") == expected
        assert browser.element_fingerprint(target) == reference
        if expected:
            locator.first.evaluate("el => el.remove()")
    assert reads == [[None, target.value]] * 5


@pytest.mark.parametrize("selector", [".summary .total dd", ".summary .total dd.value"])
def test_summary_needs_two_distinct_ancestors_and_rechecks_after_moving(
    browser, monkeypatch, selector
):
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser.native_page()
    page.goto("about:blank")
    page.set_content('<!doctype html><main><article class="summary total"></article></main>')
    page.evaluate("""() => {
        document.querySelector("article").attachShadow({mode:"open"}).innerHTML =
            '<dd class="value">Updated</dd>';
    }""")
    locator = page.locator(selector)
    for owner, expected in (("", None), ("summary", "Updated"), ("total", None)):
        page.locator("main").evaluate("(node, value) => node.className = value", owner)
        reference = locator.evaluate_all(browser._FIRST_FINGERPRINT) or {}
        assert reference.get("text") == expected
        assert browser.element_fingerprint(Target("css", selector)) == reference


@pytest.mark.parametrize("owner", ["aside.inspector", "aside#details"])
def test_qualified_ancestor_preserves_first_match_and_private_text(browser, monkeypatch, owner):
    from testence.engine import playwright_wait
    from testence.engine._fingerprint import private_target

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("""<!doctype html><main class="inspector" id="details"><h3>Wrong tag</h3></main>
        <aside class="inspector" id="details"><div></div></aside>""")
    page.evaluate("""() => {
        document.querySelector('aside div').attachShadow({mode:'open'}).innerHTML =
            '<h3 hidden>First</h3><h3>Second</h3>';
    }""")
    target = Target("css", f"{owner} h3")
    locator = page.locator(target.value)
    assert playwright_wait.is_simple_css(locator, target.value)
    assert locator.count() == 2
    assert browser.element_fingerprint(target)["text"] == "First"
    token = private_target.set(target)
    try:
        result = browser.element_fingerprint(target)
    finally:
        private_target.reset(token)
    assert result == locator.evaluate_all(browser._PRIVATE_FIRST_FINGERPRINT)
    assert result["text"] == ""


@pytest.mark.parametrize(
    "selector",
    [
        "section button",
        ".summary  .total dd",
        ".summary > .total dd",
        ".summary .total .inner dd",
        ".summary .total dd:first-child",
        ".summary .total dd[attr]",
        ".summary .total dd, .outside",
        ".summary .total >> dd",
        ".summary .total dd\n",
        "aside.inspector > h3",
    ],
)
def test_descendant_diagnostics_do_not_consume_other_css(browser, monkeypatch, selector):
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    assert not playwright_wait.is_simple_css(browser.native_page().locator(selector), selector)


def test_complex_css_and_nondefault_scopes_use_locator_snapshots(browser, monkeypatch):
    from testence.engine import playwright_wait

    page = browser._require_page()
    page.goto("about:blank")
    page.set_content("""<!doctype html><section class="panel"><button id=pay>Buy</button></section>
       <iframe srcdoc="<button id='pay'>Frame</button>"></iframe>""")
    page.frame_locator("iframe").locator("#pay").wait_for()
    calls = []
    evaluate = page.evaluate

    def count(expression, arg):
        calls.append(arg)
        return evaluate(expression, arg)

    monkeypatch.setattr(page, "evaluate", count)
    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    for target in (
        Target("css", "section button"),
        Target("css", "section > button"),
        Target("css", ".panel  button"),
        Target("css", ".panel > button"),
        Target("css", ".panel button", nth=0),
        Target("css", ".panel button", within=Target("css", "body")),
        Target("css", "button:has-text('Buy')"),
        Target("css", "button, .unknown"),
        Target("css", "[id=pay]"),
        Target("css", "#pay", within=Target("css", "section")),
        Target("css", "#pay", nth=0),
        Target("role", "button", name="Buy"),
    ):
        assert browser.element_fingerprint(target)["text"] == "Buy"
    with browser.frame(Target("css", "iframe")):
        assert browser.element_fingerprint(Target("css", "#pay"))["text"] == "Frame"
    with monkeypatch.context() as trace:
        trace.setattr(browser, "_tracing", True)
        assert browser.element_fingerprint(Target("css", "#pay"))["text"] == "Buy"
        assert browser.element_fingerprint(Target("css", ".panel button"))["text"] == "Buy"
    monkeypatch.setattr(playwright_wait, "_driver_version", "untested")
    assert browser.element_fingerprint(Target("css", "#pay"))["text"] == "Buy"
    assert browser.element_fingerprint(Target("css", ".panel button"))["text"] == "Buy"
    assert not calls


def test_failed_css_snapshot_is_not_replayed(browser, monkeypatch):
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser._require_page()
    page.goto("about:blank")
    page.set_content('<button id="ready">Ready</button>')
    calls = []

    def broken(expression, arg):
        calls.append(arg)
        raise RuntimeError("execution context destroyed")

    monkeypatch.setattr(page, "evaluate", broken)
    assert browser.element_fingerprint(Target("css", "#ready")) == {}
    assert len(calls) == 1


def test_green_css_reads_keep_the_latest_fingerprint(browser, tmp_path, monkeypatch):
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser._require_page()
    page.goto("about:blank")
    page.set_content('<button id="ready">Ready</button>')
    store = FingerprintStore(tmp_path / "fp.json", worker="")
    with EvidenceWriter(tmp_path) as writer:
        actions = Actions(browser, writer, "test", store=store)
        target = Target("css", "#ready")
        for label in ("First", "Second"):
            page.locator("#ready").evaluate("(el,text) => el.textContent = text", label)
            actions.expect_visible(target, "visible")
            current = store.get("test", "visible")
            assert current is not None and current["text"] == label
        page.locator("#ready").evaluate("el => el.remove()")
        actions.expect_hidden(target, "visible")
        last = store.get("test", "visible")
        assert last is not None and last["text"] == "Second"


@pytest.mark.parametrize("change", ["remove", "replace", "adopt"])
def test_detached_snapshot_does_not_overwrite_green_baseline(
    browser, tmp_path, monkeypatch, change
):
    """The match array can outlive a re-render before evaluate_all reads its first node."""
    page = browser._require_page()
    page.goto("about:blank")
    page.set_content('<button id="known">Save</button><iframe></iframe>')
    store = FingerprintStore(tmp_path / "fingerprints.json")
    locator_cls = type(page.locator("button"))
    original = locator_cls.evaluate_all
    mutations = {
        "remove": "node.remove()",
        "replace": "node.replaceWith(Object.assign(node.cloneNode(true), {id:'replacement'}))",
        "adopt": "document.querySelector('iframe').contentDocument.body.append(node)",
    }
    calls = []

    def interrupted(locator, expression):
        calls.append(expression)
        return original(
            locator,
            "nodes => { const node=nodes[0]; "
            + mutations[change]
            + "; return ("
            + expression
            + ")(nodes); }",
        )

    with EvidenceWriter(tmp_path) as writer:
        actions = Actions(browser, writer, "case", store=store)
        actions.expect_visible(SAVE, "save")
        known = store.get("case", "save")
        assert known and known["id"] == "known"
        page.locator("button").evaluate("el => el.id='obsolete'")
        with monkeypatch.context() as patch:
            # With tracing the diagnostic still travels through the match array.
            patch.setattr(browser, "_tracing", True)
            patch.setattr(locator_cls, "evaluate_all", interrupted)
            actions.expect_visible(SAVE, "save")
        assert len(calls) == 1
        assert store.get("case", "save") == known
        ends = [
            event
            for event in map(json.loads, writer.path.read_text(encoding="utf-8").splitlines())
            if event["kind"] == "step.end"
        ]
        assert len(ends) == 2 and not ends[1].get("fingerprint")
        if change == "replace":
            actions.expect_visible(SAVE, "save")
            updated = store.get("case", "save")
            assert updated is not None and updated["id"] == "replacement"
        else:
            assert browser.element_fingerprint(SAVE) == {}


@pytest.mark.parametrize(
    ("selector", "markup"),
    [
        ('a.nav-link[href="/dishes"]', '<a class="nav-link" href="/dishes">Label</a>'),
        ('.panel span[aria-live="polite"]', '<span aria-live="polite">Label</span>'),
        ('.panel [type="password"]', '<input type="PASSWORD" id="password">'),
        ('[data-code="a.b_7"]', '<button data-code="a.b_7">Label</button>'),
    ],
)
def test_exact_attribute_fingerprint_uses_one_fresh_read(browser, monkeypatch, selector, markup):
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser._require_page()
    page.goto("about:blank")
    page.set_content('<!doctype html><main class="panel"><div></div></main>')
    page.evaluate(
        """html => {
        const root = document.querySelector("main");
        const outer = root.querySelector("div").attachShadow({mode:"open"});
        outer.innerHTML = "<article></article>" + html;
        outer.querySelector("article").attachShadow({mode:"open"}).innerHTML = html;
        root.insertAdjacentHTML("beforeend", html);
    }""",
        markup,
    )
    locator = page.locator(selector)
    evaluate = page.evaluate
    calls = []

    def count(expression, arg):
        calls.append(arg)
        return evaluate(expression, arg)

    monkeypatch.setattr(page, "evaluate", count)
    for remaining in (3, 2, 1, 0):
        assert locator.count() == remaining
        if remaining:
            locator.first.evaluate("(node, n) => node.id='node-' + n", remaining)
        reference = locator.evaluate_all(browser._FIRST_FINGERPRINT) or {}
        assert reference.get("id") == (f"node-{remaining}" if remaining else None)
        assert browser.element_fingerprint(Target("css", selector)) == reference
        if remaining:
            locator.first.evaluate("node => node.remove()")
    assert calls == [[None, selector]] * 4


@pytest.mark.parametrize(
    "selector",
    [
        '[aria-label="Two words"]',
        "[id=pay]",
        '[id="a" i]',
        '[id*="pay"]',
        '[id="one"][title="two"]',
        'a[href="a >> b"]',
        '[data-id="a\\2e b"]',
        '[name="first"] .later',
        '[data-id="x"],.other',
        '[type="text"]:visible',
    ],
)
def test_complex_attributes_stay_on_locator(browser, monkeypatch, selector):
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    locator = browser._require_page().locator(selector)
    assert not playwright_wait.is_simple_css(locator, selector)


def test_role_capture_uses_native_name_and_one_isolated_read(browser, monkeypatch):
    from playwright.sync_api import Locator

    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("""<span id=label>Save</span>
      <button hidden id=hidden>Save</button>
      <button id=decoy aria-label=Other>Save</button>
      <button id=main aria-labelledby=label>First</button>
      <article></article>
      <script>
      document.querySelector("article").attachShadow({mode:"open"}).innerHTML =
       '<button id=second aria-label=Save>Second</button>'
      </script>""")
    original = Locator.input_value
    reads = []

    def record(locator, **kwargs):
        reads.append(kwargs)
        return original(locator, **kwargs)

    monkeypatch.setattr(Locator, "input_value", record)
    for expected in ("main", "second", None):
        reference = browser._locate(SAVE).evaluate_all(browser._FIRST_FINGERPRINT) or {}
        assert reference.get("id") == expected
        reads.clear()
        assert browser.element_fingerprint(SAVE) == reference
        assert reads == [{"timeout": 500}]
        if expected:
            page.locator("#" + expected).evaluate("el=>el.remove()")
    page.set_content("<button>Save</button>")
    page.evaluate("""() => { Object.defineProperty(Element.prototype, "id",
        {get: () => 'page override'}) }""")
    assert browser.element_fingerprint(SAVE)["id"] is None
    page.goto("about:blank")


@pytest.mark.parametrize("damage", ["interrupted", "malformed", "absent"])
def test_failed_role_capture_never_falls_back(browser, monkeypatch, damage):
    from playwright.sync_api import Locator

    browser.native_page().set_content("<button>Save</button>")
    calls = []

    def broken(*args, **kwargs):
        calls.append("read")
        if damage == "interrupted":
            raise RuntimeError("destroyed")
        return '{"id":"obsolete"}' if damage == "malformed" else ""

    monkeypatch.setattr(Locator, "input_value", broken)
    monkeypatch.setattr(Locator, "evaluate_all", lambda *a, **kw: pytest.fail("replayed"))
    assert browser.element_fingerprint(SAVE) == {}
    assert calls == ["read"]


@pytest.mark.parametrize(
    "target",
    [
        Target("label", 'City "A"', exact=True),
        Target("placeholder", 'City "A"', exact=True),
        Target("text", 'City "A"', exact=True),
    ],
)
def test_semantic_snapshots_follow_live_native_matches(browser, target, monkeypatch):
    from playwright.sync_api import Locator

    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("""<article></article>
        <script>
        document.querySelector("article").attachShadow({mode:"open"}).innerHTML =
          '<label for=field>City "A"</label><input id=field placeholder="City &quot;A&quot;">'
        </script>""")
    for change in ("before", "after", None):
        if change:
            page.locator("label,input").evaluate_all(
                "(nodes,c) => nodes.forEach(el => el.className=c)", change
            )
        else:
            page.locator("article").evaluate("el=>el.remove()")
        expected = browser._locate(target).evaluate_all(browser._FIRST_FINGERPRINT) or {}
        assert expected.get("classes") == ([change] if change else None)
        with monkeypatch.context() as patch:
            patch.setattr(Locator, "evaluate_all", lambda *a, **kw: pytest.fail("main world"))
            assert browser.element_fingerprint(target) == expected


@pytest.mark.parametrize(
    "target",
    [
        Target("css", 'section:has(strong:text-is("Wanted")) h2'),
        Target("css", 'section[data-key="chosen"] > h2'),
        Target("role", "heading", name="Order", within=Target("testid", "chosen")),
        Target("role", "heading", name="Order", within=Target("css", 'section[data-key="chosen"]')),
        Target("text", "Order", exact=True, within=Target("role", "region", name="Selected")),
    ],
)
def test_scoped_snapshot_preserves_playwright_order_and_strict_actions(
    browser, target, monkeypatch
):
    from playwright.sync_api import Error, Locator

    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("""<!doctype html>
        <section><strong>Other</strong><h2>Order</h2></section>
        <article></article>
        <section aria-label=Selected data-testid=chosen data-key=chosen>
          <strong>Wanted</strong><h2 id=first>Order</h2>
        </section>
        <script>
        const copy=document.querySelector("[data-key]").cloneNode(true)
        copy.querySelector("h2").id="second"
        document.querySelector("article").attachShadow({mode:"open"}).append(copy)
        </script>""")
    locator = browser._locate(target)
    assert locator.count() == 2
    with pytest.raises(Error, match="strict mode violation"):
        browser.expect_text(target, "Order", timeout_ms=1500)
    for count in (2, 1, 0):
        expected = locator.evaluate_all(browser._FIRST_FINGERPRINT) or {}
        assert bool(expected) == bool(count)
        with monkeypatch.context() as patch:
            patch.setattr(
                Locator, "evaluate_all", lambda *a, **kw: pytest.fail("unexpected main-world read")
            )
            assert browser.element_fingerprint(target) == expected
        if count:
            locator.first.evaluate("el=>el.remove()")
    page.reload()


@pytest.mark.parametrize(
    "target",
    [
        Target("css", "css=section > h2"),
        Target("css", "section >> h2"),
        Target("css", "section > h2", nth=0),
        Target("text", "Order", within=Target("css", "section")),
        Target("text", "Order", within=Target("testid", "chosen", nth=0)),
    ],
)
def test_raw_or_positional_diagnostics_stay_out_of_isolated_scan(browser, target, monkeypatch):
    from testence.engine import outcome_snapshot

    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("<section data-testid=chosen><h2 id=current>Order</h2></section>")
    monkeypatch.setattr(
        outcome_snapshot, "fingerprint", lambda *args: pytest.fail("unexpected scan")
    )
    assert browser.element_fingerprint(target)["id"] == "current"


@pytest.mark.parametrize("scope", ["#checkout", "section.panel"])
def test_scoped_role_fingerprint_follows_replacement_after_click(browser, monkeypatch, scope):
    from playwright.sync_api import Error, Locator

    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("""<button id="outside">Save</button>
        <section id="checkout" class="panel"><button id="before">Save</button></section>
        <script>
        window.clicks = 0;
        document.addEventListener("click", event => {
            if (!event.isTrusted) return;
            window.clicks++;
            const copy = event.target.cloneNode(true);
            copy.id = 'after';
            event.target.replaceWith(copy);
        });
        </script>""")
    target = Target("role", "button", name="Save", within=Target("css", scope))
    browser.click(target)
    assert page.evaluate("window.clicks") == 1
    original = Locator.input_value
    reads = []

    def record(locator, **kwargs):
        reads.append(kwargs)
        return original(locator, **kwargs)

    monkeypatch.setattr(Locator, "input_value", record)
    monkeypatch.setattr(
        Locator, "evaluate_all", lambda *args: pytest.fail("unexpected main-world read")
    )
    assert browser.element_fingerprint(target)["id"] == "after"
    page.locator("#after").evaluate("el => el.after(el.cloneNode(true))")
    with pytest.raises(Error, match="strict mode violation"):
        browser.click(target)
    page.locator("section").evaluate("el => el.replaceChildren()")
    assert browser.element_fingerprint(target) == {}
    assert reads == [{"timeout": 500}, {"timeout": 500}]
    assert page.evaluate("window.clicks") == 1


@pytest.mark.parametrize(
    "case", ["raw", "chain", "nested", "nth", "parent-nth", "trace", "version", "frame"]
)
def test_scoped_role_fingerprint_fallback(browser, monkeypatch, case):
    from contextlib import nullcontext

    from testence.engine import outcome_snapshot, playwright_wait

    monkeypatch.setattr(
        playwright_wait, "_driver_version", "unknown" if case == "version" else "1.62.0"
    )
    page = browser.native_page()
    page.goto("about:blank")
    html = '<section><button id="inside">Save</button></section>'
    page.set_content(f"<iframe srcdoc='{html}'></iframe>" if case == "frame" else html)
    selector = {"raw": "css=section", "chain": "body >> section"}.get(case, "section")
    scope = Target(
        "css",
        selector,
        nth=0 if case == "parent-nth" else None,
        within=Target("css", "body") if case == "nested" else None,
    )
    target = Target("role", "button", name="Save", within=scope, nth=0 if case == "nth" else None)
    monkeypatch.setattr(browser, "_tracing", case == "trace")
    monkeypatch.setattr(outcome_snapshot, "fingerprint", lambda *a: pytest.fail("unexpected scan"))
    with browser.frame(Target("css", "iframe")) if case == "frame" else nullcontext():
        assert browser.element_fingerprint(target)["id"] == "inside"


def test_scoped_role_scan_requires_the_original_native_chain(browser, monkeypatch):
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    target = Target("role", "button", name="Save", within=Target("css", "#checkout"))
    locator = browser._locate(target)
    assert playwright_wait.is_scoped_role(locator, target)
    assert not playwright_wait.is_scoped_role(browser._locate(SAVE), target)
    assert not playwright_wait.is_scoped_role(locator.first, target)
    assert not playwright_wait.is_scoped_role(locator.locator("span"), target)
    other = Target("role", "button", name="Save", within=Target("css", "#other"))
    assert not playwright_wait.is_scoped_role(browser._locate(other), target)


@pytest.mark.parametrize("scope", [Target("testid", "chosen"), Target("css", "section")])
def test_scoped_diagnostic_never_replays_after_context_loss(browser, monkeypatch, scope):
    from playwright.sync_api import Locator

    from testence.engine import playwright_wait

    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("<section data-testid=chosen><h2 id=current>Order</h2></section>")

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    target = Target("role", "heading", name="Order", within=scope)
    calls = []

    def broken(*args, **kwargs):
        calls.append("scan")
        raise RuntimeError("execution context destroyed")

    monkeypatch.setattr(Locator, "input_value", broken)
    monkeypatch.setattr(Locator, "evaluate_all", lambda *args: pytest.fail("replayed"))
    assert browser.element_fingerprint(target) == {}
    assert calls == ["scan"]


@pytest.mark.parametrize(
    "css",
    [
        '.actions [data-title="Pick another"]',
        ".pick:not(.old)",
        ".actions:has(.live) .pick",
        '.actions:has(button:text-is("Pick now")) button',
        "button:first-child",
        "button, input",
    ],
)
def test_complex_row_fields_preserve_the_native_scope(browser, monkeypatch, css):
    from playwright.sync_api import Locator

    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("""<!doctype html><main></main><article></article>
        <script>
        const field = key => '<div class=actions><button class="pick live" id="' + key +
            '" data-title="Pick another">Pick now</button><input></div>';
        const row = body => '<section class=row><b>Order</b>' + body + '</section>';
        document.querySelector("main").innerHTML =
            field("outside") + row(field("outer") + row(field("inner"))) + row(field("second"));
        document.querySelector("article").attachShadow({mode:"open"}).innerHTML = row(field("shadow"));
        </script>""")
    owner = Target("css", '.row:has(b:text-is("Order"))')
    target = Target("css", css, within=owner)
    original = browser._locate(target)
    read = Locator.input_value
    calls = []

    def spy(self, *args, **kwargs):
        calls.append((args, kwargs))
        return read(self, *args, **kwargs)

    monkeypatch.setattr(Locator, "input_value", spy)
    for expected in ("outer", "inner", "second", "shadow", None):
        reference = original.evaluate_all(browser._FIRST_FINGERPRINT) or {}
        assert reference.get("id") == expected
        calls.clear()
        assert browser.element_fingerprint(target) == reference
        assert calls == [((), {"timeout": 500})]
        if expected:
            original.first.evaluate("el => el.closest('.actions').remove()")


def test_simple_css_diagnostic_reads_first_and_does_not_collect_a_list(browser, monkeypatch):
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("""<!doctype html><main class=menu>
        <span class=row id=one>First</span><span class=row id=two>Second</span>
        </main>""")
    target = Target("css", ".menu .row")
    page.evaluate("""() => {
        const original = document.querySelectorAll;
        window.listCalls = 0;
        document.querySelectorAll = function(selector) {
            if (selector === ".menu .row") window.listCalls++;
            return original.call(this, selector);
        };
    }""")
    try:
        assert browser.element_fingerprint(target)["id"] == "one"
        page.locator("#one").evaluate("el=>el.remove()")
        assert browser.element_fingerprint(target)["id"] == "two"
        assert page.evaluate("window.listCalls") == 0
    finally:
        page.goto("about:blank")


def test_row_diagnostic_tracks_nested_matches_and_replacement(browser, monkeypatch):
    from playwright.sync_api import Locator

    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("""<!doctype html>
        <main class=report-columns>
          <div><li><strong>#42 · XLSX</strong><span class=status id=wrong></span></li></div>
          <div>
            <ul><li><strong>#42 · XLSX old</strong><span class=status id=prefix></span></li>
            <li><span class=status id=outer hidden>Outer</span>
                <ul><li><strong>#42  ·\n XLSX</strong><span class=status id=inner>Inner</span></li></ul>
            </li></ul>
            <ul><li><article></article><span class=status id=host>Shadow</span></li></ul>
          </div>
        </main>
        <script>
        document.querySelector("article").attachShadow({mode:"open"}).innerHTML =
          '<strong>#42 · XLSX</strong>'
        </script>""")
    target = Target(
        "css", '.report-columns > div:last-child li:has(strong:text-is("#42 · XLSX")) .status'
    )
    owner = Target("css", target.value.removesuffix(" .status"))
    row = browser._locate(owner)
    locator = browser._locate(target)
    read = Locator.input_value
    queries = []

    def spy(self, *args, **kwargs):
        queries.append(self)
        return read(self, *args, **kwargs)

    monkeypatch.setattr(Locator, "input_value", spy)

    def verify(expected_id):
        reference = locator.evaluate_all(browser._FIRST_FINGERPRINT) or {}
        assert reference.get("id") == expected_id
        queries.clear()
        assert browser.element_fingerprint(target) == reference
        assert len(queries) == 1
        assert browser.element_fingerprint(owner) == (
            row.evaluate_all(browser._FIRST_FINGERPRINT) or {}
        )
        assert len(queries) == 2

    try:
        verify("outer")
        page.locator("#outer").evaluate("el=>el.remove()")
        verify("inner")
        page.locator("#inner").evaluate("el=>el.previousElementSibling.textContent='Other'")
        verify("host")
        page.locator("article").evaluate("el=>el.remove()")
        verify(None)
        page.locator("#inner").evaluate("""el=> {
            el.previousElementSibling.innerHTML='  #42 · XL&#8203;SX  ';
            el.outerHTML='<span class=status id=new>New</span>';
        }""")
        verify("new")
    finally:
        page.goto("about:blank")


@pytest.mark.parametrize(
    "css",
    [
        'li:has(strong:text-is("Wanted")) > span',
        'li:has(strong:text-is("Wanted")) span:first-child',
        'li:has(strong:text-is("Wanted")) span, li',
        'li:has(strong:text-is("Want\\"ed")) span',
        'li:has(strong:text-is("Wanted")):nth-child(2)',
        'li:has(> strong:text-is("Wanted")) span',
        'li:has(strong:text("Wanted")) span',
    ],
)
def test_other_row_grammars_preserve_the_original_locator(browser, monkeypatch, css):
    from playwright.sync_api import Locator

    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("""<ul><li id=other>Other</li>
        <li id=row><span id=first>One</span><strong>Wanted</strong></li>
        <li><strong>Want"ed</strong><span id=second>Two</span></li></ul>""")
    target = Target("css", css)
    reference = browser._locate(target).evaluate_all(browser._FIRST_FINGERPRINT)
    assert reference
    monkeypatch.setattr(Locator, "and_", lambda *a: pytest.fail("unexpected row intersection"))
    assert browser.element_fingerprint(target) == reference


@pytest.mark.parametrize(
    ("kind", "value", "name", "prefix"),
    [
        ("role", "button", "Pick", "button"),
        ("label", "City", None, "input"),
        ("css", ".status", None, "state"),
    ],
)
def test_scoped_row_diagnostics_use_live_fields_in_native_order(
    browser, monkeypatch, kind, value, name, prefix
):
    from playwright.sync_api import Locator

    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("""<!doctype html><main class=columns><div></div><div></div></main>
        <script>
        const row = (key, title) =>
            '<section class=row><b>' + title + '</b><button id=button-' + key + '>Pick</button>' +
            '<label>City<input id=input-' + key + '></label>' +
            '<span class=status id=state-' + key + '>State</span></section>';
        document.querySelector("div").innerHTML = row("wrong", "Wanted");
        const list = document.querySelector("div:last-child");
        list.innerHTML = row("prefix", "Wanted X") + row("first", "Wanted") +
            row("second", "Wanted") + '<article></article>';
        list.querySelector("article").attachShadow({mode:"open"}).innerHTML = row("shadow", "Wanted");
        </script>""")
    owner = Target("css", '.columns > div:last-child .row:has(b:text-is("Wanted"))')
    target = Target(kind, value, name=name, within=owner)
    original = browser._locate(target)
    read = Locator.input_value
    calls = []

    def spy(self, *args, **kwargs):
        calls.append((args, kwargs))
        return read(self, *args, **kwargs)

    monkeypatch.setattr(Locator, "input_value", spy)
    for expected in ("first", "second", "shadow", None):
        reference = original.evaluate_all(browser._FIRST_FINGERPRINT) or {}
        assert reference.get("id") == (f"{prefix}-{expected}" if expected else None)
        calls.clear()
        assert browser.element_fingerprint(target) == reference
        assert calls == [((), {"timeout": 500})]
        if expected:
            original.first.evaluate("el => el.closest('.row').remove()")


def test_scoped_row_falls_back_before_reading_on_unsupported_grammar(browser, monkeypatch):
    from testence.engine import outcome_snapshot, playwright_wait

    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("<section><b>Order</b><button id=current>Save</button></section>")
    row = 'section:has(b:text-is("Order"))'
    owner = Target("css", row)
    monkeypatch.setattr(outcome_snapshot, "fingerprint", lambda *a: pytest.fail("unexpected scan"))
    for target in (
        Target("css", "css=button", within=owner),
        Target("css", "button", nth=0, within=owner),
        Target("css", "button", within=Target("css", row, nth=0)),
        Target("css", "button", within=Target("css", row, within=Target("css", "body"))),
        Target("role", "button", within=Target("css", row + ":first-child")),
    ):
        assert browser.element_fingerprint(target)["id"] == "current"
    monkeypatch.setattr(playwright_wait, "_driver_version", "unknown")
    assert browser.element_fingerprint(Target("role", "button", within=owner))["id"] == "current"


def test_interrupted_scoped_row_is_never_replayed(browser, monkeypatch):
    from playwright.sync_api import Locator

    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    target = Target("role", "button", within=Target("css", 'section:has(b:text-is("Order"))'))
    calls = []

    def stop(*args, **kwargs):
        calls.append("scan")
        raise RuntimeError("interrupted")

    monkeypatch.setattr(Locator, "input_value", stop)
    monkeypatch.setattr(Locator, "evaluate_all", lambda *a: pytest.fail("replayed"))
    assert browser.element_fingerprint(target) == {}
    assert calls == ["scan"]


def test_row_snapshot_is_fresh_across_navigation_and_context_loss(browser, monkeypatch):
    from playwright.sync_api import Locator

    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser.native_page()
    target = Target("css", 'section:has(strong:text-is("Wanted")) .status')
    seen = []
    read = Locator.input_value

    def observe(locator, *args, **kwargs):
        seen.append((args, kwargs.get("timeout")))
        return read(locator, *args, **kwargs)

    monkeypatch.setattr(Locator, "input_value", observe)
    try:
        for i, marker in enumerate(("Wanted", "Other", "Wanted", "Other")):
            html = f"""<!doctype html><span data-scan='forged'></span>
                <section><strong>{marker}</strong><span class=status id=row{i}>Status {i}</span></section>"""
            page.goto("data:text/html," + urllib.parse.quote(html))
            expected = browser._locate(target).evaluate_all(browser._FIRST_FINGERPRINT) or {}
            assert expected.get("id") == (f"row{i}" if marker == "Wanted" else None)
            assert browser.element_fingerprint(target) == expected
            assert page.locator("[data-scan]").count() == 1
        assert seen == [((), 500)] * 4

        def fail(*args, **kwargs):
            seen.append("lost")
            raise RuntimeError("destroyed context")

        monkeypatch.setattr(Locator, "input_value", fail)
        monkeypatch.setattr(Locator, "evaluate_all", lambda *a: pytest.fail("unexpected retry"))
        assert browser.element_fingerprint(target) == {}
        assert seen[4:] == ["lost"]
    finally:
        page.goto("about:blank")


def test_once_uses_a_moved_workers_latest_target(browser, tmp_path):
    path = tmp_path / "fp.json"
    first = FingerprintStore(path, worker="gw1")
    assert _replay(browser, tmp_path / "original", first) == (5, 5)
    first.flush()
    moved = FingerprintStore(path, worker="gw0")
    assert _replay(browser, tmp_path / "moved", moved, save=CANCEL) == (1, 5)
    moved.flush()
    latest = FingerprintStore(path, worker="gw1")
    assert _replay(browser, tmp_path / "unchanged", latest, save=CANCEL) == (0, 5)
    assert _replay(browser, tmp_path / "restored", latest, save=SAVE) == (1, 5)
    latest.flush()
    merged = FingerprintStore(path, worker="")
    assert merged.get("test_fp.py::case", "save")["text"] == "Save"


@pytest.mark.parametrize("shadow", [False, True])
@pytest.mark.parametrize(
    ("kind", "value"),
    [("css", ".pick"), ("testid", "item"), ("testid", "item.with.dot")],
)
def test_direct_snapshot_does_not_follow_page_lookup_overrides(
    browser, monkeypatch, shadow, kind, value
):
    """Both nodes match. A redirected lookup can produce a valid but unrelated baseline."""
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("<!doctype html><main></main>")
    page.evaluate(
        """([shadow, key]) => {
            const parent = document.querySelector("main");
            const root = shadow ? parent.attachShadow({mode: "open"}) : document;
            const container = shadow ? root : parent;
            for (const id of ["first", "second"]) {
                const button = document.createElement("button");
                button.id = id;
                button.className = "pick";
                button.dataset.testid = key;
                button.textContent = id;
                container.append(button);
            }
            const other = root.querySelector("#second");
            root.querySelector = () => other;
            root.querySelectorAll = () => [other];
        }""",
        [shadow, value],
    )
    target = Target(kind, value)
    try:
        for name in ("first", "second"):
            assert browser.element_fingerprint(target) == {
                "tag": "button",
                "role": "button",
                "ariaLabel": None,
                "testid": value,
                "text": name,
                "id": name,
                "classes": ["pick"],
            }
            page.locator("#" + name).evaluate("node => node.remove()")
        assert browser.element_fingerprint(target) == {}
    finally:
        page.goto("about:blank")


def test_shadow_host_order_in_stored_ui_evidence(browser, tmp_path, monkeypatch):
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("""<!doctype html><main></main><aside></aside>
        <script>
        const Document = {}, DocumentFragment = {};
        const hosts = [...document.querySelectorAll("main,aside")];
        hosts[0].attachShadow({mode:"open"}).innerHTML =
            '<span class="state" id="current">Saved</span>';
        hosts[1].attachShadow({mode:"open"}).innerHTML =
            '<span class="state" id="other">Pending</span>';
        document.querySelectorAll = () => [hosts[1], hosts[0]];
        </script>""")
    store = FingerprintStore(tmp_path / "fp.json", worker="")
    try:
        with EvidenceWriter(tmp_path, worker="") as writer:
            actions = Actions(browser, writer, "case", store=store)
            actions.expect_text(
                Target("css", ".state"), "Saved", "receipt", claim_id="unit", assertion_id="saved"
            )
        events = [json.loads(line) for line in writer.path.read_text(encoding="utf-8").splitlines()]
        (check,) = [e for e in events if e["kind"] == "assertion"]
        assert check["oracle_kind"] == "ui" and check["outcome"] == "passed"
        assert check["claim_id"] == "unit" and check["assertion_id"] == "saved"
        (end,) = [e for e in events if e["kind"] == "step.end"]
        assert end["step"] == check["step"]
        assert end["fingerprint"] and end["fingerprint"] == store.get("case", "receipt")
        assert end["fingerprint"]["id"] == "current" and end["fingerprint"]["text"] == "Saved"
    finally:
        page.goto("about:blank")


def test_once_distinguishes_empty_accessible_name_in_parent_scope(browser, tmp_path):
    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("""
    <div role="group" aria-label="Primary"><button id="first">Save</button></div>
    <div role="group"><button id="second">Save</button></div>
    <script>
    window.clicked = [];
    document.onclick = e => clicked.push([e.target.id, e.isTrusted]);
    </script>""")
    store = FingerprintStore(tmp_path / "fingerprints.json")
    with EvidenceWriter(tmp_path) as writer:
        ex = Actions(browser, writer, "fp", store=store, fingerprints="once")
        for group, wanted in (
            (Target("role", "group", nth=0), "first"),
            (Target("role", "group", name="", nth=0), "second"),
        ):
            button = Target("role", "button", name="Save", within=group)
            ex.click(button, "save")
            assert store.holds("fp", "save", button.describe())
            fingerprint = store.get("fp", "save")
            assert fingerprint and fingerprint["id"] == wanted
    assert page.evaluate("window.clicked") == [["first", True], ["second", True]]


@pytest.mark.parametrize("reason", ["timeout", "read-error", "invalid"])
def test_failed_fingerprint_is_reported_only_on_its_own_step(
    browser, tmp_path, monkeypatch, reason
):
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

    from testence.engine import outcome_snapshot

    page = browser.native_page()
    page.goto("about:blank")
    page.set_content("""<button id="known">Save</button>
    <output id="result">Pending</output>
    <script>
      window.clicks = [];
      document.querySelector("button").onclick = e => {
        clicks.push(e.isTrusted);
        document.querySelector("output").textContent = "Saved";
      };
    </script>""")
    store = FingerprintStore(tmp_path / "fp.json", worker="")
    calls = []

    def damaged(*args, **kwargs):
        calls.append(True)
        if reason == "timeout":
            raise PlaywrightTimeoutError("private-error-detail")
        if reason == "read-error":
            raise RuntimeError("private-error-detail")
        return {"text": "private-error-detail"}

    with EvidenceWriter(tmp_path, worker="") as writer:
        ex = Actions(browser, writer, "case", store=store)
        ex.expect_visible(SAVE, "save")
        known = store.get("case", "save")
        assert known and known["id"] == "known"
        page.locator("button").evaluate("el=>el.id='changed'")
        with monkeypatch.context() as patch:
            patch.setattr(outcome_snapshot, "fingerprint", damaged)
            ex.click(SAVE, "save")
        assert calls == [True] and page.evaluate("clicks") == [True]
        assert store.get("case", "save") == known
        ex.expect_text(Target("css", "#result"), "Saved", claim_id="order", assertion_id="visible")
        ex.fingerprints = "once"
        ex.expect_visible(SAVE, "save")
        ex.fingerprints = "every-green"
        page.locator("button").evaluate("el=>el.remove()")
        ex.expect_hidden(SAVE)
    log = writer.path.read_text(encoding="utf-8")
    assert "private-error-detail" not in log
    rows = [json.loads(line) for line in log.splitlines()]
    ends = [row for row in rows if row["kind"] == "step.end"]
    assert [row.get("fingerprint_issue") for row in ends] == [None, reason, None, None, None]
    assert all(row["status"] == "ok" for row in ends)
    assert not ends[1].get("fingerprint") and "fingerprint_kept" not in ends[1]
    assert ends[1]["operation"]["dispatch"] == "returned"
    assert ends[3]["fingerprint_kept"] == "stored" and not ends[4].get("fingerprint")
    (check,) = [row for row in rows if row["kind"] == "assertion"]
    assert (check["claim_id"], check["assertion_id"], check["outcome"]) == (
        "order",
        "visible",
        "passed",
    )
    assert check["step"] == ends[2]["step"] and check["oracle_kind"] == "ui"


def test_rejected_testid_diagnostic_is_distinct_from_absence(browser, tmp_path, monkeypatch):
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser.native_page()
    page.goto("about:blank")
    page.set_content('<output data-testid="receipt">Saved</output>')
    target = Target("testid", "receipt")
    real = page.evaluate

    def redirect(expression, arg=None):
        answer = real(expression, arg)
        if expression == browser._DIRECT_FINGERPRINT:
            return dict(answer, testid="private-other-receipt")
        return answer

    with EvidenceWriter(tmp_path, worker="") as writer:
        ex = Actions(browser, writer, "case")
        with monkeypatch.context() as patch:
            patch.setattr(page, "evaluate", redirect)
            ex.expect_visible(target)
        page.locator("output").evaluate("el=>el.remove()")
        ex.expect_hidden(target)
    log = writer.path.read_text(encoding="utf-8")
    assert "private-other-receipt" not in log
    ends = [row for row in map(json.loads, log.splitlines()) if row["kind"] == "step.end"]
    assert [row.get("fingerprint_issue") for row in ends] == ["invalid", None]
    assert all(not row.get("fingerprint") for row in ends)
