"""Only diagnostic payloads are under test. Selectors contain no private data."""

import json
import os
import subprocess
import sys

from testence.dsl import Actions
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore


def test_playwright_preview_does_not_repeat_diagnostic_payloads():
    code = """
from testence.engine import Target, outcome_snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine

engine = PlaywrightCdpEngine(headed=False, debug_port=0)
try:
    engine.start()
    page = engine.native_page()
    page.set_content('<textarea aria-label="Note">synthetic-private-note</textarea>'
                     '<p>synthetic-private-match</p>')
    fp = engine.element_fingerprint(Target('label', 'Note'))
    assert fp['text'] == 'synthetic-private-note'
    assert outcome_snapshot.describe(page, page.locator("p")) == (1, [("plain", "synthetic-private-match")])
finally:
    engine.stop()
"""
    probe = subprocess.run(
        [sys.executable, "-c", code],
        env={**os.environ, "DEBUG": "pw:api"},
        capture_output=True,
        timeout=45,
    )
    assert probe.returncode == 0
    assert probe.stderr.count(b"locator resolved to") >= 2
    assert b"synthetic-private-note" not in probe.stderr
    assert b"synthetic-private-match" not in probe.stderr


def test_fresh_diagnostics_after_form_events_do_not_publish_entered_text(tmp_path):
    browser = PlaywrightCdpEngine(headed=False, debug_port=0)
    store = FingerprintStore(tmp_path / "forms.json", worker="")
    try:
        browser.start()
        page = browser.native_page()
        page.set_content("""<textarea id="note" aria-label="Note">synthetic-private-initial</textarea>
            <div contenteditable role="textbox" aria-label="Memo" id="memo"></div>
            <select id="type" aria-label="Type">
                <option value="a">First</option><option value="b">synthetic-private-option</option>
            </select>
            <button id="submit">Save</button>
            <script>
            window.actions = [];
            for (const [id, event] of [['note','input'],['memo','input'],['type','change'],['submit','click']]) {
                document.getElementById(id).addEventListener(event, e => {
                    window.actions.push(id);
                    if (id === 'memo') e.target.id = 'fresh-memo';
                    else {
                        const next = e.target.cloneNode(true);
                        next.id = 'fresh-' + id;
                        if (id !== 'submit') next.value = e.target.value;
                        e.target.replaceWith(next);
                    }
                });
            }
            </script>""")
        with EvidenceWriter(tmp_path) as writer:
            actions = Actions(browser, writer, "case", store=store)
            actions.fill(Target("label", "Note"), "note value", "note")
            actions.fill(
                Target("role", "textbox", name="Memo"), "synthetic-private-entered", "memo"
            )
            actions.select(Target("role", "combobox", name="Type"), "b", "type")
            actions.click(Target("role", "button", name="Save"), "submit")
        assert page.evaluate("window.actions") == ["note", "memo", "type", "submit"]
        assert page.locator("#fresh-note").input_value() == "note value"
        assert page.locator("#fresh-memo").text_content() == "synthetic-private-entered"
        assert page.locator("#fresh-type").input_value() == "b"
        store.flush()
        ledger = writer.path.read_bytes()
        ends = [e for e in map(json.loads, ledger.splitlines()) if e["kind"] == "step.end"]
        assert len(ends) == 4
        for step, key in zip(ends, ("note", "memo", "type", "submit"), strict=True):
            assert step["status"] == "ok" and step["operation"]["dispatch"] == "returned"
            fp = step["fingerprint"]
            assert fp == store.get("case", key)
            assert fp["id"] == "fresh-" + key
            assert fp["text"] == ("Save" if key == "submit" else "")
        assert b"synthetic-private" not in ledger
        assert b"synthetic-private" not in (tmp_path / "forms.json").read_bytes()
    finally:
        browser.stop()
