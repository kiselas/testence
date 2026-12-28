"""Visible diagnostics on the offline report, including combined warnings."""

from typing import Any

import pytest
from playwright.sync_api import sync_playwright

from testence.evidence import EvidenceWriter
from testence.metrics import load_run
from testence.report import html


@pytest.fixture(scope="module")
def chromium():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def report_page(chromium):
    context = chromium.new_context()
    try:
        yield context.new_page()
    finally:
        context.close()


@pytest.mark.parametrize("moved", [False, True])
@pytest.mark.parametrize("incomplete", [False, True])
def test_target_and_integrity_warnings_are_independent(report_page, tmp_path, moved, incomplete):
    with EvidenceWriter(tmp_path, worker="") as writer:
        writer.emit("run.start")
        writer.emit("target.info", phase="start", fields={"build": "first"})
        writer.emit("test.start", test="open-menu")
        writer.emit("test.end", test="open-menu", status="passed", duration_ms=18.0)
        writer.emit(
            "target.info",
            phase="end",
            changed=moved,
            fields={"build": "second" if moved else "first"},
        )
        if not incomplete:
            writer.emit("run.end", passed=1, failed=0, duration_ms=30.0)
    events = load_run(writer.run_dir)
    (end,) = [e for e in events if e["kind"] == "run.end"]
    assert (end["run_status"] == "incomplete") is incomplete
    path = html.render_report(writer.run_dir, tmp_path / "report.html")
    report_page.goto(path.as_uri())
    assert "build=first" in report_page.locator("#fingerprint").inner_text()
    assert report_page.locator("#tests .test summary").is_visible()
    assert report_page.locator("#summary .stat b").last.inner_text() == (
        "—" if incomplete else "0.0 s"
    )
    integrity = report_page.locator("#integrity")
    target = report_page.locator("#target-change")
    assert integrity.count() == target.count() == 1
    assert integrity.is_visible() is incomplete
    assert target.is_visible() is moved
    if incomplete:
        assert "INCOMPLETE RUN" in integrity.inner_text()
        assert "run_not_complete" in integrity.inner_text()
    if moved:
        assert "TARGET CHANGED DURING THE RUN" in target.inner_text()
        assert "build=second" in target.inner_text()


@pytest.mark.parametrize("duration,estimate", [(12.5, 7), ("<em>unknown</em>", "<b>missing</b>")])
def test_step_time_and_pack_estimates_display_as_plain_text(
    report_page, tmp_path, duration, estimate
):
    # Exercise the report input directly, including an older ledger's text fields.
    events = [
        dict(kind="run.start", run_id="report"),
        dict(kind="test.start", test="menu"),
        dict(kind="step.start", test="menu", step="s1", intent="open"),
        dict(kind="step.end", test="menu", step="s1", duration_ms=duration, status="fail"),
        dict(kind="pack", test="menu", dir="pack", sections_est_tokens={"aria": estimate}),
        dict(kind="test.end", test="menu", duration_ms=20, status="failed", assurance="violated"),
        dict(kind="run.end", run_status="failed", passed=0, failed=1, duration_ms=30),
    ]
    path = html._render_reconciled(events, tmp_path, tmp_path / "report.html")
    report_page.goto(path.as_uri())
    details = report_page.locator("#tests details[open]")
    assert details.locator("td.ms").inner_text() == f"{duration} ms"
    assert f"aria ~{estimate} tok" in details.locator(".pack").inner_text()
    assert details.locator("td.ms em").count() == 0
    assert details.locator(".pack b").all_text_contents() == ["Evidence pack:"]


@pytest.mark.parametrize("final_status", ["passed", "failed"])
def test_report_counts_variants_once_and_shows_all_attempts(report_page, tmp_path, final_status):
    rows: list[dict[str, Any]] = [dict(kind="run.start", run_id="report")]
    for variant, attempt, status, repeated in (
        ("a", "first", "failed", True),
        ("b", "first", "passed", False),
        ("a", "second", final_status, False),
    ):
        base: dict[str, Any] = dict(
            test="cart", project_id="store", case_id="cart", variant_id=variant, attempt_id=attempt
        )
        rows.append(dict(base, kind="test.start"))
        rows.append(
            dict(
                base,
                kind="test.end",
                status=status,
                rerun=repeated,
                duration_ms=30,
                assurance="violated" if status == "failed" else "verified",
            )
        )
    failures = int(final_status == "failed")
    rows.append(
        dict(
            kind="run.end",
            passed=2 - failures,
            failed=failures,
            broken=0,
            skipped=0,
            aborted=0,
            not_run=0,
            reruns=1,
            duration_ms=1800,
        )
    )
    path = html._render_reconciled(rows, tmp_path, tmp_path / "attempts.html")
    report_page.goto(path.as_uri())
    stats = dict(
        zip(
            report_page.locator("#summary .stat span").all_text_contents(),
            report_page.locator("#summary .stat b").all_text_contents(),
            strict=True,
        )
    )
    assert stats["tests"] == "2" and stats["attempts"] == "3" and stats["reruns"] == "1"
    assert stats["passed"] == str(2 - failures) and stats["failed"] == str(failures)
    assert stats["duration"] == "1.8 s"
    cards = report_page.locator("#tests details")
    assert cards.count() == 3
    assert cards.first.locator("summary .chip").all_text_contents() == [
        "FAILED",
        "RERUN",
        "VIOLATED",
    ]
    assert "RERUN" not in cards.last.locator("summary").inner_text()
    assert cards.last.locator("summary .chip").first.inner_text() == final_status.upper()


@pytest.mark.parametrize("field", ["project_id", "case_id", "variant_id", "attempt_id"])
def test_worker_reuse_keeps_interleaved_evidence_separate(report_page, tmp_path, field):
    left: dict[str, Any] = dict(
        test="menu", project_id="shop", case_id="open", variant_id="a", attempt_id="first"
    )
    right = {**left, field: "other"}
    events = [
        dict(left, kind="test.start", worker="w1", nodeid="first card"),
        dict(right, kind="test.start", worker="w2", nodeid="second card"),
        dict(left, kind="step.start", worker="w1", step="s1", intent="left step"),
        dict(right, kind="step.start", worker="w1", step="s1", intent="right step"),
        dict(left, kind="step.end", worker="w2", step="s1", status="ok", duration_ms=12),
        dict(right, kind="step.end", worker="w1", step="s1", status="fail", duration_ms=30),
        dict(left, kind="oracle", worker="w2", name="stored value", ok=True),
        dict(right, kind="oracle", worker="w1", name="updated value", ok=False),
        dict(left, kind="test.end", worker="w1", status="passed"),
        dict(right, kind="test.end", worker="w2", status="failed"),
    ]
    path = html._render_reconciled(events, tmp_path, tmp_path / "interleaved.html")
    report_page.goto(path.as_uri())
    cards = report_page.locator("#tests details")
    assert cards.locator(".tname").all_text_contents() == ["first card", "second card"]
    assert cards.first.get_attribute("open") is None
    assert cards.last.locator("td.ms").is_visible()
    assert cards.last.locator("td.ms").inner_text() == "30 ms"
    assert cards.last.locator("td:first-child").all_inner_texts() == [
        "right step",
        "oracle: updated value",
    ]
    # The complete evidence stays in the document even before opening the card.
    assert cards.first.locator("td:first-child").all_text_contents() == [
        "left step",
        "oracle: stored value",
    ]
    cards.first.locator("summary").press("Enter")
    assert cards.first.locator("td.ms").is_visible()
    assert cards.first.locator("td.ms").inner_text() == "12 ms"
    assert cards.first.locator(".oracle-diff").inner_text() == "matched"
    report_page.emulate_media(media="print")
    assert cards.locator("td.ms").all_text_contents() == ["12 ms", "30 ms"]


def test_legacy_report_keeps_first_records_and_step_end_order(report_page, tmp_path):
    events: list[dict[str, Any]] = [
        dict(kind="test.start", test="one", nodeid="first name"),
        dict(kind="step.start", test="one", step="s1", intent="old intent"),
        dict(kind="step.start", test="two", step="s1", intent="unrelated"),
        dict(kind="step.start", test="one", step="s1", intent="last intent"),
        dict(kind="step.end", test="one", step="s2", status="fail", duration_ms=5),
        dict(kind="step.end", test="one", step="s1", status="ok", duration_ms=7),
        dict(kind="oracle", test="one", name="first", plan={"id": "original"}, ok=False),
        dict(kind="oracle", test="one", name="second", plan={"id": "later"}, ok=True),
        dict(kind="pack", test="one", dir="first-pack"),
        dict(kind="pack", test="one", dir="other-pack"),
        dict(kind="test.end", test="one", status="failed"),
        dict(kind="test.end", test="one", status="passed"),
    ]
    path = html._render_reconciled(events, tmp_path, tmp_path / "legacy.html")
    report_page.goto(path.as_uri())
    cards = report_page.locator("#tests details")
    assert cards.locator(".tname").all_inner_texts() == ["first name", "two"]
    assert cards.first.locator("summary .chip").first.inner_text() == "FAILED"
    assert cards.first.locator(".trace code").inner_text() == "original"
    assert cards.first.locator(".pack code").inner_text() == "first-pack"
    assert cards.first.locator("td:first-child").all_text_contents() == [
        "",
        "last intent",
        "oracle: first",
        "oracle: second",
    ]
    assert cards.first.locator("td.ms").all_inner_texts() == ["5 ms", "7 ms"]
    assert cards.last.locator("td").count() == 0
