"""An older event's free-form name may spell a structured attempt key."""

from xml.etree import ElementTree

from playwright.sync_api import sync_playwright

from testence import metrics
from testence.controls import iter_proof_attempts
from testence.export import LoadedRun, export_run
from testence.report import html
from tests.test_reconcile_variants import NAME, attempt, case, collection, project


def mixed(success=True):
    a = case("a")
    name = "shop|save|a|attempt-gw0-1"
    first, last = attempt(a, "gw0", 1)
    first.update(code="current", test_digest="new", assertions=[dict(claim_id="save", id="stored")])
    final_status = "passed" if success else "failed"
    last.update(status=final_status, duration_ms=4)
    other = dict(worker="direct", test=name, nodeid=name)
    rows = [first]
    if success:
        rows.extend(
            [
                dict(
                    other,
                    kind="test.start",
                    code="other",
                    test_digest="old",
                    assertions=[dict(claim_id="prior", id="prior-check")],
                ),
                dict(
                    other,
                    kind="assertion",
                    claim_id="prior",
                    assertion_id="prior-check",
                    outcome="failed",
                ),
            ]
        )
    rows.append(last)
    if success:
        rows.append(dict(other, kind="test.end", status="failed", duration_ms=7))
    return project(collection(a), *rows)


def test_control_never_attributes_a_legacy_failure_to_the_other_case():
    current, old = iter_proof_attempts(LoadedRun.from_events(mixed()))
    assert (current.nodeid, current.test_digest, current.required_ids) == (
        NAME,
        "new",
        {"save": {"stored"}},
    )
    assert not current.failed_ids
    assert old.test_digest == "old" and old.failed_ids == {"prior": {"prior-check"}}


def test_metrics_compare_the_original_test_code_when_old_names_overlap(monkeypatch, tmp_path):
    pair = [mixed(), mixed(False)]
    monkeypatch.setattr(metrics, "load_run", lambda directory: pair[int(directory.name)])
    summary = metrics.aggregate([tmp_path / "0", tmp_path / "1"])
    assert summary["flaky_tests"] == ["shop/save/a"]
    assert summary["interaction_flake_rate"] == 0.5


def test_reports_display_both_cases_and_keep_the_old_failure(tmp_path, monkeypatch):
    events = mixed()
    monkeypatch.setattr(html, "load_run", lambda _: events)
    monkeypatch.setattr(metrics, "load_run", lambda _: events)
    out = tmp_path / "junit"
    export_run(tmp_path, "junit", out, attachments="none")
    suites = ElementTree.parse(out / "junit.xml")
    assert len(suites.findall(".//testcase")) == 2
    assert len(suites.findall(".//failure")) == 1
    page_path = html.render_report(tmp_path, tmp_path / "report.html")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(page_path.as_uri())
            assert page.locator("#tests .test summary .chip:first-child").all_text_contents() == [
                "PASSED",
                "FAILED",
            ]
            assert page.locator("#tests .test summary .tname").all_text_contents() == [
                NAME,
                "shop|save|a|attempt-gw0-1",
            ]
        finally:
            browser.close()
