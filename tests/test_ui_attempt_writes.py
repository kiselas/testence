"""A test API call must belong to the worker's own active UI attempt."""

import json
import shutil
import threading
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import pytest

from testence.ci import QUALITY_FAILURE_EXIT, evaluate_ci
from testence.contracts import load_plan
from testence.debug import debug
from testence.export import LoadedRun
from testence.loopback import LoopbackHTTPServer
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors
from tests.test_ui_policy import plan

CASE = """
import pytest
from testence.engine import Target


@pytest.mark.testence_parallel
@pytest.mark.parametrize("variant", ["normal", "substitute"])
@pytest.mark.testence(plan="approved.json", case_id="save", claims=["visible", "stored"])
def test_save(ex, variant, testence_api, testence_namespace, testence_writer, monkeypatch):
    key = testence_namespace.marker
    state = "/api/state/" + key
    page = "/page/" + variant + "/" + key
    try:
        if variant == "normal":
            assert testence_api.post("/api/save", {"key":key, "id":0}).status == 201
        ex.goto(page)
        ex.click(Target("role", "button", name="Save"))
        if variant == "substitute":
            assert testence_api.get_fresh(state).status == 404
            # Simulate a bad adapter at recording time, before the manifest is written.
            emit = testence_writer.emit
            def wrong_binding(kind, *args, **fields):
                if kind == "api.request":
                    fields["proof_id"] = "proof-unrelated"
                return emit(kind, *args, **fields)
            with monkeypatch.context() as patch:
                patch.setattr(testence_writer, "emit", wrong_binding)
                assert testence_api.post("/api/save", {"key":key, "id":7}).status == 201
            ex.goto(page)
        ex.expect_text(Target("testid","message"), "Saved", claim_id="visible", assertion_id="a.visible")
        ex.verify("record", {"id":7}, testence_api.get_fresh(state).json,
                  claim_id="stored", assertion_id="a.stored")
    finally:
        testence_api.delete(state)
        assert testence_api.get_fresh(state).status == 404
"""


@pytest.fixture(scope="module", params=[1, 2], ids=["serial", "xdist"])
def observed(tmp_path_factory, request):
    root = tmp_path_factory.mktemp("attempt-writes")
    path = root / "approved.json"
    path.write_text(json.dumps(plan()))
    (root / "test_save.py").write_text(CASE)
    records = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, body, content_type="application/json", status=200):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body.encode())

        def page(self, key, normal):
            text = "Saved" if records.get(key) == 7 else "Pending"
            button = "<button>Save</button>"
            if normal:
                button = f'<form method="post" action="/submit/{key}">{button}</form>'
            self.send(f'{button}<output data-testid="message">{text}</output>', "text/html")

        def do_GET(self):
            if self.path.startswith("/page/"):
                _, _, variant, key = self.path.split("/")
                self.page(key, variant == "normal")
            elif self.path.startswith("/api/state/"):
                key = self.path.removeprefix("/api/state/")
                self.send(
                    json.dumps({"id": records.get(key)}), status=200 if key in records else 404
                )
            else:
                self.send_error(404)

        def do_POST(self):
            if self.path == "/api/save":
                values = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                records[values["key"]] = values["id"]
                self.send("{}", status=201)
            else:
                key = self.path.removeprefix("/submit/")
                assert records[key] == 0
                records[key] = 7
                self.page(key, True)

        def do_DELETE(self):
            records.pop(self.path.removeprefix("/api/state/"), None)
            self.send("{}")

    with LoopbackHTTPServer(("127.0.0.1", 0), Handler) as server:
        config = {
            "project_id": "shop",
            "base_url": f"http://127.0.0.1:{server.server_port}",
            "extra": {
                "parallel": {"enabled": True, "accounts": "isolated", "cleanup": "asserted-absence"}
            },
        }
        (root / "testence.json").write_text(json.dumps(config))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = debug(root, "test_save.py", allow_multiple=True, workers=request.param)
        finally:
            server.shutdown()
            thread.join()
    assert result["exit_code"] == 0, result.get("output_tail", result)
    assert not records
    directory = Path(result["run_dir"])
    events = load_run(directory)
    ends = [e for e in events if e["kind"] == "test.end"]
    workers = {"controller"} if request.param == 1 else {"gw0", "gw1"}
    assert len(ends) == 2 and {e["worker"] for e in ends} == workers
    # Each variant starts its own attempt counter, even on the same worker.
    assert len({(e["variant_id"], e["attempt_id"]) for e in ends}) == 2
    assert len({e["proof_id"] for e in ends}) == 2
    return directory, path


def test_misbound_write_cannot_disappear_in_a_valid_ledger(observed):
    directory, path = observed
    events = load_run(directory)
    ends = [e for e in events if e["kind"] == "test.end"]
    assert all(e["status"] == "passed" for e in ends)
    assert {e["test"]: e["assurance"] for e in ends} == {
        "test_save.py::test_save[normal]": "verified",
        "test_save.py::test_save[substitute]": "unverified",
    }
    bad = next(e for e in ends if e["test"].endswith("[substitute]"))
    assert "test API request belongs to a different attempt" in bad["assurance_reasons"]
    assert not any(e["kind"] == "ledger.damage" for e in events)
    writes = [e for e in events if e["kind"] == "api.request" and e["method"] == "POST"]
    assert len(writes) == 2 and writes[0]["url"] == writes[1]["url"]
    assert sum(e["proof_id"] == "proof-unrelated" for e in writes) == 1
    receipt = evaluate_ci(run_dir=directory, run_id=directory.name, test_exit=0, ui_plan=path)
    assert receipt["final_exit"] == QUALITY_FAILURE_EXIT, receipt["quality"]["errors"]
    errors = receipt["quality"]["errors"]
    assert sorted(errors) == sorted(
        [
            "unverified proof: test_save.py::test_save[substitute]",
            "test_save.py::test_save[substitute]: test API write does not match the active UI attempt",
        ]
    )


@pytest.mark.parametrize("binding", ["missing", "foreign", "correct"])
def test_write_stays_with_its_attempt_and_neighbors_can_prepare(observed, binding):
    directory, path = observed
    run = LoadedRun.from_events(load_run(directory))
    normal, broken = [
        [e for e in run.events if e.get("test", "").endswith(f"[{variant}]")]
        for variant in ("normal", "substitute")
    ]
    first, second = [
        next(e for e in rows if e["kind"] == "test.start") for rows in (normal, broken)
    ]
    post = next(e for e in broken if e["kind"] == "api.request" and e["method"] == "POST")
    if binding == "missing":
        del post["proof_id"]
    else:
        post["proof_id"] = first["proof_id"] if binding == "foreign" else second["proof_id"]
    if first["worker"] != second["worker"]:
        # A possible merge order, preserving both worker sequences. Both
        # submissions are open when the bad write names the other worker.
        # The good worker prepares while the broken worker's window is open.
        cut = broken.index(post)
        edge = next(
            i + 1
            for i, e in enumerate(normal)
            if e["kind"] == "step.end" and e.get("operation", {}).get("method") == "click"
        )
        merged = iter(broken[:cut] + normal[:edge] + broken[cut:] + normal[edge:])
        run.events = [next(merged) if e.get("test") else e for e in run.events]
    approved = load_plan(path)
    errors = ui_plan_errors(run, approved)
    assert len(errors) == 1 and "[substitute]" in errors[0]
    if binding == "correct":
        assert "a.visible: unexpected test API request" in errors[0]
        assert "(api.request #2 in attempt)" in errors[0]
    else:
        assert "test API write does not match the active UI attempt" in errors[0]
    # Unbound harness calls before test.start and after test.end are not
    # the test's own writes, even on a reused worker.
    harness = dict(kind="api.request", worker=second["worker"], method="POST")
    run.events = [harness, *run.events, harness.copy()]
    assert ui_plan_errors(run, approved) == errors


def test_identical_button_on_other_worker_cannot_supply_a_missing_click(observed):
    directory, path = observed
    run = LoadedRun.from_events(load_run(directory))
    clicks = [e for e in run.events if e.get("operation", {}).get("method") == "click"]
    assert len(clicks) == 4 and len({e["target"] for e in clicks if e["kind"] == "step.start"}) == 1
    for event in clicks:
        if event["test"].endswith("[normal]"):
            run.events.remove(event)
    errors = ui_plan_errors(run, load_plan(path))
    assert len(errors) == 2
    assert any("[normal] / a.visible: missing ordered UI action click" in e for e in errors)
    assert any("[substitute]: test API write does not match" in e for e in errors)


def test_dropped_write_is_rejected_by_the_ledger_check(observed, tmp_path):
    directory, path = observed
    copy = tmp_path / directory.name
    shutil.copytree(directory, copy)
    for ledger in copy.glob("run*.jsonl"):
        lines = ledger.read_bytes().splitlines(keepends=True)
        kept = [row for row in lines if json.loads(row).get("proof_id") != "proof-unrelated"]
        if len(kept) != len(lines):
            assert len(kept) == len(lines) - 1
            ledger.write_bytes(b"".join(kept))
            break
    else:
        pytest.fail("No client write to remove")
    receipt = evaluate_ci(run_dir=copy, run_id=directory.name, test_exit=0, ui_plan=path)
    assert receipt["final_exit"] == QUALITY_FAILURE_EXIT
    assert "run has integrity errors" in receipt["quality"]["errors"]
