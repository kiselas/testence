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
from testence.loopback import LoopbackHTTPServer
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors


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
    records = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/":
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
            records[self.path] = {"id": 7}
            self.send_response(201)
            self.end_headers()

    (root / "approved.json").write_text(json.dumps(plan()))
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
    ["remove_click", "other_button", "after", "weak", "different_check", "text", "api", "fake"],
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
