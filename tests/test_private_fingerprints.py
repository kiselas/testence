"""Private diagnostics must omit text before a Playwright reply reaches the DSL."""

import json
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Target, secondary_waits
from testence.engine._fingerprint import private_target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.timing import load
from testence.timing_waits import summarize_operations

FIELD = Target("css", "#note")
PRIVATE = "synthetic-private-choice"


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    # Guard the table selector in its isolated world. A post-read overwrite
    # of fingerprint.text alone must not be enough to pass this control.
    engine._FINGERPRINT_FN = """(el, ...args) => {
        const prior = Object.getOwnPropertyDescriptor(el, 'textContent');
        Object.defineProperty(el, 'textContent', {
            configurable: true, get() { throw new Error('table text read'); }
        });
        try { return (__ORIGINAL__)(el, ...args); }
        finally {
            if (prior) Object.defineProperty(el, 'textContent', prior);
            else delete el.textContent;
        }
    }""".replace("__ORIGINAL__", engine._FINGERPRINT_FN)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


def test_timing_records_one_fresh_read_after_button_replacement(browser, tmp_path, monkeypatch):
    page = browser.native_page()
    page.set_content("""<button id="before">Save</button><output>Pending</output>
        <script>
        window.clicks = 0;
        document.addEventListener("click", event => {
            if (!event.isTrusted) return;
            window.clicks++;
            const copy = event.target.cloneNode(true);
            copy.id = "after";
            event.target.replaceWith(copy);
            document.querySelector("output").textContent = "Saved";
        });
        </script>""")
    start = time.perf_counter_ns()
    read = browser.element_fingerprint
    observed = []

    def observe(target):
        begin = time.perf_counter_ns()
        snapshot = read(target)
        observed.append((time.perf_counter_ns() - begin) // 1000)
        return snapshot

    monkeypatch.setattr(browser, "element_fingerprint", observe)
    with EvidenceWriter(tmp_path, worker="") as writer:
        writer.emit("run.start")
        writer.emit("test.start", test="case")
        actions = Actions(browser, writer, "case")
        actions.click(Target("role", "button", name="Save"))
        actions.expect_text(Target("css", "output"), "Saved")
        writer.emit("test.end", test="case", status="passed")
        writer.emit("run.end", duration_ms=round((time.perf_counter_ns() - start) / 1e6, 1))
    assert page.evaluate("window.clicks") == 1
    events = map(json.loads, writer.path.read_text(encoding="utf-8").splitlines())
    click, check = [e for e in events if e["kind"] == "step.end"]
    assert click["fingerprint"]["id"] == "after"
    assert check["fingerprint"]["text"] == "Saved"
    assert len(observed) == 2
    for event, inner in zip((click, check), observed):
        assert inner <= event["fingerprint_read_us"] <= round(event["duration_ms"] * 1000) + 50
    summary = load(writer.run_dir, profile_limit=1)["fingerprint_reads"]
    assert summary["complete"] and summary["n"] == 2
    assert summary["by_method"]["click"]["ms"] == click["fingerprint_read_us"] / 1000


def test_table_checks_rendered_cells_without_serializing_full_table_text(browser):
    browser.native_page().set_content(
        '<table id="slots"><tr><td>synthetic-private-choice</td></tr></table>'
    )
    target = Target("css", "#slots")
    snapshot = browser.expect_table(target, [1], [[PRIVATE]], 1500)
    assert snapshot["id"] == "slots" and snapshot["text"] == ""
    with pytest.raises(AssertionError, match="missing=1"):
        browser.expect_table(target, [1], [[PRIVATE + "-different"]], 350)


@pytest.mark.parametrize("bound", [False, True])
def test_exact_value_rejects_a_prefix_without_exposing_either_value(
    browser, tmp_path, monkeypatch, bound
):
    browser.native_page().set_content(
        '<textarea id="note">synthetic-private-choice-extra</textarea>'
    )
    monkeypatch.setattr(browser, "timeout_ms", 350)
    start = len(browser.wait_ledger())
    with EvidenceWriter(tmp_path, worker="") as writer:
        ex = Actions(browser, writer, "case")
        with pytest.raises(StepFailed) as failure:
            if bound:
                ex.expect_value(FIELD, PRIVATE, claim_id="note", assertion_id="saved")
            else:
                ex.expect_value(FIELD, PRIVATE)
    assert isinstance(failure.value.__cause__, AssertionError)
    (entry,) = browser.wait_ledger()[start:]
    assert entry["op"] == "expect_value" and entry["ok"] is False
    assert PRIVATE not in json.dumps(entry)
    assert PRIVATE not in writer.path.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "target",
    [
        FIELD,
        Target("testid", "note"),
        Target("role", "textbox", name="Note"),
        Target("label", "Note"),
        Target("css", "section > textarea"),
        Target("css", "textarea", nth=0),
        Target("label", "Note", within=Target("css", "section")),
    ],
)
def test_private_reply_is_fresh_and_blank_before_dsl_masking(
    browser, tmp_path, monkeypatch, target
):
    page = browser.native_page()
    page.set_content("""<section><textarea id="note" data-testid="note" class="field"
        aria-label="Note">synthetic-private-initial</textarea></section>
        <script>
        window.edits=0;
        document.querySelector("textarea").oninput = e => {
            window.edits++;
            e.target.classList.add("updated");
        };
        </script>""")
    raw = browser.element_fingerprint
    replies = []

    def observe(address):
        result = raw(address)
        replies.append(result.copy())
        return result

    monkeypatch.setattr(browser, "element_fingerprint", observe)
    start = len(browser.wait_ledger())
    with EvidenceWriter(tmp_path, worker="") as writer:
        ex = Actions(browser, writer, "case")
        ex.fill(target, PRIVATE)
        ex.expect_value(target, PRIVATE)
        ex.expect_value(target, PRIVATE, claim_id="note", assertion_id="saved")
    assert page.locator("#note").input_value() == PRIVATE
    assert page.evaluate("window.edits") == 1
    assert private_target.get() is None
    ordinary = raw(target)
    assert ordinary["text"] == "synthetic-private-initial"
    assert ordinary["classes"] == ["field", "updated"]
    assert replies == [{**ordinary, "text": ""}] * 3
    assert "synthetic-private" not in writer.path.read_text(encoding="utf-8")
    assert PRIVATE not in json.dumps(browser.wait_ledger()[start:])


@pytest.mark.parametrize("route", ["direct", "position", "frame"])
def test_private_probe_never_reads_text_content_in_page_world(
    browser, tmp_path, monkeypatch, route
):
    page = browser.native_page()
    page.set_content("<iframe></iframe>" if route == "frame" else "<main></main>")
    doc = page
    if route == "frame":
        doc = page.frames[1]
        monkeypatch.setattr(browser, "_scope", page.frame_locator("iframe"))
    doc.set_content('<textarea id="note">initial</textarea>')
    doc.evaluate("""() => {
        window.reads=0;
        Object.defineProperty(document.getElementById("note"), "textContent", {
            get() { window.reads++; return "synthetic-private-probe"; }
        });
    }""")
    target = Target("css", "#note", nth=0) if route == "position" else FIELD
    with EvidenceWriter(tmp_path, worker="") as writer:
        ex = Actions(browser, writer, "case")
        private, reason = ex._fingerprint("note", target, private_field=True)
    assert reason == "" and private and private["id"] == "note" and private["text"] == ""
    assert doc.evaluate("window.reads") == 0
    assert browser.element_fingerprint(target)["text"] == "synthetic-private-probe"
    assert doc.evaluate("window.reads") == 1


@pytest.mark.parametrize("by_label", [False, True])
def test_selection_omits_option_text_and_keeps_real_change(
    browser, tmp_path, monkeypatch, by_label
):
    page = browser.native_page()
    page.set_content("""<select id="slot" aria-label="Slot" onchange="window.changes++">
        <option value="first">Initial</option>
        <option value="synthetic-private-choice">synthetic-private-label</option>
        </select><script>window.changes=0</script>""")
    target = Target("role", "combobox", name="Slot")
    replies = []
    read = browser.element_fingerprint

    def observe(address):
        result = read(address)
        replies.append(result.copy())
        return result

    monkeypatch.setattr(browser, "element_fingerprint", observe)
    start = len(browser.wait_ledger())
    with EvidenceWriter(tmp_path, worker="") as writer:
        ex = Actions(browser, writer, "case")
        if by_label:
            ex.select(target, label="synthetic-private-label")
        else:
            ex.select(target, PRIVATE)
    assert page.locator("#slot").input_value() == PRIVATE
    assert page.evaluate("window.changes") == 1
    ordinary = read(target)
    assert "synthetic-private-label" in ordinary["text"]
    assert replies == [{**ordinary, "text": ""}]
    waits = browser.wait_ledger()[start:]
    (entry,) = waits
    assert entry["op"] == ("select_label" if by_label else "select") and entry["ok"] is True
    assert "synthetic-private" not in json.dumps(waits)
    assert "synthetic-private" not in writer.path.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "result", [[PRIVATE], [], ["other"], [PRIVATE, "extra"], RuntimeError(PRIVATE)]
)
def test_select_value_counts_one_attempt_even_when_reply_is_wrong(monkeypatch, result):
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    select = Mock(side_effect=[result])
    monkeypatch.setattr(engine, "_locate", lambda _: SimpleNamespace(select_option=select))
    forwarded: list[dict[str, Any]] = []
    token = secondary_waits.active.set((engine, forwarded))
    try:
        if result == [PRIVATE]:
            engine.select(FIELD, PRIVATE)
        else:
            with pytest.raises(
                RuntimeError if isinstance(result, RuntimeError) else AssertionError
            ):
                engine.select(FIELD, PRIVATE)
    finally:
        secondary_waits.active.reset(token)
    select.assert_called_once_with(PRIVATE)
    (entry,) = engine.wait_ledger()
    assert entry["op"] == "select" and entry["ok"] is (result == [PRIVATE])
    assert forwarded == [
        {"op": "select", "detail": "secondary browser", "ms": entry["ms"], "ok": entry["ok"]}
    ]
    assert PRIVATE not in json.dumps([entry, forwarded])
    bucket = summarize_operations(forwarded)["select"]
    assert bucket["n"] == 1 and bucket["outcomes"] == {
        "ok" if entry["ok"] else "failed": {"n": 1, "ms": entry["ms"]}
    }


def test_legacy_value_failure_never_exports_the_expected_value_or_driver_preview(
    tmp_path, monkeypatch
):
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    check = Mock(side_effect=AssertionError("expected " + PRIVATE))
    preview = Mock(return_value=PRIVATE)
    monkeypatch.setattr(engine, "expect_value", check)
    monkeypatch.setattr(engine, "describe_matches", preview)
    with EvidenceWriter(tmp_path, worker="") as writer:
        ex = Actions(engine, writer, "case")
        with pytest.raises(StepFailed) as failure:
            ex.expect_value(FIELD, PRIVATE)
    check.assert_called_once_with(FIELD, PRIVATE)
    preview.assert_not_called()
    assert isinstance(failure.value.__cause__, AssertionError)
    text = writer.path.read_text(encoding="utf-8")
    assert PRIVATE not in text and "exact field value not confirmed" in text
    assert all("operation" not in json.loads(line) for line in text.splitlines())


def test_private_scope_is_restored_on_adapter_failure(tmp_path):
    def read(target):
        assert private_target.get() is target
        raise RuntimeError("interrupted")

    outer = Target("css", "#other")
    token = private_target.set(outer)
    try:
        with EvidenceWriter(tmp_path, worker="") as writer:
            ex = Actions(SimpleNamespace(element_fingerprint=read), writer, "case")
            with pytest.raises(RuntimeError, match="interrupted"):
                ex._fingerprint("note", FIELD, private_field=True)
        assert private_target.get() is outer
    finally:
        private_target.reset(token)
