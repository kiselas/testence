"""A form with the right initial value still needs the reviewed selection."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from testence.ci import QUALITY_FAILURE_EXIT, evaluate_ci
from testence.contracts import DocumentError, PlanSpec, load_plan, validate_document
from testence.contracts._validation import ContractError
from testence.debug import debug
from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors, ui_plan_errors_batch

SLOT = Target("css", ".slot")


def selection_plan():
    field = SLOT.describe()
    return {
        "schema": "testence/planspec/2",
        "project_id": "audit",
        "id": "booking",
        "title": "Choose a time",
        "scenarios": [{"id": "time", "title": "Time", "claims": ["slot"]}],
        "claims": [dict(id="slot", statement="Select the preferred time", oracles=["ui"])],
        "assertions": [
            dict(id=k, claim_id="slot", oracle="ui", expected=v)
            for k, v in (("ready", "noon"), ("selected", "noon"), ("later", "evening"))
        ],
        "x-testence-ui": {
            "ready": dict(check="expect_value", target=field),
            "selected": dict(
                check="expect_value",
                target=field,
                context_from="ready",
                actions_after="ready",
                actions=[dict(method="select", by="label", target=field)],
            ),
            "later": dict(
                check="expect_value",
                target=field,
                transition_from="selected",
                actions=[dict(method="select", by="value", target=field)],
            ),
        },
    }


@pytest.mark.parametrize("by", [None, "", " label ", "option", 1, [], {}])
def test_select_requires_known_mode(by):
    doc = selection_plan()
    action = doc["x-testence-ui"]["selected"]["actions"][0]
    if by is None:
        del action["by"]
    else:
        action["by"] = by
    with pytest.raises(ContractError, match="select requires by"):
        PlanSpec.from_dict(doc)


@pytest.mark.parametrize("method", ["click", "fill"])
def test_mode_cannot_turn_other_actions_into_selections(method):
    doc = selection_plan()
    doc["x-testence-ui"]["selected"]["actions"][0]["method"] = method
    with pytest.raises(ContractError):
        PlanSpec.from_dict(doc)


@pytest.fixture(scope="module")
def selection(tmp_path_factory):
    root = tmp_path_factory.mktemp("select-policy")
    (root / "testence.json").write_text(
        json.dumps({"project_id": "audit", "base_url": "http://127.0.0.1:1"})
    )
    plan = root / "plan.json"
    plan.write_text(json.dumps(selection_plan()))
    (root / "test_booking.py").write_text("""import pytest
from testence.engine import Target

@pytest.mark.testence(plan="plan.json",case_id="time",claims=["slot"])
def test_time(ex):
    ex.record_browser_context()
    ex.goto("data:text/html,<select class='slot'><option value='noon'>Lunch</option><option value='evening'>Dinner</option></select>")
    target=Target("css",".slot")
    ex.select(target,label="Lunch")
    ex.expect_value(target,"noon",assertion_id="ready",claim_id="slot")
    ex.select(target,"noon")
    ex.select(target,label="Lunch")
    ex.expect_value(target,"noon",assertion_id="selected",claim_id="slot")
    ex.select(target,"evening")
    ex.expect_value(target,"evening",assertion_id="later",claim_id="slot")
""")
    result = debug(root, "test_booking.py::test_time")
    assert result["exit_code"] == 0, result["output_tail"]
    return plan, result


def test_evidence_schema_requires_select_mode_only_on_selections(selection):
    _, result = selection
    events = load_run(Path(result["run_dir"]))
    edges = [e for e in events if e.get("operation", {}).get("method") == "select"]
    assert len(edges) == 8
    assert {e["operation"]["by"] for e in edges} == {"label", "value"}
    for event in edges:
        validate_document(event, "evidence.schema.json")
        op = event["operation"]
        for invalid in (
            {k: v for k, v in op.items() if k != "by"},
            {**op, "by": "index"},
            {**op, "by": True},
            {**op, "method": "click"},
            {**op, "together": "row"},
            {**op, "label": "unreviewed"},
        ):
            with pytest.raises(DocumentError):
                validate_document({**event, "operation": invalid}, "evidence.schema.json")


@pytest.fixture(scope="module")
def missing_transition(selection):
    path, _ = selection
    source = (path.parent / "test_booking.py").read_text()
    # Leave the successful earlier selections intact. There is no action in
    # the final transition and the value is still noon when evening is checked.
    missing = source.replace('    ex.select(target,"evening")', "    ex.engine.timeout_ms=500")
    assert missing != source
    (path.parent / "test_no_transition.py").write_text(missing)
    result = debug(path.parent, "test_no_transition.py::test_time")
    assert result["exit_code"] == 1, result["output_tail"]
    return path, result


def test_failed_ui_still_reports_the_missing_action_in_quality(missing_transition):
    path, result = missing_transition
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    assert not run.integrity_errors
    plan = load_plan(path)
    errors = ui_plan_errors(run, plan)
    assert len(errors) == 2
    assert errors[0].endswith("later: missing approved ui proof")
    assert errors[1].endswith(
        "later: transition: missing ordered UI action select after selected and before check"
    )
    assert ui_plan_errors_batch(run, [plan, plan]) == [errors, errors]
    receipt = evaluate_ci(
        run_dir=result["run_dir"], run_id=result["run_id"], test_exit=1, ui_plan=path
    )
    assert receipt["final_exit"] == 1
    assert receipt["quality"]["exit_code"] == QUALITY_FAILURE_EXIT
    assert all(message in receipt["quality"]["errors"] for message in errors)


def result_edges(run, key):
    (check,) = [e for e in run.events if e["kind"] == "assertion" and e["assertion_id"] == key]
    first, last = [
        e
        for e in run.events
        if e["kind"] in {"step.start", "step.end"} and e["step"] == check["step"]
    ]
    return first, check, last


def failed_selection(selection):
    path, result = selection
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    _, check, end = result_edges(run, "selected")
    check.update(outcome="failed", actual={"error": "private wrong selection"})
    end["status"] = "fail"
    end["operation"]["dispatch"] = "raised"
    return run, load_plan(path)


def test_diagnostics_link_one_failed_selection_to_the_later_success(selection):
    run, plan = failed_selection(selection)
    earlier = result_edges(run, "selected")[1]
    later = result_edges(run, "later")[1]
    assert later["outcome"] == "passed"
    ordinary = ui_plan_errors(run, plan)
    reports = []
    assert ui_plan_errors_batch(run, [plan, plan], diagnostics=reports) == [ordinary, ordinary]
    assert len(ordinary) == 2 and len(reports) == 2
    assert reports[0] == reports[1] and reports[0] is not reports[1]
    assert reports[0]["counts"] == dict(
        recorded_failure=1, prerequisite=1, missing_action=0, other=0
    )
    assert reports[0]["findings"] == [
        dict(
            kind="recorded_failure",
            assertion_id="selected",
            step=earlier["step"],
            error_number=1,
            first_in_attempt=True,
        ),
        dict(
            kind="prerequisite",
            assertion_id="later",
            step=later["step"],
            error_number=2,
            requires="selected",
            prior_outcome="failed",
            requires_error_number=1,
        ),
    ]
    assert "private" not in json.dumps(reports)
    assert later["outcome"] == "passed"


@pytest.mark.parametrize(
    "fault",
    [
        "later_in_time",
        "missing",
        "private_target",
        "foreign_attempt",
        "wrong_claim",
        "duplicate",
        "interrupted",
        "different_engine",
        "contradiction",
        "report_identity",
    ],
)
def test_diagnostics_do_not_invent_a_failed_prerequisite(selection, fault):
    run, plan = failed_selection(selection)
    begin, check, end = result_edges(run, "selected")
    if fault == "later_in_time":
        last = result_edges(run, "later")[-1]
        left = run.events.index(begin)
        right = run.events.index(end) + 1
        block = run.events[left:right]
        del run.events[left:right]
        after = run.events.index(last) + 1
        run.events[after:after] = block
    elif fault == "missing":
        run.events.remove(check)
    elif fault == "private_target":
        check["expected"]["target"] = begin["target"] = "private-selector"
    elif fault == "foreign_attempt":
        for edge in (begin, check, end):
            edge["variant_id"] = "private-variant"
    elif fault == "wrong_claim":
        check["claim_id"] = "private-claim"
    elif fault == "duplicate":
        run.events.insert(run.events.index(check), dict(check))
    elif fault == "interrupted":
        run.events.insert(run.events.index(check), dict(check, kind="api.request", method="POST"))
    elif fault == "different_engine":
        for edge in (begin, end):
            edge["operation"]["engine_type"] = "private-engine"
    elif fault == "contradiction":
        check["actual"] = {"target": begin["target"], "matched": True, "visible": True}
    else:
        run.tests[0].variant_id = "private-variant"
    reports = []
    (errors,) = ui_plan_errors_batch(run, [plan], diagnostics=reports)
    report = reports[0]
    assert errors == ui_plan_errors(run, plan) and errors
    assert sum(report["counts"].values()) == len(errors)
    assert all(
        "requires_error_number" not in row and "prior_outcome" not in row
        for row in report["findings"]
    )
    assert "private" not in json.dumps(report)


@pytest.mark.parametrize("reverse", [False, True])
def test_diagnostics_first_failure_uses_event_order(selection, reverse):
    run, plan = failed_selection(selection)
    start, check, end = result_edges(run, "later")
    check.update(outcome="failed", actual={"error": "private wrong selection"})
    end["status"] = "fail"
    end["operation"]["dispatch"] = "raised"
    if reverse:
        before = result_edges(run, "selected")[0]
        left = run.events.index(start)
        right = run.events.index(end) + 1
        block = run.events[left:right]
        del run.events[left:right]
        where = run.events.index(before)
        run.events[where:where] = block
    reports = []
    ui_plan_errors_batch(run, [plan], diagnostics=reports)
    failures = [r for r in reports[0]["findings"] if r["kind"] == "recorded_failure"]
    assert [r["assertion_id"] for r in failures] == ["selected", "later"]
    assert [r["first_in_attempt"] for r in failures] == [not reverse, reverse]


def test_diagnostics_keep_failure_and_missing_action_distinct_in_ci(missing_transition):
    path, result = missing_transition
    receipt = evaluate_ci(
        run_dir=result["run_dir"], run_id=result["run_id"], test_exit=1, ui_plan=path
    )
    quality = receipt["quality"]
    report = quality["ui_plan"]["diagnostics"]
    assert report["counts"] == dict(recorded_failure=1, prerequisite=0, missing_action=1, other=0)
    failure, action = report["findings"]
    assert failure["kind"] == "recorded_failure" and action["kind"] == "missing_action"
    assert (
        action["method"] == "select"
        and action["assertion_id"] == failure["assertion_id"] == "later"
    )
    assert quality["errors"][report["error_offset"] + action["error_number"] - 1].endswith(
        "later: transition: missing ordered UI action select after selected and before check"
    )
    assert receipt["final_exit"] == 1 and quality["exit_code"] == QUALITY_FAILURE_EXIT


def test_diagnostics_use_one_pass_and_do_not_reuse_prior_evidence(selection):
    path, result = selection
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))

    class Counted(list):
        reads = 0

        def __iter__(self):
            self.reads += 1
            return super().__iter__()

    run.events = events = Counted(run.events)
    reports = []
    plan = load_plan(path)
    assert ui_plan_errors_batch(run, [plan] * 3, diagnostics=reports) == [[]] * 3
    assert events.reads == 1 and all(
        not r["findings"] and not sum(r["counts"].values()) for r in reports
    )
    events.clear()
    (errors,) = ui_plan_errors_batch(run, [plan], diagnostics=reports)
    assert errors and events.reads == 2 and len(reports) == 4
    assert reports[-1]["counts"]["other"] == len(errors)
    assert not reports[-1]["findings"]


@pytest.mark.parametrize("label", ["private-name", "s1-private", "s", "s" + "3" * 16, "s١", "s1\n"])
def test_diagnostics_only_export_short_numeric_step_ids(selection, label):
    run, plan = failed_selection(selection)
    for edge in result_edges(run, "selected"):
        edge["step"] = label
    reports = []
    ui_plan_errors_batch(run, [plan], diagnostics=reports)
    first, second = reports[0]["findings"]
    assert "step" not in first
    assert second["requires_error_number"] == first["error_number"]


def test_diagnostics_never_link_variants_with_the_same_display_name(selection):
    from copy import deepcopy

    from testence.identity import proof_id

    run, plan = failed_selection(selection)
    original = run.tests[0]
    other = deepcopy(original)
    other.variant_id = "private-second"
    other.proof_id = proof_id(run.run_id, other.case_id, other.variant_id, other.attempt_id)
    clone = [
        dict(e, proof_id=other.proof_id, variant_id=other.variant_id)
        for e in run.events
        if e.get("proof_id") == original.proof_id
        and not (e["kind"] == "assertion" and e["assertion_id"] == "selected")
    ]
    run.tests.append(other)
    run.events.extend(clone)
    reports = []
    (errors,) = ui_plan_errors_batch(run, [plan], diagnostics=reports)
    report = reports[0]
    assert sum(report["counts"].values()) == len(errors)
    left, right = [r for r in report["findings"] if r["kind"] == "prerequisite"]
    assert left["requires_error_number"] == 1
    assert "requires_error_number" not in right
    assert "private" not in json.dumps(report)


def test_real_dispatch_and_failed_result_do_not_imply_action_omission(selection):
    path, result = selection
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    _, check, end = result_edges(run, "later")
    check["outcome"] = "failed"
    check["actual"] = {"error": "value did not match"}
    end["status"] = "fail"
    end["operation"]["dispatch"] = "raised"
    plan = load_plan(path)
    errors = ui_plan_errors(run, plan)
    assert len(errors) == 1 and errors[0].endswith("later: missing approved ui proof")
    actions = [e for e in run.events if e.get("operation", {}).get("by") == "value"]
    assert len(actions) == 4
    for edge in actions[-2:]:
        edge["variant_id"] = "different"
    scope, *messages = ui_plan_errors(run, plan)
    assert scope == f"{run.tests[0].nodeid}: evidence belongs to a different attempt"
    assert len(messages) == 2 and messages[0] == errors[0]
    assert "missing ordered UI action select" in messages[1]


@pytest.mark.parametrize(
    "change",
    [
        "unreached",
        "inconclusive",
        "wrong_claim",
        "api",
        "no_end",
        "unapproved",
        "target",
        "variant",
        "previous_failed",
        "foreign_anchor",
    ],
)
def test_no_guessed_action_when_result_or_boundary_is_unknown(missing_transition, change):
    path, result = missing_transition
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    first, check, last = result_edges(run, "later")
    if change == "unreached":
        run.events.remove(check)
    elif change == "inconclusive":
        check["outcome"] = "inconclusive"
    elif change == "wrong_claim":
        check["claim_id"] = "other"
    elif change == "api":
        check["oracle_kind"] = "api"
    elif change == "no_end":
        run.events.remove(last)
    elif change == "unapproved":
        for edge in first, last:
            edge["operation"]["engine_type"] = "other.engine"
    elif change == "target":
        first["target"] = check["expected"]["target"] = "css='.elsewhere'"
    elif change == "variant":
        for edge in first, check, last:
            edge["variant_id"] = "unrelated"
    elif change == "previous_failed":
        _, anchor, end = result_edges(run, "selected")
        anchor["outcome"] = "failed"
        anchor["actual"] = {"error": "value did not match"}
        end["status"] = "fail"
        end["operation"]["dispatch"] = "raised"
    else:
        for edge in result_edges(run, "selected"):
            edge["variant_id"] = "unrelated"
    errors = ui_plan_errors(run, load_plan(path))
    later = [e for e in errors if " / later:" in e]
    assert len(later) == 1 and later[0].endswith("later: missing approved ui proof")


@pytest.mark.parametrize("anchor", ["ready", "selected"])
def test_a_successful_result_cannot_use_another_variants_boundary(selection, anchor):
    path, result = selection
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    for edge in result_edges(run, anchor):
        edge["variant_id"] = "other"
    errors = ui_plan_errors(run, load_plan(path))
    assert any("earlier successful UI check " + anchor in message for message in errors)


def test_pinned_select_passes_both_modes(selection):
    path, result = selection
    receipt = evaluate_ci(
        run_dir=result["run_dir"], run_id=result["run_id"], test_exit=0, ui_plan=path
    )
    assert receipt["final_exit"] == 0, receipt
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    assert not ui_plan_errors(run, load_plan(path))


def test_default_and_earlier_selection_cannot_replace_the_reviewed_step(selection):
    path, _ = selection
    script = path.parent / "test_booking.py"
    source = script.read_text()
    # Only the required label call is missing. Both the earlier label and
    # a real dispatch by value remain. All three exact UI checks still pass.
    missing = source.replace(
        '    ex.select(target,"noon")\n    ex.select(target,label="Lunch")',
        '    ex.select(target,"noon")',
    )
    assert missing != source
    (path.parent / "test_missing.py").write_text(missing)
    result = debug(path.parent, "test_missing.py::test_time")
    assert result["exit_code"] == 0, result["output_tail"]
    receipt = evaluate_ci(
        run_dir=result["run_dir"], run_id=result["run_id"], test_exit=0, ui_plan=path
    )
    assert receipt["final_exit"] == QUALITY_FAILURE_EXIT
    assert any(
        "selected: missing ordered UI action select" in e for e in receipt["quality"]["errors"]
    )


@pytest.mark.parametrize(
    "fault",
    [
        "wrong_device",
        "wrong_element",
        "producer",
        "adapter",
        "mismatch",
        "not_called",
        "raised",
        "failed",
        "weak",
        "value_as_label",
        "untyped",
        "missing_end",
        "other_attempt",
    ],
)
def test_dispatch_and_context_are_both_required(selection, fault):
    path, result = selection
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    plan = load_plan(path)
    edges = [e for e in run.events if e.get("operation", {}).get("by") == "label"]
    assert len(edges) == 4
    start, end = edges[-2:]
    if fault == "wrong_element":
        start["target"] = "css='.other'"
    elif fault == "weak":
        start["weakenings"] = ["fast-actionability"]
    elif fault == "failed":
        end["status"] = "fail"
    elif fault == "missing_end":
        run.events.remove(end)
    elif fault == "mismatch":
        start["operation"]["by"] = "value"
    elif fault in {"not_called", "raised"}:
        end["operation"]["dispatch"] = fault
    else:
        for edge in (start, end):
            op = edge["operation"]
            if fault == "producer":
                op["producer"] = "testence.dsl.steps.Actions.fill"
            elif fault == "adapter":
                op["engine_type"] = "fake.Engine"
            elif fault == "wrong_device":
                op["browser_context"] = "sibling"
            elif fault == "untyped":
                del op["by"]
            elif fault == "value_as_label":
                op["by"] = "value"
            else:
                edge["attempt_id"] = "other"
    errors = ui_plan_errors(run, plan)
    assert any("selected: missing ordered UI action select" in e for e in errors)
    assert ui_plan_errors_batch(run, [plan, plan]) == [errors, errors]


@pytest.mark.parametrize(
    "field",
    [
        "project_id",
        "run_id",
        "case_id",
        "variant_id",
        "attempt",
        "plan_digest",
        "test_digest",
        "policy_digest",
    ],
)
@pytest.mark.parametrize("edges", [(0,), (1,), (0, 1)])
def test_selection_cannot_borrow_a_different_variant(selection, field, edges):
    path, result = selection
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    pair = [e for e in run.events if e.get("operation", {}).get("by") == "label"][-2:]
    for i in edges:
        pair[i][field] = "unrelated"
    errors = ui_plan_errors(run, load_plan(path))
    assert any("selected: missing ordered UI action select" in e for e in errors)


def test_selection_step_and_timings_omit_option_content():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    events = []
    writer = SimpleNamespace(emit=lambda kind, **data: events.append({"kind": kind, **data}))
    try:
        engine.start()
        engine.native_page().set_content(
            "<select class=slot><option value='synthetic-internal'>Synthetic private label</option></select>"
        )
        engine.timeout_ms = 400
        ex = Actions(engine, writer, "case")
        ex.select(SLOT, "synthetic-internal")
        ex.select(SLOT, label="Synthetic private label")
        with pytest.raises(StepFailed):
            ex.select(SLOT, label="synthetic-missing")
        assert "synthetic" not in json.dumps([events, engine.wait_ledger()]).lower()
        assert [e["operation"]["dispatch"] for e in events] == [
            "not_called",
            "returned",
            "not_called",
            "returned",
            "not_called",
            "raised",
        ]
    finally:
        engine.stop()


@pytest.mark.parametrize("returned", [[], ["other"], ["wanted", "extra"]])
def test_unexpected_select_reply_is_not_success(monkeypatch, returned):
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    calls = []

    def choose(value):
        calls.append(value)
        return returned

    monkeypatch.setattr(engine, "_locate", lambda _: SimpleNamespace(select_option=choose))
    with pytest.raises(AssertionError, match="different option"):
        engine.select(SLOT, "wanted")
    assert calls == ["wanted"]


def test_value_shadowed_by_an_earlier_label_is_never_silent():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    events = []
    writer = SimpleNamespace(emit=lambda kind, **data: events.append({"kind": kind, **data}))
    try:
        engine.start()
        page = engine.native_page()
        page.set_content(
            """<select class="slot" onchange="window.changes++">
            <option value="initial">Pick one</option><option value="other">wanted</option>
            <option value="wanted">Correct</option></select><script>window.changes=0</script>"""
        )
        ex = Actions(engine, writer, "case")
        with ex.soft("actions must still stop"):
            try:
                ex.select(SLOT, "wanted")
            except StepFailed as exc:
                assert isinstance(exc.__cause__, AssertionError)
                assert "different option" in str(exc.__cause__)
                assert page.locator(".slot").input_value() == "other"
                assert events[-1]["status"] == "fail"
                assert events[-1]["operation"]["dispatch"] == "raised"
            else:
                # A driver with exact value matching can make the correct selection.
                assert page.locator(".slot").input_value() == "wanted"
                assert events[-1]["operation"]["dispatch"] == "returned"
            assert page.evaluate("window.changes") == 1
            assert "wanted" not in json.dumps([events, engine.wait_ledger()])
    finally:
        engine.stop()
