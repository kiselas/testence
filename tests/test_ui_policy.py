"""An API comparison, a nearby click or a rewritten plan cannot replace bound UI proof."""

import json
import threading
from copy import deepcopy
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import pytest

from testence.assurance import evaluate_attempt
from testence.ci import QUALITY_FAILURE_EXIT, CIError, evaluate_ci
from testence.cli import main
from testence.contracts import load_plan
from testence.debug import debug
from testence.export import LoadedRun
from testence.identity import proof_id
from testence.loopback import LoopbackHTTPServer
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors, ui_plan_errors_batch
from testence.variant_comparison import compare_all


def plan():
    return {
        "schema": "testence/planspec/2",
        "id": "shop.save",
        "project_id": "shop",
        "title": "Save",
        "claims": [
            {"id": "visible", "statement": "Saved appears after Save", "oracles": ["ui"]},
            {"id": "stored", "statement": "The recorded ID is 7", "oracles": ["api"]},
        ],
        "assertions": [
            {"id": "a.visible", "claim_id": "visible", "oracle": "ui", "expected": "Saved"},
            {"id": "a.stored", "claim_id": "stored", "oracle": "api", "expected": "7"},
        ],
        "scenarios": [{"id": "save", "title": "Save", "claims": ["visible", "stored"]}],
        "x-testence-ui": {
            "a.visible": {
                "check": "expect_text",
                "target": "testid='message'",
                "actions": [{"method": "click", "target": "role='button' name='Save'"}],
            }
        },
    }


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    root = tmp_path_factory.mktemp("ui-policy")
    records: dict[str, dict[str, int]] = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path in ("/decoy", "/result", "/during", "/gesture") or self.path.startswith(
                "/between/"
            ):
                key = "/api/decoy" if self.path == "/result" else "/api" + self.path
                title = "Saved" if key in records else "Waiting"
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(
                    f'<button>Save</button><output data-testid="message">{title}</output>'.encode()
                )
            elif self.path == "/":
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"""<button>Save</button><output data-testid="message">Pending</output>
                <script>document.querySelector("button").onclick = async () => {
                    await fetch("/api/save", {method:"POST"});
                    document.querySelector("output").textContent="Saved";
                }</script>""")
            else:
                self.send_response(200 if self.path in records else 404)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(records.get(self.path)).encode())

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            records[self.path] = {"id": 7}
            self.send_response(201)
            self.end_headers()

    (root / "approved.json").write_text(json.dumps(plan()))
    # Separate control for a plan that only pins the two observations.
    observations = plan()
    observations["id"] = "shop.observations"
    observations["x-testence-ui"]["a.visible"] = {
        "check": "expect_text",
        "target": "testid='message'",
    }
    (root / "observations.json").write_text(json.dumps(observations))
    (root / "test_save.py").write_text(r"""import pytest
from testence.engine import Target
from testence.oracle import verify

@pytest.mark.testence(plan="approved.json",case_id="save",claims=["visible","stored"])
def test_real(ex,testence_api):
    assert testence_api.get_fresh("/api/save").status==404
    ex.goto("/")
    ex.click(Target("role","button",name="Save"))
    ex.expect_text(Target("testid","message"),"Saved",assertion_id="a.visible",claim_id="visible")
    ex.verify("record",{"id":7},testence_api.get_fresh("/api/save").json,assertion_id="a.stored",claim_id="stored")

@pytest.mark.testence(plan="approved.json",case_id="save",claims=["visible","stored"])
def test_decoy(ex,testence_api):
    assert testence_api.get_fresh("/api/decoy").status == 404
    ex.goto("/decoy")
    ex.click(Target("role","button",name="Save"))
    assert testence_api.post("/api/decoy",{"id":7}).status == 201
    ex.goto("/result")
    ex.expect_text(Target("testid","message"),"Saved",assertion_id="a.visible",claim_id="visible")
    ex.verify("record",{"id":7},testence_api.get_fresh("/api/decoy").json,assertion_id="a.stored",claim_id="stored")

@pytest.mark.testence(plan="approved.json",case_id="save",claims=["visible","stored"])
def test_during(ex,testence_api,monkeypatch):
    assert testence_api.get_fresh("/api/during").status == 404
    ex.goto("/during")
    ex.click(Target("role","button",name="Save"))
    original = ex.engine.expect_text
    def inject(*args, **kwargs):
        assert testence_api.post("/api/during",{"id":7}).status == 201
        ex.engine.native_page().reload()
        return original(*args, **kwargs)
    monkeypatch.setattr(ex.engine,"expect_text",inject)
    ex.expect_text(Target("testid","message"),"Saved",assertion_id="a.visible",claim_id="visible")
    ex.verify("record",{"id":7},testence_api.get_fresh("/api/during").json,assertion_id="a.stored",claim_id="stored")

@pytest.mark.testence(plan="observations.json",case_id="save",claims=["visible","stored"])
def test_gesture(ex,testence_api,monkeypatch):
    assert testence_api.get_fresh("/api/gesture").status == 404
    ex.goto("/gesture")
    original = ex.engine.click
    def inject(*args, **kwargs):
        original(*args, **kwargs)
        assert testence_api.post("/api/gesture",{"id":7}).status == 201
        ex.engine.native_page().reload()
    monkeypatch.setattr(ex.engine,"click",inject)
    ex.click(Target("role","button",name="Save"))
    ex.expect_text(Target("testid","message"),"Saved",assertion_id="a.visible",claim_id="visible")
    ex.verify("record",{"id":7},testence_api.get_fresh("/api/gesture").json,assertion_id="a.stored",claim_id="stored")

@pytest.mark.testence(plan="approved.json",case_id="save",claims=["visible","stored"])
def test_between(ex,testence_api):
    from uuid import uuid4
    page = "/between/" + uuid4().hex
    path = "/api" + page
    assert testence_api.get_fresh(path).status == 404
    ex.goto(page)
    ex.click(Target("role","button",name="Save"))
    assert testence_api.get_fresh(path).status == 404
    assert testence_api.post(path,{"id":7}).status == 201
    ex.goto(page)
    ex.expect_text(Target("testid","message"),"Saved",assertion_id="a.visible",claim_id="visible")
    ex.verify("record",{"id":7},testence_api.get_fresh(path).json,assertion_id="a.stored",claim_id="stored")

@pytest.mark.testence(plan="approved.json",case_id="save",claims=["visible","stored"])
def test_relabelled(testence_writer,request):
    verify(testence_writer,request.node.nodeid,"record",{"id":7},{"id":7},
           assertion_id="a.stored",claim_id="stored")
    verify(testence_writer,request.node.nodeid,"dict",{"state":"Saved"},{"state":"Saved"},
           assertion_id="a.visible",claim_id="visible",oracle_kind="ui")
""")
    with LoopbackHTTPServer(("127.0.0.1", 0), Handler) as server:
        (root / "testence.json").write_text(
            json.dumps({"project_id": "shop", "base_url": f"http://127.0.0.1:{server.server_port}"})
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield root
        finally:
            server.shutdown()
            thread.join()


@pytest.fixture(scope="module")
def real(project):
    result = debug(project, "test_save.py::test_real")
    assert result["exit_code"] == 0, result["output_tail"]
    return result


@pytest.mark.parametrize("fault", ["api", "false", "number", "foreign", "error"])
def test_review_rejects_a_contradictory_result_after_real_dispatch(project, real, fault):
    events = deepcopy([e for e in load_run(Path(real["run_dir"])) if e.get("test")])
    terminal = next(e for e in events if e["kind"] == "test.end")
    approved = load_plan(project / "approved.json")
    run = LoadedRun.from_events(load_run(Path(real["run_dir"])))
    assert not ui_plan_errors(run, approved)
    assert evaluate_attempt(events, terminal)["observed_required_assertions"] == 2
    for stream in (events, run.events):
        screen = next(e for e in stream if e.get("assertion_id") == "a.visible")
        if fault == "api":
            stored = next(e for e in stream if e.get("assertion_id") == "a.stored")
            screen["actual"] = deepcopy(stored["actual"])
        elif fault == "foreign":
            screen["actual"]["target"] = "private-other"
        elif fault == "error":
            screen["actual"]["error"] = "private-failure"
        else:
            screen["actual"]["matched"] = 1 if fault == "number" else False
    state = evaluate_attempt(events, terminal)
    assert terminal["status"] == "passed" and state["assurance"] == "unverified"
    assert state["observed_required_assertions"] == 1
    errors = ui_plan_errors(run, approved)
    assert len(errors) == 1 and "a.visible:" in errors[0] and "observation" in errors[0]
    assert "private" not in str(errors)
    assert ui_plan_errors_batch(run, [approved] * 2) == [errors, errors]


def test_wrong_proof_does_not_hide_the_missing_independent_read(project, real):
    run = LoadedRun.from_events(load_run(Path(real["run_dir"])))
    approved = load_plan(project / "approved.json")
    test = run.tests[0]
    original = test.proof_id
    test.proof_id = "other-proof"
    run.events = [
        dict(e, proof_id=test.proof_id) if e.get("proof_id") == original else e
        for e in run.events
        if e.get("assertion_id") != "a.stored"
    ]
    errors = [
        f"{test.nodeid}: pytest proof ID does not match the recorded attempt",
        f"{test.nodeid} / a.stored: missing approved api proof",
    ]
    assert ui_plan_errors_batch(run, [approved] * 2) == [errors, errors]


@pytest.mark.parametrize(
    "code", ["each_count", "each_worker", "each_selection", "each_mode", "each_unexpected"]
)
def test_each_integrity_is_not_hidden_by_all_visible_results(project, real, code):
    run = LoadedRun.from_events(load_run(Path(real["run_dir"])))
    approved = load_plan(project / "approved.json")
    assert not ui_plan_errors(run, approved)
    run.integrity_errors = [{"code": code, "error": "must not echo raw details"}] * 2
    reason = f"run: incomplete xdist each worker evidence ({code})"
    assert ui_plan_errors_batch(run, [approved, approved]) == [[reason], [reason]]
    run.events = [e for e in run.events if e.get("assertion_id") != "a.stored"]
    missing = f"{run.tests[0].nodeid} / a.stored: missing approved api proof"
    assert ui_plan_errors(run, approved) == [missing, reason]
    run.integrity_errors.clear()
    assert ui_plan_errors(run, approved) == [missing]


def test_damaged_xdist_files_block_direct_review_after_visible_success(project, real):
    run = LoadedRun.from_events(load_run(Path(real["run_dir"])))
    approved = load_plan(project / "approved.json")
    assert not ui_plan_errors(run, approved)
    run.integrity_errors = [
        {"code": code, "error": "private text", "path": "private file"}
        for code in ("xdist_sequence", "xdist_end", "xdist_end", "xdist_private")
    ]
    assert ui_plan_errors(run, approved) == [
        "run: invalid xdist ledgers (xdist_end, xdist_sequence, other)"
    ]


def test_shared_collection_drift_blocks_ui_review_after_visible_success(project, real):
    run = LoadedRun.from_events(load_run(Path(real["run_dir"])))
    approved = load_plan(project / "approved.json")
    assert not ui_plan_errors(run, approved)
    run.integrity_errors = [
        {"code": code, "error": "private text"}
        for code in ("load_workers", "load_inventory", "load_inventory", "load_private")
    ]
    assert ui_plan_errors(run, approved) == [
        "run: inconsistent shared xdist collections (load_inventory, load_workers, other)"
    ]


def test_missing_retry_history_fails_direct_review_even_after_visible_success(project, real):
    from testence.evidence.reconcile import reconcile_events

    events = load_run(Path(real["run_dir"]))
    approved = load_plan(project / "approved.json")
    (end,) = [event for event in events if event["kind"] == "test.end"]
    end.update(retries=1, flaky=True)
    run = LoadedRun.from_events(reconcile_events(events))
    assert {issue["code"] for issue in run.integrity_errors} == {"retry_count"}
    assert run.run_status == "incomplete"
    assert [(t.status, t.assurance) for t in run.tests] == [("passed", "verified")]
    assert ui_plan_errors(run, approved) == [
        "run: inconsistent pytest retry evidence (retry_count)"
    ]


def test_retry_evidence_and_worker_loss_are_reported_separately(project, real):
    run = LoadedRun.from_events(load_run(Path(real["run_dir"])))
    approved = load_plan(project / "approved.json")
    run.integrity_errors = [
        {"code": code, "error": "must not echo raw details"}
        for code in ["invalid_retry", "each_count", "incomplete_retry", "invalid_retry"]
    ]
    expected = [
        "run: incomplete xdist each worker evidence (each_count)",
        "run: inconsistent pytest retry evidence (incomplete_retry, invalid_retry)",
    ]
    assert ui_plan_errors_batch(run, [approved] * 2) == [expected, expected]
    run.integrity_errors.clear()
    assert not ui_plan_errors(run, approved)


def test_each_integrity_does_not_name_another_project_or_publish_raw_errors(project, real):
    from testence.contracts import PlanSpec

    run = LoadedRun.from_events(load_run(Path(real["run_dir"])))
    approved = load_plan(project / "approved.json")
    foreign = PlanSpec.from_dict({**plan(), "project_id": "unrelated"})
    run.integrity_errors = [
        {"code": "each_selection", "error": "private text"},
        {"code": "each_count", "error": "private text"},
        {"code": "each_untrusted", "error": "private text"},
    ]
    assert ui_plan_errors_batch(run, [foreign, approved]) == [
        ["UI plan belongs to a different project"],
        ["run: incomplete xdist each worker evidence (each_count, each_selection, other)"],
    ]
    run.integrity_errors = [{"code": "each_untrusted", "error": "private text"}]
    assert ui_plan_errors(run, approved) == ["run: incomplete xdist each worker evidence (other)"]


def test_batch_preserves_order_repeated_plan_ids_and_all_variants(project, real, tmp_path):
    run = LoadedRun.from_events(load_run(Path(real["run_dir"])))
    approved = load_plan(project / "approved.json")

    def reviewed(name, **changes):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps({**plan(), **changes}))
        return load_plan(path)

    other = reviewed("other", id="shop.other")
    changed = reviewed("changed", title="Changed save")
    foreign = reviewed("foreign", project_id="other")
    plans = [foreign, approved, changed, other, approved]
    original = run.tests[0]
    variant = deepcopy(original)
    variant.name = variant.nodeid = "same-case-second-variant"
    variant.variant_id = "second"
    variant.proof_id = proof_id(run.run_id, variant.case_id, variant.variant_id, variant.attempt_id)
    run.tests.append(variant)
    extra = []
    for event in run.events:
        if event.get("proof_id") != original.proof_id:
            continue
        copy = dict(event, proof_id=variant.proof_id, variant_id=variant.variant_id)
        if copy.get("assertion_id") != "a.stored":
            extra.append(copy)
    run.events.extend(extra)
    result = ui_plan_errors_batch(run, plans)
    assert result == [ui_plan_errors(run, p) for p in plans]
    assert result[0] == ["UI plan belongs to a different project"]
    assert (
        result[1]
        == result[4]
        == ["same-case-second-variant / a.stored: missing approved api proof"]
    )
    assert len(result[2]) == 2 and all("changed approved" in msg for msg in result[2])
    assert result[3] == ["save: missing approved UI scenario"]
    assert ui_plan_errors_batch(run, []) == []


def test_batch_reads_ledger_once_and_never_reuses_previous_evidence(project, real):
    class Counted(list):
        reads = 0

        def __iter__(self):
            self.reads += 1
            return super().__iter__()

    run = LoadedRun.from_events(load_run(Path(real["run_dir"])))
    approved = load_plan(project / "approved.json")
    events, tests = Counted(run.events), Counted(run.tests)
    run.events, run.tests = events, tests
    assert ui_plan_errors_batch(run, [approved] * 5) == [[], [], [], [], []]
    assert events.reads == tests.reads == 1
    events.clear()
    (errors,) = ui_plan_errors_batch(run, [approved])
    assert len(errors) == 1 and "missing or changed approved UI plan" in errors[0]
    tests.clear()
    assert ui_plan_errors_batch(run, [approved]) == [["save: missing approved UI scenario"]]


@pytest.mark.parametrize("fault", ["wrong_worker", "duplicate_start", "wrong_source", "no_action"])
def test_batch_rejects_mixed_proof(project, real, fault):
    run = LoadedRun.from_events(load_run(Path(real["run_dir"])))
    approved = load_plan(project / "approved.json")
    check = next(e for e in run.events if e.get("assertion_id") == "a.visible")
    if fault == "wrong_worker":
        check["worker"] = "other"
    elif fault == "duplicate_start":
        run.events.append(next(e for e in run.events if e["kind"] == "test.start"))
    elif fault == "wrong_source":
        check["oracle_kind"] = "api"
    else:
        run.events = [e for e in run.events if e.get("operation", {}).get("method") != "click"]
    expected = ui_plan_errors(run, approved)
    assert expected
    assert ui_plan_errors_batch(run, [approved, approved]) == [expected, expected]


def test_api_label_cannot_verify_ui_even_when_pytest_passes(project):
    result = debug(project, "test_save.py::test_relabelled")
    assert result["exit_code"] == 0, result["output_tail"]
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    test = run.tests[0]
    assert test.assurance == "unverified"
    assert any(
        "missing bound UI check step: a.visible" in reason for reason in test.assurance_reasons
    )
    for approved in (None, project / "approved.json"):
        receipt = evaluate_ci(
            run_dir=result["run_dir"], run_id=result["run_id"], test_exit=0, ui_plan=approved
        )
        assert receipt["final_exit"] == QUALITY_FAILURE_EXIT


def test_pinned_plan_gate_and_cli_receipt(project, real, tmp_path):
    receipt = tmp_path / "ci.json"
    assert (
        main(
            [
                "ci",
                "evaluate",
                real["run_dir"],
                "--run-id",
                real["run_id"],
                "--test-exit",
                "0",
                "--ui-plan",
                str(project / "approved.json"),
                "-o",
                str(receipt),
                "--json",
            ]
        )
        == 0
    )
    assert (
        json.loads(receipt.read_text())["quality"]["ui_plan"]["digest"]
        == load_plan(project / "approved.json").digest
    )
    with pytest.raises(CIError, match="requires assurance"):
        evaluate_ci(
            run_dir=real["run_dir"],
            run_id=real["run_id"],
            test_exit=0,
            quality_mode="execution",
            ui_plan=project / "approved.json",
        )
    altered = plan()
    altered["scenarios"].append({"id": "missing", "title": "Other", "claims": ["visible"]})
    path = tmp_path / "reviewed.json"
    path.write_text(json.dumps(altered))
    result = evaluate_ci(run_dir=real["run_dir"], run_id=real["run_id"], test_exit=0, ui_plan=path)
    assert result["quality"]["exit_code"] == QUALITY_FAILURE_EXIT
    assert "missing: missing approved UI scenario" in result["quality"]["errors"]
    assert any("changed approved" in error for error in result["quality"]["errors"])


@pytest.mark.parametrize(
    "fault",
    [
        "remove_click",
        "other_button",
        "after",
        "weak",
        "weak_end",
        "invalid_end",
        "different_check",
        "text",
        "api",
        "fake",
    ],
)
def test_reviewed_action_and_assertion_contract(project, real, fault):
    run = LoadedRun.from_events(load_run(Path(real["run_dir"])))
    approved = load_plan(project / "approved.json")
    assert not ui_plan_errors(run, approved)
    click = [e for e in run.events if e.get("operation", {}).get("method") == "click"]
    assertion = next(
        e for e in run.events if e["kind"] == "assertion" and e["assertion_id"] == "a.visible"
    )
    if fault == "remove_click":
        run.events.remove(click[-1])
    elif fault == "other_button":
        click[0]["target"] = "role='button' name='Cancel'"
    elif fault == "after":
        for e in click:
            run.events.remove(e)
            run.events.append(e)
    elif fault == "weak":
        click[0]["weakenings"] = ["fast-actionability"]
    elif fault in ("weak_end", "invalid_end"):
        click[-1]["weakenings"] = ["fast-actionability"] if fault == "weak_end" else False
    elif fault == "different_check":
        for e in run.events:
            op = e.get("operation", {})
            if op.get("method") == "expect_text":
                op.update(
                    method="expect_visible", producer="testence.dsl.steps.Actions.expect_visible"
                )
    elif fault == "text":
        assertion["expected"]["text"] = "Pending"
    elif fault == "api":
        run.events = [
            e
            for e in run.events
            if not (e["kind"] == "assertion" and e["assertion_id"] == "a.stored")
        ]
    else:
        for e in run.events:
            if "operation" in e:
                e["operation"]["engine_type"] = "fake.Engine"
    assert ui_plan_errors(run, approved)


@pytest.mark.parametrize(
    "fault", ["other_step", "other_worker", "no_dispatch", "ui_as_api", "fake_violation"]
)
def test_ui_step_must_contain_the_observation(real, fault):
    events = deepcopy([e for e in load_run(Path(real["run_dir"])) if e.get("test")])
    terminal = next(e for e in events if e["kind"] == "test.end")
    assert evaluate_attempt(events, terminal)["assurance"] == "verified"
    check = next(e for e in events if e.get("assertion_id") == "a.visible")
    if fault == "other_step":
        check["step"] = "s99"
    elif fault == "other_worker":
        check["worker"] = "gw7"
    elif fault == "no_dispatch":
        end = next(e for e in events if e["kind"] == "step.end" and e["step"] == check["step"])
        end["operation"]["dispatch"] = "not_called"
    elif fault == "ui_as_api":
        check["oracle_kind"] = "api"
    else:
        check["outcome"] = "failed"
    result = evaluate_attempt(events, terminal)
    assert result["assurance"] == "unverified"
    assert result["observed_required_assertions"] == 1


@pytest.mark.parametrize(
    "damage", ["api_body", "merged_api", "negative", "numeric", "foreign", "absent"]
)
def test_text_requires_a_real_match_on_its_own_target(project, real, damage):
    run = LoadedRun.from_events(load_run(Path(real["run_dir"])))
    approved = load_plan(project / "approved.json")
    events = [e for e in run.events if e.get("test")]
    terminal = next(e for e in events if e["kind"] == "test.end")
    check = next(e for e in events if e.get("assertion_id") == "a.visible")
    stored = next(e for e in events if e.get("assertion_id") == "a.stored")
    if damage == "api_body":
        check["actual"] = stored["actual"]
    elif damage == "merged_api":
        check["actual"].update(stored["actual"])
    elif damage == "absent":
        del check["actual"]
    elif damage == "foreign":
        check["actual"]["target"] = "testid='different'"
    else:
        check["actual"]["matched"] = 1 if damage == "numeric" else False
    result = evaluate_attempt(events, terminal)
    assert result["assurance"] == "unverified"
    assert result["observed_required_assertions"] == 1
    assert ui_plan_errors(run, approved)


@pytest.mark.parametrize(
    "damage", ["extra_ui", "extra_api", "late_api", "foreign_api", "foreign_click", "early_click"]
)
def test_review_does_not_splice_proof_across_an_attempt(project, real, damage):
    run = LoadedRun.from_events(load_run(Path(real["run_dir"])))
    approved = load_plan(project / "approved.json")
    events = run.events
    click = [e for e in events if e.get("operation", {}).get("method") == "click"]
    stored = next(e for e in events if e.get("assertion_id") == "a.stored")
    start = next(e for e in events if e["kind"] == "test.start")
    if damage.startswith("extra"):
        seen = (
            stored
            if damage == "extra_api"
            else next(e for e in events if e.get("assertion_id") == "a.visible")
        )
        events.insert(events.index(seen), dict(seen, outcome="failed"))
    elif damage == "late_api":
        events.remove(stored)
        events.append(stored)
    elif damage == "foreign_api":
        stored["attempt_id"] = "other"
    elif damage == "foreign_click":
        for edge in click:
            edge["plan_digest"] = "other"
    else:
        for edge in click:
            events.remove(edge)
            events.insert(events.index(start), edge)
    attempt = [e for e in events if e.get("test")]
    terminal = next(e for e in attempt if e["kind"] == "test.end")
    assert evaluate_attempt(attempt, terminal)["assurance"] == "unverified"
    assert ui_plan_errors(run, approved)


def test_decoy_click_followed_by_test_client_save_fails_review(project):
    result = debug(project, "test_save.py::test_decoy")
    assert result["exit_code"] == 0, result["output_tail"]
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    assert run.tests[0].assurance == "verified"
    receipt = evaluate_ci(
        run_dir=result["run_dir"],
        run_id=result["run_id"],
        test_exit=0,
        ui_plan=project / "approved.json",
    )
    assert receipt["final_exit"] == QUALITY_FAILURE_EXIT
    assert any("a.visible: unexpected test API request" in e for e in receipt["quality"]["errors"])


@pytest.mark.parametrize(
    "damage", ["duplicate", "not_bool", "optional", "missing", "other_claim", "other_oracle"]
)
def test_required_inventory_cannot_be_shadowed(project, real, damage):
    run = LoadedRun.from_events(load_run(Path(real["run_dir"])))
    plan = load_plan(project / "approved.json")
    start = next(e for e in run.events if e["kind"] == "test.start")
    declaration = next(item for item in start["assertions"] if item["id"] == "a.stored")
    if damage == "duplicate":
        start["assertions"].append({**declaration, "required": False})
        run.events = [e for e in run.events if e.get("assertion_id") != "a.stored"]
    elif damage == "not_bool":
        declaration["required"] = 1
    elif damage == "optional":
        declaration["required"] = False
    elif damage == "missing":
        start["assertions"].remove(declaration)
    elif damage == "other_claim":
        declaration["claim_id"] = "visible"
    else:
        declaration["oracle"] = "ui"
    assert ui_plan_errors(run, plan)
    if damage != "optional":
        attempt = [e for e in run.events if e.get("test")]
        end = next(e for e in attempt if e["kind"] == "test.end")
        assert evaluate_attempt(attempt, end)["assurance"] == "unverified"


@pytest.mark.parametrize("after", [False, True])
def test_nested_click_rejects_the_ui_check_but_preserves_the_independent_read(project, real, after):
    run = LoadedRun.from_events(load_run(Path(real["run_dir"])))
    approved = load_plan(project / "approved.json")
    assert not ui_plan_errors(run, approved)
    events = run.events
    click = [e for e in events if e.get("operation", {}).get("method") == "click"]
    assert len(click) == 2
    observation = next(e for e in events if e.get("assertion_id") == "a.visible")
    position = events.index(observation) + int(after)
    events[position:position] = [
        dict(e, step="nested", ts=observation["ts"], depth=e["depth"] + 1) for e in click
    ]
    for seq, event in enumerate(events, 1):
        event.update(seq=seq, event_id=f"{event.get('worker', 'controller')}:{seq}")
    attempt = [e for e in events if e.get("proof_id") == observation["proof_id"]]
    end = next(e for e in attempt if e["kind"] == "test.end")
    state = evaluate_attempt(attempt, end)
    assert state["assurance"] == "unverified"
    assert state["observed_required_assertions"] == 1 and state["required_assertions"] == 2
    assert "a.visible: nested step inside UI check" in state["assurance_reasons"]
    errors = ui_plan_errors(run, approved)
    assert any("a.visible: nested step inside UI check" in e for e in errors)
    assert not any("a.stored" in e for e in errors)


def test_save_injected_inside_ui_check_is_not_ui_proof(project):
    result = debug(project, "test_save.py::test_during")
    assert result["exit_code"] == 0, result["output_tail"]
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    (test,) = run.tests
    assert test.status == "passed"
    assert test.assurance == "unverified"
    events = [e for e in run.events if e.get("proof_id") == test.proof_id]
    end = next(e for e in events if e["kind"] == "test.end")
    counts = evaluate_attempt(events, end)
    assert counts["observed_required_assertions"] == 1
    assert counts["required_assertions"] == 2
    assert "a.visible" in counts["assurance_reasons"][0]
    errors = ui_plan_errors(run, load_plan(project / "approved.json"))
    assert len(errors) == 1 and "a.visible: unexpected test API request" in errors[0]


def test_client_save_inside_click_invalidates_even_observation_only_review(project):
    result = debug(project, "test_save.py::test_gesture")
    assert result["exit_code"] == 0, result["output_tail"]
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    test = run.tests[0]
    assert test.status == "passed" and test.assurance == "unverified"
    reason = "unexpected test API request during UI action: click"
    assert reason in test.assurance_reasons
    assert ui_plan_errors(run, load_plan(project / "observations.json")) == [
        f"{test.nodeid}: {reason}"
    ]
    checks = [(e["assertion_id"], e["outcome"]) for e in run.events if e["kind"] == "assertion"]
    assert checks == [("a.visible", "passed"), ("a.stored", "passed")]


def test_identical_api_saves_after_inert_click_fail_independent_review(project):
    runs = [debug(project, "test_save.py::test_between") for _ in range(2)]
    for result in runs:
        assert result["exit_code"] == 0, result["output_tail"]
    assert runs[0]["run_id"] != runs[1]["run_id"]
    assert not compare_all(*(Path(r["run_dir"]) for r in runs))["changed"]
    for result in runs:
        receipt = evaluate_ci(
            run_dir=result["run_dir"],
            run_id=result["run_id"],
            test_exit=0,
            ui_plan=project / "approved.json",
        )
        assert receipt["final_exit"] == QUALITY_FAILURE_EXIT
        errors = receipt["quality"]["errors"]
        assert len(errors) == 1 and "a.visible: unexpected test API request" in errors[0]
        assert "(api.request #3 in attempt)" in errors[0]
        assert "/between/" not in errors[0]
        # With the gesture entirely absent, keep the actionable missing-click diagnosis.
        run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
        run.events = [e for e in run.events if e.get("operation", {}).get("method") != "click"]
        errors = ui_plan_errors(run, load_plan(project / "approved.json"))
        assert len(errors) == 1 and "a.visible: missing ordered UI action click" in errors[0]
