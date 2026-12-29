"""Only browser submissions may confirm both devices in the reviewed window."""

import json
import threading
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from testence.ci import QUALITY_FAILURE_EXIT, evaluate_ci
from testence.debug import debug
from testence.loopback import LoopbackHTTPServer
from testence.metrics import load_run
from tests.test_ui_contexts import doc

# Each variant uses a fresh record. The right check covers both clicks after
# "right", while the left check covers just the click after its context source.
VARIANTS = ("clean", "after-anchor", "after-left", "between", "after-right", "no-right")
CASE = """
import pytest
from testence.engine import Target


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.testence(plan="pair.json", case_id="confirm", claims=["both", "stored"])
def test_pair(ex, testence_api, variant):
    left = ex.engine
    right = left.sibling()
    state = Target("testid", "state")
    button = Target("testid", "confirm")
    api = "/api/" + variant
    page = "/page/" + variant
    try:
        ex.record_browser_context()
        ex.goto(page + "/left")
        ex.expect_text(state, "Left", assertion_id="left", claim_id="both")
        # Legal preparation even though one context has already been observed.
        assert testence_api.post(api + "/setup", {}).status == 201
        ex.engine = right
        ex.goto(page + "/right")
        ex.expect_text(state, "Right", assertion_id="right", claim_id="both")
        assert testence_api.get_fresh(api).json == []
        if variant == "after-anchor":
            assert testence_api.post(api + "/left", {}).status == 201

        ex.engine = left
        ex.click(button)
        if variant == "after-left":
            assert testence_api.post(api + "/left", {}).status == 201
        if variant in ("after-anchor", "after-left"):
            ex.goto(page + "/left")
        ex.expect_text(state, "Left done", assertion_id="sent", claim_id="both")
        assert testence_api.get_fresh(api).json == ["left"]

        ex.engine = right
        if variant == "between":
            assert testence_api.post(api + "/right", {}).status == 201
        if variant != "no-right":
            ex.click(button)
        if variant in ("after-right", "no-right"):
            assert testence_api.post(api + "/right", {}).status == 201
        if variant in ("between", "after-right", "no-right"):
            ex.goto(page + "/right")
        ex.expect_text(state, "Right done", assertion_id="received", claim_id="both")
        ex.verify("both confirmed", {"actors": ["left", "right"]},
                  {"actors": testence_api.get_fresh(api).json}, assertion_id="saved", claim_id="stored")
    finally:
        ex.engine = left
        right.stop()
"""


def test_api_confirmation_cannot_pass_as_a_second_device(tmp_path):
    reviewed = doc()
    reviewed["claims"].append(dict(id="stored", statement="Both saved in order", oracles=["api"]))
    reviewed["scenarios"][0]["claims"].append("stored")
    reviewed["assertions"].append(dict(id="saved", claim_id="stored", oracle="api"))
    plan = tmp_path / "pair.json"
    plan.write_text(json.dumps(reviewed))
    (tmp_path / "test_pair.py").write_text(f"VARIANTS = {VARIANTS!r}\n" + CASE)
    records = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, body, content_type, status=200):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body.encode())))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body.encode())

        def page(self, variant, actor):
            label = actor.title()
            if actor in dict(records.get(variant, [])):
                label += " done"
            # One inert button on the broken forms. Only an API write and
            # reload can produce its visible confirmation.
            broken = (
                ("after-anchor", "after-left")
                if actor == "left"
                else ("between", "after-right", "no-right")
            )
            button = '<button data-testid="confirm">Confirm</button>'
            if variant not in broken:
                button = f'<form method="post" action="/submit/{variant}/{actor}">{button}</form>'
            self.send(f'<output data-testid="state">{label}</output>{button}', "text/html")

        def do_GET(self):
            if self.path.startswith("/page/"):
                _, _, variant, actor = self.path.split("/")
                self.page(variant, actor)
            elif self.path.startswith("/api/"):
                rows = records[self.path.removeprefix("/api/")]
                self.send(json.dumps([actor for actor, _ in rows]), "application/json")
            else:
                self.send_error(404)

        def do_POST(self):
            # Closing the connection with an unread POST body can reset it on macOS.
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            _, source, variant, actor = self.path.split("/")
            if source == "api":
                assert json.loads(body) == {}
            if actor == "setup":
                records[variant] = []
            else:
                records[variant].append((actor, source))
            if source == "submit":
                self.page(variant, actor)
            else:
                self.send("{}", "application/json", 201)

    with LoopbackHTTPServer(("127.0.0.1", 0), Handler) as server:
        config = {"project_id": "audit", "base_url": f"http://127.0.0.1:{server.server_port}"}
        (tmp_path / "testence.json").write_text(json.dumps(config))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = debug(tmp_path, "test_pair.py", allow_multiple=True, browser_reuse=True)
        finally:
            server.shutdown()
            thread.join()
    assert result["exit_code"] == 0, result["output_tail"]
    events = load_run(Path(result["run_dir"]))
    ends = [e for e in events if e["kind"] == "test.end"]
    assert len(ends) == len(VARIANTS)
    assert all(e["status"] == "passed" and e["assurance"] == "verified" for e in ends)
    for variant in VARIANTS:
        assert records[variant] == [
            ("left", "api" if variant in ("after-anchor", "after-left") else "submit"),
            ("right", "api" if variant in ("between", "after-right", "no-right") else "submit"),
        ]
    receipt = evaluate_ci(
        run_dir=result["run_dir"], run_id=result["run_id"], test_exit=0, ui_plan=plan
    )
    assert receipt["final_exit"] == QUALITY_FAILURE_EXIT
    errors = receipt["quality"]["errors"]
    assert len(errors) == 6, errors
    for variant, aid, ordinal in (
        ("after-anchor", "received", 3),
        ("after-left", "sent", 3),
        ("after-left", "received", 3),
        ("between", "received", 4),
        ("after-right", "received", 4),
    ):
        assert any(
            error.endswith(
                f"[{variant}] / {aid}: unexpected test API request during reviewed UI actions"
                f" (api.request #{ordinal} in attempt)"
            )
            for error in errors
        ), errors
    assert any(
        "[no-right] / received: missing ordered UI action click after right and before check"
        " in the browser context of right" in error
        for error in errors
    ), errors
