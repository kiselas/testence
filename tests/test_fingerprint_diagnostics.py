"""An unavailable post-step diagnostic must never turn a completed action into a retry."""

from __future__ import annotations

import json
from unittest.mock import Mock

import pytest

from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Target, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore

SAVE = Target("testid", "save")
PRIVATE = "synthetic-private-diagnostic"
VALID = {
    "tag": "button",
    "text": "Save",
    "id": None,
    "testid": "save",
    "classes": [],
    "role": "button",
    "ariaLabel": None,
}


def ends(writer):
    raw = writer.path.read_text(encoding="utf-8")
    assert PRIVATE not in raw
    return [event for event in map(json.loads, raw.splitlines()) if event["kind"] == "step.end"]


@pytest.mark.parametrize("route", ["direct", "isolated", "fallback"])
@pytest.mark.parametrize(
    ("response", "status"),
    [
        (None, "empty"),
        ({"text": PRIVATE}, "invalid"),
        (RuntimeError(PRIVATE), "error"),
    ],
)
def test_browser_result_survives_as_safe_status(tmp_path, monkeypatch, route, response, status):
    browser = PlaywrightCdpEngine(headed=False)
    browser._scope = browser._page = page = Mock()
    locator = Mock()
    monkeypatch.setattr(browser, "_locate", lambda target: locator)
    monkeypatch.setattr(playwright_cdp, "is_default_test_id", lambda *args: True)
    read = Mock(side_effect=[response])
    page.evaluate = read
    locator.evaluate_all = read
    monkeypatch.setattr(playwright_cdp.outcome_snapshot, "fingerprint", read)
    target = SAVE
    if route == "isolated":
        target = Target("role", "button", name="Save")
    if route == "fallback":
        browser._tracing = True
    click = Mock()
    monkeypatch.setattr(browser, "click", click)
    store = FingerprintStore(tmp_path / "store.json")
    store.record("case", "save", target.describe(), VALID)
    with EvidenceWriter(tmp_path) as writer:
        actions = Actions(browser, writer, "case", store=store)
        actions.click(target, "save")
        assert actions.last_failure is None
    click.assert_called_once()
    read.assert_called_once()
    assert store.get("case", "save") == VALID
    (step,) = ends(writer)
    assert step["status"] == "ok" and step["operation"]["dispatch"] == "returned"
    assert step["fingerprint_status"] == status
    assert not step.get("fingerprint") and "fingerprint_kept" not in step


def test_wrong_test_id_is_invalid_even_for_a_well_formed_payload(tmp_path, monkeypatch):
    browser = PlaywrightCdpEngine(headed=False)
    browser._scope = browser._page = page = Mock()
    page.evaluate.return_value = dict(VALID, testid=PRIVATE)
    monkeypatch.setattr(browser, "_locate", lambda target: Mock())
    monkeypatch.setattr(playwright_cdp, "is_default_test_id", lambda *args: True)
    with EvidenceWriter(tmp_path) as writer:
        with Actions(browser, writer, "case").step("save", SAVE):
            pass
    page.evaluate.assert_called_once()
    (step,) = ends(writer)
    assert step["fingerprint_status"] == "invalid" and not step.get("fingerprint")


@pytest.mark.parametrize(
    ("result", "status"),
    [({}, "empty"), (None, "empty"), (PRIVATE, "invalid")],
)
def test_adapter_failure_does_not_consume_once_or_leak_into_later_steps(tmp_path, result, status):
    adapter = Mock(spec=["click", "element_fingerprint"])
    adapter.element_fingerprint.side_effect = [result, {"tag": "button"}]
    store = FingerprintStore(tmp_path / "store.json")
    with EvidenceWriter(tmp_path) as writer:
        actions = Actions(adapter, writer, "case", store=store, fingerprints="once")
        actions.click(SAVE, "save")
        assert not store.holds("case", "save", SAVE.describe())
        actions.click(SAVE, "save")
        actions.click(SAVE, "save")
        with actions.step("no target"):
            pass
    first, second, third, fourth = ends(writer)
    assert adapter.click.call_count == 3 and adapter.element_fingerprint.call_count == 2
    assert first["fingerprint_status"] == status and not first.get("fingerprint")
    assert second["fingerprint"] == store.get("case", "save") == {"tag": "button"}
    assert third["fingerprint_kept"] == "stored" and not third.get("fingerprint")
    for step in (second, third, fourth):
        assert "fingerprint_status" not in step


def test_adapter_exception_still_reaches_the_caller(tmp_path):
    adapter = Mock(spec=["click", "element_fingerprint"])
    adapter.element_fingerprint.side_effect = ValueError(PRIVATE)
    with EvidenceWriter(tmp_path) as writer:
        with pytest.raises(ValueError, match=PRIVATE):
            Actions(adapter, writer, "case").click(SAVE, "save")
    adapter.click.assert_called_once()
    adapter.element_fingerprint.assert_called_once()
    assert not ends(writer)


def test_private_value_selection_and_table_snapshot_keep_text_out_of_evidence(tmp_path):
    adapter = Mock(spec=["select", "expect_visible_value", "element_fingerprint"])
    adapter.element_fingerprint.return_value = {"tag": "select", "text": PRIVATE}
    store = FingerprintStore(tmp_path / "store.json")
    with EvidenceWriter(tmp_path) as writer:
        actions = Actions(adapter, writer, "case", store=store)
        actions.select(SAVE, PRIVATE, "select")
        actions.expect_value(SAVE, PRIVATE, "check", claim_id="field", assertion_id="a.field")
        operation = actions._operation("expect_table")
        operation.snapshot = {"tag": "table", "text": PRIVATE}
        with actions.step("table", SAVE, _operation=operation):
            pass
    assert adapter.element_fingerprint.call_count == 2
    steps = ends(writer)
    assert len(steps) == 3 and steps[-1]["fingerprint"]["tag"] == "table"
    for intent, step in zip(("select", "check", "table"), steps):
        assert "fingerprint_status" not in step
        assert step["fingerprint"] == store.get("case", intent)
        assert step["fingerprint"]["text"] == ""


def test_failed_action_stays_failed_without_diagnostic_read(tmp_path):
    adapter = Mock(spec=["click", "element_fingerprint"])
    adapter.click.side_effect = RuntimeError("unavailable")
    with EvidenceWriter(tmp_path) as writer:
        with pytest.raises(StepFailed):
            Actions(adapter, writer, "case").click(SAVE, "save")
    adapter.click.assert_called_once()
    adapter.element_fingerprint.assert_not_called()
    (step,) = ends(writer)
    assert step["status"] == "fail" and "fingerprint_status" not in step


def test_live_click_removal_and_failed_read_do_not_retry(tmp_path, monkeypatch):
    browser = PlaywrightCdpEngine(headed=False)
    try:
        browser.start()
        page = browser._require_page()
        page.set_content("""<button data-testid="save" onclick="++window.calls">Save</button>
            <script>window.calls = 0</script>""")
        with EvidenceWriter(tmp_path) as writer:
            actions = Actions(browser, writer, "case")
            with monkeypatch.context() as patch:
                read = Mock(side_effect=RuntimeError(PRIVATE))
                patch.setattr(page, "evaluate", read)
                patch.setattr(playwright_cdp.Locator, "evaluate_all", read)
                actions.click(SAVE)
                read.assert_called_once()
            assert page.evaluate("window.calls") == 1
            page.locator("button").evaluate(
                "el => el.onclick = () => { ++window.calls; el.remove() }"
            )
            actions.click(SAVE)
            assert page.evaluate("window.calls") == 2
            actions.expect_hidden(SAVE)
        steps = ends(writer)
        assert [step["fingerprint_status"] for step in steps] == ["error", "empty", "empty"]
        assert all(step["status"] == "ok" and not step.get("fingerprint") for step in steps)
    finally:
        browser.stop()
