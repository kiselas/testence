from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


def _corpus_runner():
    path = Path(__file__).parents[1] / "bench" / "corpus" / "run.py"
    spec = importlib.util.spec_from_file_location("testence_corpus_runner", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _paging_events(runner, status="failed"):
    events = []
    for claim, name in runner.CLAIMS.items():
        node = f"spec_collection.py::{name}"
        outcome = status if claim == "paging" else "passed"
        events.append(dict(kind="test.phase", test=node, phase="setup", status="passed"))
        if claim == "paging":
            events.extend(
                [
                    dict(
                        kind="step.start",
                        test=node,
                        step="s4",
                        intent="a row belonging to the second page is on screen",
                    ),
                    dict(
                        kind="step.end",
                        test=node,
                        step="s4",
                        status="fail",
                        error="AssertionError: target did not become visible: row",
                    ),
                ]
            )
        error = (
            "testence.dsl.steps.StepFailed: step failed: a row belonging to the second page is on screen"
            " (AssertionError: target did not become visible: row)"
            if claim == "paging"
            else ""
        )
        events.extend(
            [
                dict(kind="test.phase", test=node, phase="call", status=outcome, error=error),
                dict(kind="test.phase", test=node, phase="teardown", status="passed"),
                dict(kind="test.end", test=node, status=outcome),
            ]
        )
    return [*events, dict(kind="run.end", run_status="failed")]


@pytest.mark.parametrize("status", ["broken", "aborted", "skipped", "not_run", "invalid"])
def test_non_execution_is_never_a_caught_defect(status):
    runner = _corpus_runner()
    item = next(i for i in runner.ITEMS if i.defects == ["D-40"])
    result = runner.grade_events(item, _paging_events(runner, status), 1)
    checks = runner.evaluate(item, result)
    assert checks["observed"] == "incomplete" and not checks["outcome_ok"]
    assert checks["failed_claims"] == [] and not checks["right_reason"]


@pytest.mark.parametrize(
    "fault", ["setup", "teardown", "duplicate", "missing", "exit", "run", "early_end", "early_run"]
)
def test_invalid_ledger_cannot_be_a_hit(fault):
    runner = _corpus_runner()
    item = next(i for i in runner.ITEMS if i.defects == ["D-40"])
    events = _paging_events(runner)
    if fault in {"setup", "teardown"}:
        next(e for e in events if e.get("phase") == fault)["status"] = "failed"
    elif fault == "duplicate":
        events.insert(-1, events[-2])
    elif fault == "missing":
        del events[-2]
    elif fault == "run":
        events[-1]["run_status"] = "passed"
    elif fault == "early_end":
        events[-2], events[-3] = events[-3], events[-2]
    elif fault == "early_run":
        events[-1], events[-2] = events[-2], events[-1]
    result = runner.grade_events(item, events, 0 if fault == "exit" else 1)
    checks = runner.evaluate(item, result)
    assert checks["observed"] == "incomplete" and not checks["right_reason"]


def test_reason_requires_the_failing_action_and_error_in_the_right_test():
    runner = _corpus_runner()
    item = next(i for i in runner.ITEMS if i.defects == ["D-40"])
    events = _paging_events(runner)

    def score():
        return runner.evaluate(item, runner.grade_events(item, events, 1))

    assert score()["right_reason"]
    call = next(e for e in events if e.get("phase") == "call" and e["status"] == "failed")
    original = call["error"]
    call["error"] = "AssertionError: unrelated failure"
    assert not score()["right_reason"]
    call["error"] = original
    end = next(e for e in events if e["kind"] == "step.end")
    for key, value in [("step", "s3"), ("test", "other"), ("error", "Browser closed")]:
        previous = end[key]
        end[key] = value
        assert score()["observed"] == "red" and not score()["right_reason"]
        end[key] = previous
    next(e for e in events if e["kind"] == "step.start")["intent"] = "open the collection"
    assert not score()["right_reason"]
    record = dict(item=item.id, stratum=item.stratum, **score())
    assert not runner._accepted(record)
    assert runner.summarize([record])["detection_by_stratum"]["P"] == {"caught": 0, "total": 1}


def test_different_failed_claims_are_unstable_even_if_both_runs_are_red():
    runner = _corpus_runner()
    item = next(i for i in runner.ITEMS if i.defects == ["D-40"])
    checks = runner.evaluate(item, runner.grade_events(item, _paging_events(runner), 1))
    record = dict(item=item.id, stratum=item.stratum, **checks)
    other = {**record, "failed_claims": ["paging", "search"]}
    assert runner.summarize([record, other])["unstable"] == [item.id]


def test_healthy_control_requires_a_complete_successful_run():
    runner = _corpus_runner()
    healthy = next(item for item in runner.ITEMS if not item.expect_failure)

    checks = runner.evaluate(
        healthy,
        {
            "failed_claims": [],
            "heal_proposals": [],
            "claims_seen": len(runner.CLAIMS),
            "complete": True,
            "incomplete_reasons": [],
        },
    )

    assert checks["outcome_ok"] is True
    assert checks["observed"] == "green"


def test_empty_or_crashed_control_is_incomplete_instead_of_green():
    runner = _corpus_runner()
    healthy = next(item for item in runner.ITEMS if not item.expect_failure)

    checks = runner.evaluate(
        healthy,
        {
            "failed_claims": [],
            "heal_proposals": [],
            "claims_seen": 0,
            "complete": False,
            "incomplete_reasons": ["pytest exit code 2", "missing tests"],
        },
    )

    assert checks["outcome_ok"] is False
    assert checks["observed"] == "incomplete"
    assert checks["incomplete_reasons"]


@pytest.mark.parametrize("complete,exit_code", [(True, 0), (False, 1)])
def test_corpus_cli_exit_reflects_proof_completeness(tmp_path, monkeypatch, complete, exit_code):
    runner = _corpus_runner()
    healthy = next(item for item in runner.ITEMS if not item.expect_failure)
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(runner, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(runner.sys, "argv", ["run.py", "--only", healthy.id])
    monkeypatch.setattr(runner, "start_target", lambda port: None)
    monkeypatch.setattr(
        runner,
        "run_item",
        lambda *args: {
            "failed_claims": [],
            "heal_proposals": [],
            "claims_seen": len(runner.CLAIMS),
            "complete": complete,
            "incomplete_reasons": [] if complete else ["missing tests"],
            "run": "synthetic",
            "stdout_tail": "",
        },
    )
    assert runner.main() == exit_code


def test_collection_loading_waits_for_all_placeholders_and_rejects_persistent_ones(monkeypatch):
    from types import SimpleNamespace

    from testence.engine.playwright_cdp import PlaywrightCdpEngine

    path = Path(__file__).parents[1] / "bench/corpus/spec_collection.py"
    spec = importlib.util.spec_from_file_location("collection_spec", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # Well above the 100 ms the page takes: under a loaded parallel run a 500 ms
    # window missed the timer and failed the positive half.
    monkeypatch.setattr(module, "SETTLE_MS", 2_000)
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    rows = "<tr class=skeleton><td>Loading</td></tr>" * 10
    page = "data:text/html,<table><tbody>" + rows + "</tbody></table>"
    try:
        engine.start()
        engine.goto(
            page
            + "<script>setTimeout(()=>document.querySelector('tbody').replaceChildren(),100)</script>"
        )
        module.loaded(SimpleNamespace(engine=engine))
        engine.goto(page)
        with pytest.raises(AssertionError, match="placeholders did not disappear"):
            module.loaded(SimpleNamespace(engine=engine))
    finally:
        engine.stop()


def test_midword_rows_must_match_the_total_in_the_same_render(monkeypatch, tmp_path):
    from urllib.parse import quote

    from testence.dsl import Actions
    from testence.dsl.steps import StepFailed
    from testence.engine.playwright_cdp import PlaywrightCdpEngine
    from testence.evidence import EvidenceWriter

    path = Path(__file__).parents[1] / "bench/corpus/spec_collection.py"
    spec = importlib.util.spec_from_file_location("collection_spec", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    writer = EvidenceWriter(tmp_path / "events")
    rows = "".join(
        f"<tr data-key='{name}'><td>{name}</td></tr>"
        for name in ("umber-20", "ember-30", "ember-04", "umber-46")
    )

    def page(total, body, script=""):
        html = f"<strong data-testid='total'>{total}</strong><table><tbody>{body}</tbody></table>{script}"
        engine.goto("data:text/html," + quote(html))

    try:
        engine.start()
        ex = Actions(engine, writer, "synthetic")
        page(
            4,
            "<tr class=skeleton><td>loading</td></tr>",
            f'<script>setTimeout(()=>document.querySelector("tbody").innerHTML="{rows}",200)</script>',
        )
        module.expect_midword_rows(ex)
        monkeypatch.setattr(module, "SETTLE_MS", 300)
        for total, body in [
            (3, rows),
            (4, rows.replace("umber-46", "other")),
            (4, rows + "<tr class=skeleton></tr>"),
        ]:
            page(total, body)
            with pytest.raises(StepFailed, match="expected four rendered"):
                module.expect_midword_rows(ex)
    finally:
        writer.close()
        engine.stop()
