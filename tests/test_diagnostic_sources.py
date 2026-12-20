"""Exact text and non-API discrepancies must survive the ledger and the HTML view."""

import json
from urllib.parse import quote

import pytest

from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.oracle import OracleFailed, verify
from testence.report import render_report


@pytest.fixture
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


def test_price_space_in_failed_step_and_ledger(browser, tmp_path, monkeypatch):
    html = '<meta charset="utf-8"><b>560&nbsp;₽</b><i>560&#8239;₽</i>'
    browser.goto("data:text/html," + quote(html))
    writer = EvidenceWriter(tmp_path, worker="")
    ex = Actions(browser, writer, "price")
    try:
        for tag, space in (("b", "\u00a0"), ("i", "\u202f")):
            target = Target("css", tag)
            ex.expect_text(target, f"560{space}₽")
            # Only the deliberate mismatch needs a short wait. Leave navigation
            # and the positive check on the normal engine budget.
            with monkeypatch.context() as mismatch, pytest.raises(StepFailed) as caught:
                mismatch.setattr(browser, "timeout_ms", 500)
                ex.expect_text(target, "560 ₽")
            error = str(caught.value)
            assert "showing '560 ₽'" in error
            assert f"innerText[3] U+{ord(space):04X}" in error
            assert "U+0020" in error
    finally:
        writer.close()
    ledger = (writer.run_dir / "run.jsonl").read_text(encoding="utf-8")
    assert "U+00A0" in ledger and "U+202F" in ledger


def test_custom_failure_retains_kind_without_claiming_an_api_read(tmp_path):
    writer = EvidenceWriter(tmp_path, worker="")
    try:
        with pytest.raises(OracleFailed) as caught:
            verify(
                writer,
                "focus",
                "focus after close",
                {"area": "menu"},
                {"area": "BODY"},
                oracle_kind="custom",
                claim_id="focus",
                assertion_id="focus.area",
            )
    finally:
        writer.close()
    assert "custom" in str(caught.value) and "API" not in str(caught.value)
    assert caught.value.diffs == [{"field": "area", "ui": "menu", "api": "BODY"}]
    rows = [
        json.loads(line)
        for line in (writer.run_dir / "run.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    (oracle,) = [e for e in rows if e["kind"] == "oracle"]
    (assertion,) = [e for e in rows if e["kind"] == "assertion"]
    assert oracle["oracle_kind"] == assertion["oracle_kind"] == "custom"
    assert not oracle["ok"] and assertion["outcome"] == "failed"


def test_html_shows_legacy_custom_and_inconclusive_results(browser, tmp_path):
    writer = EvidenceWriter(tmp_path, worker="")
    writer.emit("run.start")
    writer.emit("test.start", test="cart")
    verify(writer, "cart", "badge", {"count": 2}, {"count": 2}, oracle_kind="custom")
    writer.emit(
        "oracle",
        test="cart",
        name="legacy",
        ok=False,
        diff=[{"field": "area", "ui": "menu", "api": "BODY"}],
    )
    writer.emit(
        "oracle",
        test="cart",
        name="state",
        ok=False,
        observation={"outcome": "inconclusive", "reason": "<img id=unsafe> response unavailable"},
    )
    writer.emit("test.end", test="cart", status="failed", duration_ms=1.0)
    writer.emit("run.end", duration_ms=1.0, passed=0, failed=1)
    writer.close()
    path = render_report(writer.run_dir, tmp_path / "report.html")
    browser.goto(path.as_uri())
    page = browser._require_page()
    assert page.locator("details[open] .oracle-diff").first.is_visible()
    results = page.locator(".oracle-diff").all_inner_texts()
    assert "custom" in results[0] and "matched" in results[0]
    assert 'area: expected "menu", actual "BODY"' in results[1]
    assert "API" not in results[0] + results[1]
    assert "inconclusive" in results[2] and "response unavailable" in results[2]
    assert not page.locator("#unsafe").count()
