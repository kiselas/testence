"""The narrow MCP server (product review 2026-09-28, P1-3).

An agent that could not drive Testence from its own tool loop had to shell out and parse
text. ``testence mcp`` gives it the nine calls the write-and-prove loop needs, over
stdio, with page text redacted and nothing but protocol on stdout.
"""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from testence.evidence import RUN_ID_ENV
from testence.mcp import PROTOCOL_VERSIONS, TOOLS, McpServer
from tests.mock_app import MockApp

ROOT = Path(__file__).parents[1]


def _call(server: McpServer, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    reply = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments or {}},
        }
    )
    assert reply is not None and "result" in reply, reply
    return reply["result"]


def _payload(result: dict[str, Any]) -> Any:
    assert not result["isError"], result["content"][0]["text"]
    return json.loads(result["content"][0]["text"])


@pytest.mark.parametrize("timeout", [0, -1, True, "1", 1.5, None, 901])
def test_invalid_run_deadlines_are_rejected_before_launch(tmp_path, monkeypatch, timeout):
    def forbidden(*args, **kwargs):
        pytest.fail("invalid deadline must not launch a process")

    monkeypatch.setattr("testence._process.run_owned", forbidden)
    result = _call(McpServer(tmp_path), "testence_run", {"timeout_s": timeout})
    assert result["isError"]
    assert "timeout_s must be an integer between 1 and 900" in result["content"][0]["text"]


def test_run_timeout_returns_partial_evidence_as_an_error(tmp_path, monkeypatch):
    monkeypatch.setenv("TESTENCE_PASSWORD", "synthetic-deadline-secret")
    monkeypatch.setattr("testence.evidence.new_run_id", lambda: "r-deadline")
    run_dir = tmp_path / "runs" / "r-deadline"
    run_dir.mkdir(parents=True)

    def timeout(*args, **kwargs):
        from testence._process import CommandResult

        return CommandResult(None, "partial stdout synthetic-deadline-secret", "", True)

    monkeypatch.setattr("testence._process.run_owned", timeout)
    result = _call(McpServer(tmp_path), "testence_run", {"timeout_s": 1})
    assert result["isError"]
    payload = json.loads(result["content"][0]["text"])
    assert payload["timed_out"] is True
    assert payload["run_dir"] == "runs/r-deadline"
    assert payload["exit_code"] is None
    assert "partial stdout" in payload["output_tail"]
    assert "synthetic-deadline-secret" not in result["content"][0]["text"]
    assert payload["summary"]["run_status"] == "incomplete"


def test_real_run_deadline_preserves_incomplete_ledger_and_stops_pytest_children(tmp_path):
    from tests.test_owned_process import TREE, assert_listener_stopped

    (tmp_path / "tree.py").write_text(TREE, encoding="utf-8")
    (tmp_path / "testence.json").write_text("{}", encoding="utf-8")
    (tmp_path / "test_hang.py").write_text(
        "import subprocess, sys, time\n"
        "def test_hang(testence_writer):\n"
        "    testence_writer.emit('note', test='test_hang', text='synthetic deadline entered')\n"
        "    subprocess.Popen([sys.executable, 'tree.py', '2', 'timeout'])\n"
        "    print('synthetic deadline entered', flush=True)\n"
        "    time.sleep(600)\n",
        encoding="utf-8",
    )
    server = McpServer(tmp_path)
    result = _call(server, "testence_run", {"pytest_args": ["test_hang.py", "-s"], "timeout_s": 8})
    assert result["isError"], result
    payload = json.loads(result["content"][0]["text"])
    assert payload["timed_out"] and payload["exit_code"] is None
    assert payload["summary"]["run_status"] == "incomplete"
    assert "synthetic deadline entered" in payload["output_tail"]
    ledger = tmp_path / payload["run_dir"] / "run.jsonl"
    events = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    assert any(event.get("text") == "synthetic deadline entered" for event in events)
    assert not any(event["kind"] == "run.end" for event in events)
    for depth in range(3):
        port, _pid = json.loads((tmp_path / f"port-{depth}.json").read_text())
        assert_listener_stopped(port)
    inspected = _payload(_call(server, "testence_inspect", {"run_dir": payload["run_dir"]}))
    assert inspected["run_status"] == "incomplete"


def test_initialize_negotiates_a_known_protocol_version(tmp_path):
    server = McpServer(tmp_path)
    for asked, expected in (("2024-11-05", "2024-11-05"), ("1999-01-01", PROTOCOL_VERSIONS[0])):
        reply = server.handle(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": asked},
            }
        )
        assert reply is not None
        assert reply["result"]["protocolVersion"] == expected
        assert reply["result"]["serverInfo"]["name"] == "testence"
        assert "tools" in reply["result"]["capabilities"]


def test_notifications_are_never_answered_and_bad_requests_are_errors(tmp_path):
    server = McpServer(tmp_path)
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert server.handle({"jsonrpc": "2.0", "id": 2, "method": "ping"})["result"] == {}  # type: ignore[index]
    unknown = server.handle({"jsonrpc": "2.0", "id": 3, "method": "resources/list"})
    assert unknown is not None and unknown["error"]["code"] == -32601
    invalid = server.handle({"id": 4, "method": "ping"})
    assert invalid is not None and invalid["error"]["code"] == -32600


def test_the_tools_have_schemas(tmp_path):
    reply = McpServer(tmp_path).handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert reply is not None
    names = [tool["name"] for tool in reply["result"]["tools"]]
    assert names == [tool["name"] for tool in TOOLS]
    assert len(names) == 13 and all(name.startswith("testence_") for name in names)
    for tool in TOOLS:
        assert tool["description"] and tool["inputSchema"]["type"] == "object"


def test_serve_answers_line_by_line_and_survives_garbage(tmp_path):
    lines = [
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}),
        "",
        "{this is not json",
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
    ]
    out = io.StringIO()
    McpServer(tmp_path).serve(io.StringIO("\n".join(lines) + "\n"), out)
    replies = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [reply.get("id") for reply in replies] == [1, None, 2]
    assert replies[1]["error"]["code"] == -32700


def test_tool_failures_are_results_the_agent_can_read(tmp_path):
    def no_browser(_settings: Any) -> Any:
        pytest.fail("a rejected call must not start a browser")

    server = McpServer(tmp_path, engine_factory=no_browser)
    unknown = _call(server, "testence_nothing")
    assert unknown["isError"] and "unknown tool" in unknown["content"][0]["text"]
    outside = _call(server, "testence_inspect", {"run_dir": str(tmp_path.parent)})
    assert outside["isError"] and "inside the project" in outside["content"][0]["text"]
    missing = _call(server, "testence_inspect", {"run_dir": "runs/r-none"})
    assert missing["isError"] and "cannot inspect" in missing["content"][0]["text"]
    bad = _call(server, "testence_click", {"target": {"kind": "xpath", "value": "//a"}})
    assert bad["isError"] and "target.kind must be one of" in bad["content"][0]["text"]
    args = _call(server, "testence_run", {"pytest_args": "-q"})
    assert args["isError"] and "list of strings" in args["content"][0]["text"]


@pytest.mark.parametrize("params", [[], ["bad"], "bad", 7, True, None])
def test_invalid_params_do_not_break_the_protocol_stream(tmp_path, params):
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params},
        {"jsonrpc": "2.0", "id": 2, "method": "ping"},
    ]
    out = io.StringIO()
    McpServer(tmp_path).serve(io.StringIO("\n".join(map(json.dumps, messages))), out)
    replies = [json.loads(line) for line in out.getvalue().splitlines()]
    assert replies[0]["error"]["code"] == -32602
    assert replies[1]["result"] == {}


def test_absolute_run_paths_cannot_escape_through_parent_segments(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    server = McpServer(project)
    outside = str(project / ".." / "outside")
    result = _call(server, "testence_inspect", {"run_dir": outside})
    assert result["isError"] and "inside the project" in result["content"][0]["text"]


def test_all_result_fields_and_errors_are_redacted(explorer, monkeypatch):
    server, _ = explorer
    secret = "synthetic-mcp-password"
    monkeypatch.setenv("TESTENCE_PASSWORD", secret)
    page = _payload(_call(server, "testence_snapshot"))
    server._engine.current_url = lambda: f"http://app.test/?token={secret}"
    clicked = _call(server, "testence_click", {"target": {"kind": "text", "value": secret}})
    assert secret not in clicked["content"][0]["text"]
    assert _payload(clicked)["url"].startswith("http://app.test/")
    assert page["elements"]

    def fail(_target):
        raise RuntimeError(f"the page exposed {secret}")

    server._engine.click = fail
    failed = _call(server, "testence_click", {"target": {"kind": "text", "value": "Save"}})
    assert failed["isError"]
    assert secret not in failed["content"][0]["text"]
    assert "RuntimeError" in failed["content"][0]["text"]


def test_invalid_redaction_configuration_does_not_expose_error_details(tmp_path):
    (tmp_path / "testence.json").write_text(
        json.dumps({"evidence": {"redact": {"pii": ["synthetic-secret-invalid-kind"]}}}),
        encoding="utf-8",
    )
    result = _call(McpServer(tmp_path), "testence_snapshot")
    assert result["isError"]
    assert "synthetic-secret-invalid-kind" not in result["content"][0]["text"]
    assert "redaction configuration" in result["content"][0]["text"]


def test_a_password_field_keeps_its_usable_target(explorer):
    server, _ = explorer
    _payload(_call(server, "testence_snapshot"))
    server._engine.candidate_elements = lambda: [
        {"target": {"kind": "role", "value": "textbox", "name": "Password"}}
    ]
    element = _payload(_call(server, "testence_snapshot"))["elements"][0]
    assert element["target"] == {"kind": "role", "value": "textbox", "name": "Password"}
    assert element["python"] == "Target('role', 'textbox', name='Password')"


class _FakeEngine:
    def __init__(self, _settings: Any) -> None:
        self.calls: list[tuple[str, Any]] = []

    def start(self) -> None:
        self.calls.append(("start", None))

    def stop(self) -> None:
        self.calls.append(("stop", None))

    def goto(self, url: str) -> None:
        self.calls.append(("goto", url))

    def settle(self, _timeout_ms: int = 0) -> bool:
        return True

    def current_url(self) -> str:
        return "http://app.test/widgets"

    def aria_snapshot(self) -> str:
        return '- heading "Widgets"\n- text: api key sk-live-abcdef1234567890abcdef'

    def candidate_elements(self) -> list[dict[str, Any]]:
        role = {"kind": "role", "value": "button", "name": "Save"}
        return [
            {"target": role},
            {"target": dict(role)},  # a duplicate is listed once
            {"target": {"kind": "role", "value": "button", "name": "Delete"}},
            {"target": {"kind": "css", "value": "#name", "name": None}},
        ]

    def count(self, target: Any) -> int:
        return 2 if target.name == "Delete" else 1

    def click(self, target: Any) -> None:
        self.calls.append(("click", target.describe()))

    def fill(self, target: Any, value: str) -> None:
        self.calls.append(("fill", (target.describe(), value)))


@pytest.fixture
def explorer(tmp_path):
    engines: list[_FakeEngine] = []

    def factory(settings: Any) -> _FakeEngine:
        engines.append(_FakeEngine(settings))
        return engines[-1]

    server = McpServer(tmp_path, engine_factory=factory)
    yield server, engines
    server.close()


def test_a_snapshot_lists_targets_with_their_uniqueness(explorer):
    server, engines = explorer
    result = _payload(_call(server, "testence_snapshot", {"url": "/widgets"}))
    assert ("goto", "/widgets") in engines[0].calls
    assert result["url"] == "http://app.test/widgets"
    by_python = {element["python"]: element for element in result["elements"]}
    assert set(by_python) == {
        "Target('role', 'button', name='Save')",
        "Target('role', 'button', name='Delete')",
        "Target('css', '#name')",
    }
    assert by_python["Target('role', 'button', name='Save')"]["unique"] is True
    assert by_python["Target('role', 'button', name='Delete')"]["unique"] is False
    assert by_python["Target('role', 'button', name='Delete')"]["matches"] == 2


def test_components_only_does_not_enumerate_targets(explorer, monkeypatch):
    server, _ = explorer

    def unexpected(*args):
        pytest.fail("component-only discovery cannot enumerate or count Targets")

    monkeypatch.setattr(_FakeEngine, "candidate_elements", unexpected)
    monkeypatch.setattr(_FakeEngine, "count", unexpected)
    monkeypatch.setattr(
        _FakeEngine,
        "eval_js",
        lambda *_: [
            {"kind": "koobiq.select", "name": "Mode"},
            {"kind": "koobiq.select", "name": "Mode"},
            {"kind": "react_select.single", "name": "", "input_id": "react-select-4-input"},
        ],
        raising=False,
    )
    result = _payload(_call(server, "testence_snapshot", {"components_only": True}))
    assert result["components_only"] and not result["elements"]
    assert "Widgets" in result["aria"]
    assert len(result["components"]) == 3
    assert all("duplicate" in c["review"][0] for c in result["components"][:2])
    assert [c["hint_occurrences"] for c in result["components"][:2]] == [2, 2]
    assert "ID only" in result["components"][2]["review"][0]
    assert _call(server, "testence_snapshot", {"components_only": "true"})["isError"]


def test_page_text_is_redacted_before_the_agent_sees_it(explorer):
    server, _ = explorer
    result = _payload(_call(server, "testence_snapshot"))
    assert "sk-live-abcdef1234567890abcdef" not in result["aria"]
    assert "Widgets" in result["aria"]


def test_click_and_fill_drive_one_browser_and_do_not_echo_values(explorer):
    server, engines = explorer
    fill = _call(
        server,
        "testence_fill",
        {"target": {"kind": "label", "value": "Name"}, "value": "hunter2-secret"},
    )
    assert "hunter2-secret" not in fill["content"][0]["text"]
    assert _payload(fill)["characters"] == 14
    clicked = _payload(
        _call(
            server,
            "testence_click",
            {"target": {"kind": "role", "value": "button", "name": "Save"}},
        )
    )
    assert "role='button'" in clicked["clicked"]
    assert len(engines) == 1 and [c[0] for c in engines[0].calls].count("start") == 1


_NEAR_MISS = "no element matches; similar: button \"Save draft\" (Target('role', 'button', name='Save draft'))"
_CALL_LOG = (
    "Locator.click: Timeout 2000ms exceeded.\n"
    "Call log:\n"
    '  - waiting for get_by_role("button", name="Save")'
)


def test_a_failed_click_answers_like_the_step_it_tries(explorer):
    """It used to return only the first line of the engine's exception: no match count,
    no similar targets, no call log, which an ``ex.click`` failure prints."""
    server, _ = explorer
    _call(server, "testence_snapshot")

    def time_out(_target: Any) -> None:
        raise TimeoutError(_CALL_LOG)

    server._engine.click = time_out
    server._engine.describe_matches = lambda _target: _NEAR_MISS
    result = _call(
        server, "testence_click", {"target": {"kind": "role", "value": "button", "name": "Save"}}
    )
    assert result["isError"]
    answer = json.loads(result["content"][0]["text"])
    assert answer["target"] == "role='button' name='Save'"
    assert answer["matches"] == _NEAR_MISS
    assert answer["error"].startswith(f"step failed: click role='button' name='Save': {_NEAR_MISS}")
    assert "waiting for get_by_role" in answer["error"]


def test_a_failed_fill_never_echoes_the_value(explorer):
    server, _ = explorer
    _call(server, "testence_snapshot")
    secret = "hunter2-secret"

    def reject(_target: Any, value: str) -> None:
        raise RuntimeError(f'Locator.fill: element is not editable\n  - fill("{value}") on {value}')

    server._engine.fill = reject
    result = _call(
        server, "testence_fill", {"target": {"kind": "label", "value": "Name"}, "value": secret}
    )
    assert result["isError"]
    text = result["content"][0]["text"]
    assert secret not in text
    assert "<value>" in text and "not editable" in text


@pytest.mark.parametrize(
    ("tool", "arguments", "message"),
    [
        (
            "testence_click",
            {"targett": {"kind": "text", "value": "Save"}},
            "unknown argument 'targett'; expected: target, settle",
        ),
        (
            "testence_click",
            {"target": {"kind": "text", "value": "Save", "colour": "red"}},
            "target has no field 'colour'",
        ),
        (
            "testence_click",
            {
                "target": {
                    "kind": "text",
                    "value": "Save",
                    "within": {"kind": "css", "value": "form", "id": 1},
                }
            },
            "target has no field 'id'",
        ),
        (
            "testence_click",
            {"target": {"kind": "text", "value": "Save", "nth": "1"}},
            "target.nth must be an integer",
        ),
        (
            "testence_click",
            {"target": {"kind": "text", "value": "Save", "exact": 1}},
            "target.exact must be a boolean",
        ),
        ("testence_snapshot", {"limit": "5"}, "limit must be an integer between 1 and 200"),
        ("testence_snapshot", {"limit": 500}, "limit must be an integer between 1 and 200"),
        ("testence_snapshot", {"url": 7}, "url must be a string"),
        ("testence_doctor", {"target": "yes"}, "target must be a boolean"),
        (
            "testence_debug",
            {"node": "t.py::x", "workers": True},
            "workers must be an integer between 1 and 16",
        ),
        ("testence_debug", {}, "node is required"),
        ("testence_run", {"pytest_args": ["-q", 3]}, "pytest_args[1] must be a string"),
        ("testence_status", {"verbose": True}, "unknown argument 'verbose'; expected: none"),
        (
            "testence_inspect",
            {"run_dir": "runs/r-1", "format": "json"},
            "unknown argument 'format'",
        ),
    ],
)
def test_arguments_are_held_to_the_tool_schema(tmp_path, tool, arguments, message):
    """A misspelt key was ignored and a wrong type failed deep inside the tool, or not at
    all; both are named now, before anything starts."""

    def no_browser(_settings: Any) -> Any:
        pytest.fail("a rejected call must not start a browser")

    result = _call(McpServer(tmp_path, engine_factory=no_browser), tool, arguments)
    assert result["isError"], result
    assert message in result["content"][0]["text"]


def test_every_tool_schema_rejects_undeclared_keys():
    for tool in TOOLS:
        assert tool["inputSchema"]["additionalProperties"] is False, tool["name"]


def test_a_failed_doctor_is_an_error_result(tmp_path, monkeypatch):
    """``ok: false`` came back as a success, so a client that only looks at isError read
    a broken runtime as a healthy one."""
    checks = [
        {"name": "python", "ok": True, "detail": "3.12"},
        {"name": "browser", "ok": False, "detail": "cannot launch"},
    ]
    monkeypatch.setattr(
        "testence.application.doctor", lambda *_a, **_k: {"ok": False, "checks": checks}
    )
    failed = _call(McpServer(tmp_path), "testence_doctor")
    assert failed["isError"]
    assert json.loads(failed["content"][0]["text"])["checks"] == checks

    monkeypatch.setattr(
        "testence.application.doctor", lambda *_a, **_k: {"ok": True, "checks": checks[:1]}
    )
    assert _payload(_call(McpServer(tmp_path), "testence_doctor"))["ok"] is True


def test_ws_wait_live_ignores_stale_and_unrelated_frames(tmp_path):
    from tests.ws_app import WsApp

    with WsApp() as app:
        (tmp_path / "testence.json").write_text(
            json.dumps({"base_url": app.base_url, "auth": "none"}), encoding="utf-8"
        )
        server = McpServer(tmp_path)
        try:
            _payload(_call(server, "testence_snapshot", {"url": "/", "settle": False}))
            app.wait_for_clients(1)
            message = '42/tasks,["updated",{"id":9,"note":"synthetic-private"}]'
            app.push(message)
            assert server._session().wait_for_ws("synthetic-private", timeout_ms=2000)
            mark = _payload(_call(server, "testence_ws_mark"))["mark"]
            args = {
                "mark": mark,
                "path": "/socket.io/",
                "event": "updated",
                "namespace": "/tasks",
                "fields": {"id": 9},
            }
            app.push('42/tasks,["updated",{"id":90}]')
            app.push('42["updated",{"id":9}]')
            miss = _call(server, "testence_wait_ws", {**args, "timeout_ms": 120})
            assert miss["isError"] and json.loads(miss["content"][0]["text"])["error"] == "timeout"
            app.push(message)
            hit = _call(server, "testence_wait_ws", args)
            assert _payload(hit)["received"] is True
            assert "synthetic-private" not in str([miss, hit])
            assert mark not in str([miss, hit])
        finally:
            server.close()


def test_closing_stops_the_browser(explorer):
    server, engines = explorer
    _call(server, "testence_snapshot")
    server.close()
    assert engines[0].calls[-1] == ("stop", None)


SUITE = """
def test_it_runs(testence_writer):
    assert testence_writer.run_id
"""


def test_run_inspect_and_suggest_work_on_a_real_run(tmp_path):
    (tmp_path / "test_tiny.py").write_text(SUITE.lstrip(), encoding="utf-8")
    (tmp_path / "testence.json").write_text("{}", encoding="utf-8")
    server = McpServer(tmp_path)
    ran = _payload(_call(server, "testence_run", {"pytest_args": ["test_tiny.py", "-q"]}))
    assert ran["exit_code"] == 0 and ran["run_dir"].startswith("runs/r-")
    assert ran["summary"]["execution"] == {"passed": 1}
    assert ran["summary"]["profile"]["schema"] == "testence/profile/1"
    inspected = _payload(_call(server, "testence_inspect", {"run_dir": ran["run_dir"]}))
    assert inspected["profile"] == ran["summary"]["profile"]
    assert inspected["tests"] == 1
    suggested = _payload(_call(server, "testence_oracle_suggest", {"run_dir": ran["run_dir"]}))
    assert suggested["candidates"] == [] and suggested["warnings"]


def test_the_cli_speaks_only_protocol_on_stdout(tmp_path):
    env = os.environ.copy()
    env.pop(RUN_ID_ENV, None)
    env["PYTHONPATH"] = str(ROOT / "src")
    requests = "\n".join(
        json.dumps(message)
        for message in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "testence_inspect", "arguments": {"run_dir": "runs/none"}},
            },
        )
    )
    completed = subprocess.run(
        [sys.executable, "-m", "testence.cli", "mcp", "--project", str(tmp_path)],
        input=requests + "\n",
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    replies = [json.loads(line) for line in completed.stdout.splitlines()]
    assert [reply["id"] for reply in replies] == [1, 2, 3]
    assert len(replies[1]["result"]["tools"]) == 13
    assert replies[2]["result"]["isError"] is True


def test_exploring_a_real_page(tmp_path, monkeypatch):
    """A real browser: the login page's controls come back as Targets that work."""
    (tmp_path / "testence.json").write_text('{"auth": "none"}', encoding="utf-8")
    monkeypatch.setenv("TESTENCE_DEBUG_PORT", "0")
    with MockApp() as app:
        monkeypatch.setenv("TESTENCE_BASE_URL", app.base_url)
        server = McpServer(tmp_path)
        try:
            page = _payload(_call(server, "testence_snapshot", {"url": "/login"}))
            targets = {element["python"]: element for element in page["elements"]}
            button = targets["Target('role', 'button', name='Sign in')"]
            assert button["unique"] is True
            assert "Sign in" in page["aria"]
            # A near miss answers as a failed ex.click would: nothing matched, and the
            # target that addresses the button with a similar name.
            missed = _call(
                server,
                "testence_click",
                {"target": {"kind": "role", "value": "button", "name": "Sign"}},
            )
            assert missed["isError"]
            miss = json.loads(missed["content"][0]["text"])
            assert miss["error"].startswith("step failed: click role='button' name='Sign'")
            assert "Target('role', 'button', name='Sign in')" in miss["matches"]
            assert "Call log" in miss["error"]
            _payload(
                _call(
                    server,
                    "testence_fill",
                    {"target": {"kind": "label", "value": "Email"}, "value": "demo@example.test"},
                )
            )
            _payload(
                _call(
                    server,
                    "testence_click",
                    {"target": {"kind": "role", "value": "button", "name": "Sign in"}},
                )
            )
        finally:
            server.close()


@pytest.mark.parametrize("language", ["en", "ru"])
def test_the_documented_tool_table_lists_every_tool_the_server_offers(language):
    """docs/*/mcp.md said "the seven tools" after testence_status and testence_debug
    made nine, so a client author could not find two of them."""
    root = Path(__file__).resolve().parents[1]
    page = (root / "docs" / language / "mcp.md").read_text(encoding="utf-8")
    documented = re.findall(r"^\| `(testence_[a-z_]+)` \|", page, re.MULTILINE)
    assert sorted(documented) == sorted(tool["name"] for tool in TOOLS)


def test_wait_delegates_validated_conditions_and_reports_elapsed(explorer, monkeypatch):
    import testence.engine.conditions as conditions

    server, _ = explorer
    seen = []
    monkeypatch.setattr(conditions, "validate_wait", lambda **kw: seen.append(("validate", kw)))
    monkeypatch.setattr(
        conditions, "wait_for", lambda engine, target, **kw: seen.append((target, kw))
    )
    result = _payload(
        _call(
            server,
            "testence_wait",
            {
                "target": {"kind": "role", "value": "button", "name": "Save"},
                "state": "text",
                "text": "Ready",
                "timeout_ms": 123,
            },
        )
    )
    assert result["satisfied"] and result["elapsed_ms"] >= 0
    assert seen[0] == ("validate", {"state": "text", "text": "Ready", "timeout_ms": 123})
    assert seen[1][0].name == "Save" and seen[1][1] == seen[0][1]


def test_view_wait_checks_schema_before_launch_and_does_not_echo_values(explorer):
    server, engines = explorer
    for checks in [[], [{"css": "#missing", "count": 0}], [{"css": "a", "texts": [False]}]]:
        assert _call(server, "testence_wait_view", {"checks": checks})["isError"]
    assert not engines


def test_view_wait_live_reports_exact_result_and_redacts_timeout(tmp_path):
    from tests.ws_app import WsApp

    with WsApp() as app:
        (tmp_path / "testence.json").write_text(
            json.dumps({"base_url": app.base_url, "auth": "none"}), encoding="utf-8"
        )
        server = McpServer(tmp_path)
        try:
            _payload(_call(server, "testence_snapshot", {"url": "/raw", "settle": False}))
            app.wait_for_clients(1)
            assert app.push("ready") == 1
            checks = [{"css": "#log li", "texts": ["ready"]}, {"css": "#log", "count": 1}]
            ok = _payload(_call(server, "testence_wait_view", {"checks": checks}))
            assert ok["satisfied"] and ok["elapsed_ms"] >= 0
            miss = _call(
                server,
                "testence_wait_view",
                {"checks": [{"css": "li", "text": "synthetic-private"}], "timeout_ms": 100},
            )
            assert miss["isError"] and "synthetic-private" not in str(miss)
            assert json.loads(miss["content"][0]["text"])["error"] == "timeout"
        finally:
            server.close()


def test_wait_rejects_bad_condition_before_opening_browser(explorer):
    server, engines = explorer
    result = _call(
        server,
        "testence_wait",
        {"target": {"kind": "text", "value": "Save"}, "state": "count", "text": "wrong"},
    )
    assert result["isError"] and not engines
    assert json.loads(result["content"][0]["text"])["elapsed_ms"] >= 0


def test_wait_distinguishes_timeout_from_engine_failure(explorer, monkeypatch):
    import testence.engine.conditions as conditions

    server, _ = explorer
    target = {"kind": "text", "value": "Save"}

    def fail(_engine, _target, **_kwargs):
        raise AssertionError("condition never held")

    monkeypatch.setattr(conditions, "wait_for", fail)
    timeout = _call(server, "testence_wait", {"target": target})
    assert timeout["isError"]
    assert json.loads(timeout["content"][0]["text"])["error"] == "timeout"

    def broken(_engine, _target, **_kwargs):
        raise RuntimeError("browser disconnected")

    monkeypatch.setattr(conditions, "wait_for", broken)
    failure = _call(server, "testence_wait", {"target": target})
    assert failure["isError"]
    assert json.loads(failure["content"][0]["text"])["error"] == "wait failed"


def test_websocket_marks_are_bounded_private_and_expire(explorer):
    server, _ = explorer
    assert _call(server, "testence_ws_mark")["isError"]
    _call(server, "testence_snapshot")
    server._engine.ws_mark = lambda: 47
    calls = []

    def wait(matcher, **kw):
        calls.append((matcher, kw))
        return {"url": "secret-url", "payload": "secret-payload"}

    server._engine.wait_for_ws = wait
    first = _payload(_call(server, "testence_ws_mark"))["mark"]
    result = _call(
        server,
        "testence_wait_ws",
        {
            "mark": first,
            "path": "/secret-url",
            "event": "changed",
            "namespace": "/orders",
            "fields": {"id": "secret-payload"},
        },
    )
    assert _payload(result)["received"] is True
    assert "secret" not in result["content"][0]["text"]
    assert calls[0][1] == {"since": 47, "timeout_ms": 3000}
    assert calls[0][0].namespace == "/orders"
    server._engine.wait_for_ws = lambda *a, **k: None
    timeout_result = _call(
        server,
        "testence_wait_ws",
        {"mark": first, "event": "secret-event", "payload_contains": "secret-payload"},
    )
    assert "secret" not in timeout_result["content"][0]["text"]
    assert timeout_result["isError"]
    timeout = json.loads(timeout_result["content"][0]["text"])
    assert timeout["received"] is False and timeout["elapsed_ms"] >= 0
    assert timeout["error"] == "timeout"
    assert _call(server, "testence_wait_ws", {"mark": first, "path": "/ws"})["isError"]
    for _ in range(64):
        _payload(_call(server, "testence_ws_mark"))
    stale = _call(server, "testence_wait_ws", {"mark": first, "payload_contains": "secret-payload"})
    assert stale["isError"] and "secret" not in stale["content"][0]["text"]
    assert "elapsed_ms" in json.loads(stale["content"][0]["text"])
    last = _payload(_call(server, "testence_ws_mark"))["mark"]
    server.close()
    assert _call(server, "testence_wait_ws", {"mark": last})["isError"]


def test_websocket_wait_failure_and_invalid_arguments_never_echo_content(explorer):
    server, _ = explorer
    _call(server, "testence_snapshot")
    server._engine.ws_mark = lambda: 0
    mark = _payload(_call(server, "testence_ws_mark"))["mark"]

    def fail(*args, **kwargs):
        raise RuntimeError("secret-payload secret-url")

    server._engine.wait_for_ws = fail
    for args in ({"mark": mark, "event": "secret-payload"}, {"mark": mark, "secret-payload": 1}):
        result = _call(server, "testence_wait_ws", args)
        assert result["isError"] and "secret" not in result["content"][0]["text"]
        assert "elapsed_ms" in json.loads(result["content"][0]["text"])


def test_settle_can_be_disabled_for_click_and_snapshot(explorer, monkeypatch):
    server, _ = explorer
    import testence.discovery as discovery

    calls = []
    monkeypatch.setattr(
        discovery, "snapshot", lambda engine, settings, **kw: calls.append(kw) or {}
    )
    _payload(_call(server, "testence_snapshot", {"settle": False}))
    assert calls[-1]["settle"] is False
    _payload(_call(server, "testence_snapshot"))
    assert calls[-1]["settle"] is True
    server._engine.settle = lambda timeout: calls.append(timeout)
    target = {"kind": "role", "value": "button", "name": "Save"}
    _payload(_call(server, "testence_click", {"target": target, "settle": False}))
    assert 1500 not in calls
    _payload(_call(server, "testence_click", {"target": target}))
    assert calls[-1] == 1500
