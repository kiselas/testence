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
