"""Private diagnostics must follow the exact live locator without affecting the action."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace

import pytest
from playwright.sync_api import Error, Locator

from testence.dsl import Actions
from testence.engine import Target, outcome_snapshot, playwright_wait
from testence.engine._fingerprint import FingerprintFailure, private_target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

OWNER = Target("css", "form.panel")
TITLE = Target("label", 'Title "A"', within=OWNER)
CHOICE = Target("role", "combobox", name="Template", within=OWNER)
BOX = Target("role", "textbox", name='Title "A"', within=OWNER)
FIELDS = """<textarea id=title aria-label='Title "A"'>private-initial</textarea>
<select id=choice aria-label=Template><option>Initial</option>
<option value=chosen>private-option</option></select>"""


@pytest.fixture(scope="module")
def browser() -> Iterator[PlaywrightCdpEngine]:
    engine = PlaywrightCdpEngine(headed=False)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.fixture
def form(browser, monkeypatch):
    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = browser.native_page()
    page.goto("about:blank")
    page.set_content(
        f"<!doctype html><aside>{FIELDS.replace('id=', 'id=outside-')}</aside>"
        f"<form class=panel>{FIELDS}</form><article></article>"
    )
    return page


def private_read(browser, target):
    token = private_target.set(target)
    try:
        return browser.element_fingerprint(target)
    finally:
        private_target.reset(token)


def watch(monkeypatch):
    calls = []
    original = Locator.input_value

    def record(self, *args, **kwargs):
        raw = original(self, *args, **kwargs)
        calls.append((kwargs, raw))
        return raw

    monkeypatch.setattr(Locator, "input_value", record)
    return calls


def test_native_actions_and_private_diagnostics(browser, form, tmp_path, monkeypatch):
    calls = watch(monkeypatch)
    form.evaluate("""() => {
        window.events = [];
        document.querySelector("form").addEventListener("input", e => events.push(e.target.id));
    }""")
    with EvidenceWriter(tmp_path / "run") as writer:
        ex = Actions(browser, writer, "test_form.py::case")
        ex.fill(TITLE, "private-filled", "type a title")
        ex.select(CHOICE, label="private-option", intent="choose a template")
        rows = [json.loads(line) for line in writer.path.read_text(encoding="utf-8").splitlines()]
    assert form.evaluate("events") == ["title", "choice"]
    assert len(calls) == 2
    assert form.locator("#title").input_value() == "private-filled"
    assert form.locator("#choice").input_value() == "chosen"
    steps = [e for e in rows if e["kind"] == "step.end"]
    assert [s["status"] for s in steps] == ["ok", "ok"]
    assert [s["fingerprint"]["id"] for s in steps] == ["title", "choice"]
    diagnostics = [raw for options, raw in calls if options == {"timeout": 500}]
    assert len(diagnostics) == 2
    assert [json.loads(raw) for raw in diagnostics] == [s["fingerprint"] for s in steps]
    assert all("private-" not in raw and json.loads(raw)["text"] == "" for raw in diagnostics)


@pytest.mark.parametrize("target", [TITLE, BOX, CHOICE])
def test_native_order_open_shadow_replacement_then_absence(browser, form, monkeypatch, target):
    form.evaluate(
        """html => {
        const shadow = document.querySelector("article").attachShadow({mode:"open"});
        shadow.innerHTML = '<form class=panel>' + html + '</form>';
    }""",
        FIELDS.replace("id=", "id=shadow-"),
    )
    locator = browser._locate(target)
    assert locator.count() == 2
    with pytest.raises(Error, match="strict mode violation"):
        locator.click(timeout=1000)
    calls = watch(monkeypatch)
    for count in (2, 1, 0):
        reference = locator.evaluate_all(browser._PRIVATE_FIRST_FINGERPRINT) or {}
        assert bool(reference) == bool(count)
        if count:
            assert reference["id"].startswith("shadow-") == (count == 1)
        with monkeypatch.context() as patch:
            patch.setattr(
                Locator, "evaluate_all", lambda *a, **k: pytest.fail("unexpected second read")
            )
            assert private_read(browser, target) == reference
        assert calls[-1][0] == {"timeout": 500}
        assert "private-" not in calls[-1][1]
        if count:
            locator.first.evaluate("el => el.remove()")
    assert len(calls) == 3


@pytest.mark.parametrize(
    "change",
    [
        "target-nth",
        "scope-nth",
        "raw",
        "chain",
        "nested",
        "loose",
        "version",
        "trace",
        "public",
        "rewritten",
    ],
)
def test_other_paths_stay_native(browser, form, monkeypatch, change):
    target = TITLE
    if change == "target-nth":
        target = replace(TITLE, nth=0)
    elif change == "scope-nth":
        target = replace(TITLE, within=replace(OWNER, nth=0))
    elif change == "raw":
        target = replace(TITLE, within=Target("css", "css=form.panel"))
    elif change == "chain":
        target = replace(TITLE, within=Target("css", "body >> form.panel"))
    elif change == "nested":
        target = replace(TITLE, within=replace(OWNER, within=Target("css", "body")))
    elif change == "loose":
        target = replace(TITLE, exact=False)
    elif change == "version":
        monkeypatch.setattr(playwright_wait, "_driver_version", "unreviewed")
    elif change == "trace":
        monkeypatch.setattr(browser, "_tracing", True)
    elif change == "rewritten":
        monkeypatch.setattr(browser, "_locate", lambda _: form.locator("#outside-title"))
    monkeypatch.setattr(
        outcome_snapshot, "fingerprint", lambda *a, **k: pytest.fail("unexpected scan")
    )
    result = (
        browser.element_fingerprint(target) if change == "public" else private_read(browser, target)
    )
    assert result["id"] == ("outside-title" if change == "rewritten" else "title")
    assert result["text"] == ("private-initial" if change == "public" else "")


def test_replacement_is_read_after_the_action(browser, form, monkeypatch):
    form.locator("#title").evaluate("""field => field.addEventListener("input", () => {
        const next = field.cloneNode(true);
        next.id = "replacement";
        field.replaceWith(next);
    }, {once: true})""")
    browser.fill(TITLE, "private-replacement")
    assert form.locator("#title").count() == 0
    expected = browser._locate(TITLE).evaluate_all(browser._PRIVATE_FIRST_FINGERPRINT)
    calls = watch(monkeypatch)
    assert private_read(browser, TITLE) == expected
    assert expected["id"] == "replacement" and expected["text"] == ""
    assert len(calls) == 1


def test_same_selector_in_another_frame_is_ineligible(browser, form):
    form.evaluate("() => document.body.appendChild(document.createElement('iframe'))")
    other = form.frames[-1]
    original = browser._locate(TITLE)
    assert outcome_snapshot.private_field_scope(form, original, TITLE)
    foreign = other.locator("form.panel").get_by_label(TITLE.value, exact=True)
    assert not outcome_snapshot.private_field_scope(form, foreign, TITLE)


def test_failed_transport_never_replays(browser, form, monkeypatch):
    calls = []

    def interrupted(*args, **kwargs):
        calls.append(kwargs)
        raise RuntimeError("interrupted")

    monkeypatch.setattr(Locator, "input_value", interrupted)
    monkeypatch.setattr(Locator, "evaluate_all", lambda *a, **k: pytest.fail("replayed"))
    assert isinstance(private_read(browser, TITLE), FingerprintFailure)
    assert calls == [{"timeout": 500}]
