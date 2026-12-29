"""Only a fresh picker action can support each reviewed submission."""

import json
import threading
from copy import deepcopy
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import pytest

from testence.ci import QUALITY_FAILURE_EXIT, evaluate_ci
from testence.contracts import load_plan, validate_document
from testence.debug import debug
from testence.export import LoadedRun
from testence.loopback import LoopbackHTTPServer
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors


def plan():
    checks = [{"id": "a.0", "claim_id": "upload", "oracle": "ui", "expected": "Ready"}]
    state = {"check": "expect_text", "target": "testid='message'"}
    rules = {"a.0": state}
    for i in range(1, 6):
        checks.extend(
            [
                {"id": f"a.{i}", "claim_id": "upload", "oracle": "ui", "expected": f"Stored {i}"},
                {
                    "id": f"bytes.{i}",
                    "claim_id": "download",
                    "oracle": "api",
                    "expected": f"sample-{i}",
                },
            ]
        )
        boundary = "transition_from" if i % 2 else "actions_after"
        rules[f"a.{i}"] = {
            **state,
            boundary: f"a.{i - 1}",
            "actions": [
                {"method": "upload", "target": "testid='picker'"},
                {"method": "click", "target": "testid='send'"},
            ],
        }
    return {
        "schema": "testence/planspec/2",
        "id": "files",
        "project_id": "shop",
        "title": "Send documents",
        "claims": [
            {"id": "upload", "statement": "Confirm each submission", "oracles": ["ui"]},
            {"id": "download", "statement": "Recover each document", "oracles": ["api"]},
        ],
        "assertions": checks,
        "scenarios": [{"id": "submit", "title": "Send", "claims": ["upload", "download"]}],
        "x-testence-ui": rules,
    }


PAGE = b"""<input type=file data-testid=picker><button data-testid=send>Send</button>
<output data-testid=message>Ready</output>
<script>
let i = 0;
document.querySelector("button").onclick = async () => {
    const input = document.querySelector("input"), file = input.files[0];
    const path = "/files/" + (++i);
    if (file) await fetch(path, {method: "POST", body: file});
    input.value = "";
    if ((await fetch(path)).ok) document.querySelector("output").textContent = "Stored " + i;
};
</script>"""

TEST = """import pytest
from testence.engine import Target

@pytest.mark.parametrize("mode", ["browser", "api", "clear", "mixed"])
@pytest.mark.testence(plan="approved.json", case_id="submit", claims=["upload","download"])
def test_send(ex, testence_api, tmp_path, mode):
    ex.goto("/")
    state = Target("testid", "message")
    picker = Target("testid", "picker")
    ex.expect_text(state, "Ready", assertion_id="a.0", claim_id="upload")
    for i in range(1, 6):
        path = tmp_path / f"private-name-{i}.txt"
        data = f"sample-{i}"
        path.write_bytes(data.encode())
        url = f"/files/{i}"
        if i == 2 and mode in ("api", "clear"):
            if mode == "clear":
                ex.upload(picker, [str(path)])
                ex.upload(picker, [])
            assert testence_api.post(url, {"data":data}).status == 201
        else:
            ex.upload(picker, [str(path)])
        if mode == "mixed" and i in (2, 3):
            # Real selection and click, but the server will reject the browser
            # upload as a duplicate. The broken UI still reports success.
            assert testence_api.post(url, {"data":data}).status == 201
        ex.click(Target("testid", "send"))
        ex.expect_text(state, f"Stored {i}", assertion_id=f"a.{i}", claim_id="upload")
        read = testence_api.get_fresh(url, headers={"X-Reader":"fixture"})
        assert read.status == 200
        ex.verify("download", {"body":data}, {"body":read.body},
                  assertion_id=f"bytes.{i}", claim_id="download")
"""


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    root = tmp_path_factory.mktemp("file-form")
    (root / "approved.json").write_text(json.dumps(plan()))
    (root / "test_send.py").write_text(TEST)
    files = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/":
                files.clear()
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(PAGE)
                return
            self.send_response(200 if self.path in files else 404)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if (
                self.headers.get("X-Reader") == "fixture"
                and self.headers.get("Pragma") == "no-cache"
            ):
                self.wfile.write(files[self.path])

        def do_POST(self):
            raw = self.rfile.read(int(self.headers["Content-Length"]))
            if self.headers.get_content_type() == "application/json":
                raw = json.loads(raw)["data"].encode()
            if self.path in files:
                self.send_error(409)
                return
            files[self.path] = raw
            self.send_response(201)
            self.end_headers()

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


def replay(project, mode):
    result = debug(project, f"test_send.py::test_send[{mode}]")
    assert result["exit_code"] == 0, result["output_tail"]
    approved = project / "approved.json"
    receipt = evaluate_ci(
        run_dir=result["run_dir"], run_id=result["run_id"], test_exit=0, ui_plan=approved
    )
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    assert sum(e["kind"] == "assertion" and e["outcome"] == "passed" for e in run.events) == 11
    return receipt, run, load_plan(approved)


@pytest.mark.parametrize(
    "mode,reason",
    [
        ("api", "missing ordered UI action upload"),
        ("clear", "unexpected test API request during reviewed UI actions"),
    ],
)
def test_correct_content_cannot_replace_the_picker(project, mode, reason):
    receipt, run, approved = replay(project, mode)
    assert receipt["final_exit"] == QUALITY_FAILURE_EXIT
    errors = ui_plan_errors(run, approved)
    assert len(errors) == 1 and "a.2:" in errors[0] and reason in errors[0]
    if mode == "clear":
        # The real replay combines two violations. The API write is
        # reported first. Isolate picker misuse in a damaged copy, which
        # must still fail review without the incriminating client write.
        remaining = [
            event
            for event in run.events
            if not (event["kind"] == "api.request" and event["method"] == "POST")
        ]
        assert len(remaining) == len(run.events) - 1
        errors = ui_plan_errors(LoadedRun.from_events(remaining), approved)
        assert len(errors) == 1 and "a.2: multiple selections on the same picker" in errors[0]


def test_api_write_between_real_selection_and_click(project):
    receipt, run, approved = replay(project, "mixed")
    errors = ui_plan_errors(run, approved)
    assert len(errors) == 2, errors
    for n in (2, 3):
        assert any(f"a.{n}:" in error and "API" in error for error in errors)
    assert receipt["final_exit"] == QUALITY_FAILURE_EXIT


def test_browser_picker_error_keeps_private_paths_out_of_evidence(tmp_path):
    from testence.dsl import Actions
    from testence.dsl.steps import StepFailed
    from testence.engine import Target
    from testence.engine.playwright_cdp import PlaywrightCdpEngine
    from testence.evidence import EvidenceWriter

    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        engine.native_page().set_content("<input type=file data-testid=picker>")
        with EvidenceWriter(tmp_path) as writer:
            actions = Actions(engine, writer, "failed-picker")
            with pytest.raises(StepFailed) as exc:
                actions.upload(Target("testid", "picker"), [str(tmp_path / "private-missing.txt")])
            assert "private-missing" not in str(exc.value)
        raw = writer.path.read_text(encoding="utf-8")
        assert "private-missing" not in raw
        end = next(row for row in map(json.loads, raw.splitlines()) if row["kind"] == "step.end")
        assert end["status"] == "fail" and end["operation"]["dispatch"] == "raised"
    finally:
        engine.stop()


def test_five_fresh_selections_are_required(project):
    receipt, run, approved = replay(project, "browser")
    assert receipt["final_exit"] == 0, receipt
    assert ui_plan_errors(run, approved) == []
    events = run.events
    starts = [
        i
        for i, e in enumerate(events)
        if e["kind"] == "step.start" and e.get("operation", {}).get("method") == "upload"
    ]
    assert len(starts) == 5
    for n, pos in enumerate(starts, 1):
        pair = events[pos : pos + 2]
        assert [e["operation"]["dispatch"] for e in pair] == ["not_called", "returned"]
        for edge in pair:
            validate_document(edge, "evidence.schema.json")
            assert "private-name" not in json.dumps(edge)
            assert f"sample-{n}" not in json.dumps(edge)

        def rejected(replacement):
            events[pos : pos + 2] = replacement
            errors = ui_plan_errors(run, approved)
            assert any(f"a.{n}:" in error for error in errors), errors
            events[pos : pos + len(replacement)] = pair

        rejected([])
        for index in (0, 1):
            partial = deepcopy(pair)
            partial[index]["operation"]["has_paths"] = 1
            rejected(partial)
        for idx, key, value in (
            (0, "worker", "foreign"),
            (0, "test", "foreign"),
            (0, "attempt_id", "foreign"),
            (0, "target", "wrong"),
            (0, "operation", {}),
            (0, "weakenings", ["fast-actionability"]),
            (1, "status", "fail"),
            (1, "operation", {**pair[1]["operation"], "dispatch": "raised"}),
            (1, "children", 1),
            (1, "children", False),
            (0, "weakenings", None),
        ):
            changed = deepcopy(pair)
            changed[idx][key] = value
            rejected(changed)
        for key, value in (
            ("has_paths", False),
            ("has_paths", 1),
            ("browser_context", "foreign"),
            ("engine_type", "foreign"),
            ("producer", "testence.dsl.steps.Actions.click"),
        ):
            changed = deepcopy(pair)
            for edge in changed:
                edge["operation"][key] = value
            rejected(changed)
    assert ui_plan_errors(run, approved) == []


@pytest.mark.parametrize(
    "change,reason",
    [("boundary", "upload requires"), ("repeat", "one upload"), ("actor", "share the result")],
)
def test_invalid_upload_plan(tmp_path, change, reason):
    document = plan()
    rule = document["x-testence-ui"]["a.2"]
    if change == "boundary":
        rule.pop("actions_after")
    elif change == "repeat":
        rule["actions"].append(rule["actions"][0])
    else:
        rule["context_from"] = "a.0"
        rule["actions"][0]["context_from"] = "a.1"
    path = tmp_path / "approved.json"
    path.write_text(json.dumps(document))
    with pytest.raises(ValueError, match=reason):
        load_plan(path)
