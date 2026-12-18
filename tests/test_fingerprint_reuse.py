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
        expected = {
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
