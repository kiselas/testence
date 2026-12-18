"""One map per explicit group. No imports, replay or observed expected values."""

import json
import threading
from http.server import BaseHTTPRequestHandler

import pytest

from testence import authoring_batch
from testence.cli import main
from testence.loopback import LoopbackHTTPServer
from testence.skeleton import skeleton


@pytest.fixture
def project(tmp_path):
    (tmp_path / "testence.json").write_text(
        json.dumps(
            {
                "project_id": "shop",
                "base_url": "http://127.0.0.1:1",
                "extra": {
                    "readiness": {
                        "schema": "testence/readiness/1",
                        "checks": [{"id": "cases", "type": "file", "path": "cases.md"}],
                        "scenarios": {"case-1": ["cases"], "case-2": ["cases"]},
                    }
                },
            }
        )
    )
    source = tmp_path / "cases.md"
    source.write_text(
        '# Login\n## Case 1. Allowed\nPrecondition: active account\n1. Click "Enter"\nExpected: Welcome\n'
        '## Case 2. Denied\nPrecondition: locked account\n1. Click "Enter"\nExpected: Access denied\n'
    )
    plan = tmp_path / "plan.json"
    result = skeleton(
        source, plan, tmp_path / "tests", root=tmp_path, project_id="shop", module="test_login"
    )
    rows = [row["batch_case"] for row in result["cases"]]
    assert [r["node"] for r in rows] == [
        "tests/test_login.py::test_01_allowed",
        "tests/test_login.py::test_02_denied",
    ]
    group = {
        "screen": "/login",
        "role": "guest",
        "state": "empty",
        "build": "demo-1",
        "cases": rows,
    }
    return tmp_path, group


def prepare(project, previous=None):
    root, group = project
    path = root / "group.json"
    path.write_text(json.dumps(group))
    return authoring_batch.batch(root / "plan.json", path, root, previous=previous)


@pytest.fixture
def maps(monkeypatch):
    calls = []

    def explore(project, url, **kwargs):
        calls.append(kwargs["probe"])
        return {
            "url": "http://127.0.0.1:1" + url,
            "aria": "unexpected content",
            "elements": [],
            "probes": [{"matches": 1, "visible": True} for _ in calls[-1]],
        }

    monkeypatch.setattr(authoring_batch, "explore", explore)
    return calls


def test_one_fresh_map_per_resume_preserves_edits_and_rechecks_addresses(project, maps):
    root, group = project
    report = prepare(project)
    assert report["status"] == "ready_to_author"
    assert len(maps) == len(maps[0]) == 1
    assert maps[0][0].exact is True
    assert report["shared"]["maps"] == 1
    assert [row["assertions"][0]["expected"] for row in report["cases"]] == [
        "Welcome",
        "Access denied",
    ]
    assert report["cases"][1]["debug_argv"][2] == "tests/test_login.py::test_02_denied"
    old = root / "previous.json"
    report["map"] = {"elements": [{"python": "do_not_use()"}]}
    old.write_text(json.dumps(report))
    assert prepare(project, old)["files"][0]["status"] == "unchanged"
    manual = root / "tests/test_login.py"
    manual.write_text('raise RuntimeError("never import me")')
    resumed = prepare(project, old)
    assert len(maps) == 3 and "do_not_use" not in json.dumps(resumed)
    assert resumed["files"][0]["status"] == "changed"
    assert manual.read_text() == 'raise RuntimeError("never import me")'
    for k in ("role", "state", "build", "screen"):
        with pytest.raises(ValueError, match="different group"):
            prepare((root, {**group, k: "/other"}), old)
    assert len(maps) == 3


def test_ambiguous_preconditions_stop_before_discovery(project, maps):
    root, group = project
    group["cases"][1]["precondition"] = " Active  ACCOUNT "
    report = prepare(project)
    assert not maps and report["map"] is None
    assert all(r["questions"] and r["debug_argv"] is None for r in report["cases"])
    assert report["status"] == "blocked"


def test_redacted_action_is_not_offered_for_authoring(project, maps, monkeypatch):
    monkeypatch.setattr(authoring_batch.Settings, "redaction_values", lambda self: ("Enter",))
    result = prepare(project)
    assert not maps and result["status"] == "blocked"
    assert "Enter" not in json.dumps(result)


def test_mismatched_marker_blocks_all_rows(project, monkeypatch):
    project[1]["marker"] = "missing"
    monkeypatch.setattr(
        authoring_batch,
        "explore",
        lambda *a, **kw: {
            "url": "http://127.0.0.1:1/login",
            "probes": [{"matches": 1, "visible": True}, {"matches": 0, "visible": False}],
        },
    )
    result = prepare(project)
    assert not result["actions"][0]["usable"]
    assert all(r["status"] == "blocked" for r in result["cases"])


def test_api_is_an_additional_requirement_and_never_a_ui_replacement(project, maps):
    root, group = project
    path = root / "plan.json"
    plan = json.loads(path.read_text())
    plan["assertions"][0]["oracle"] = "api"
    plan["claims"][0]["oracles"] = ["api"]
    path.write_text(json.dumps(plan))
    report = prepare(project)
    blocked, ready = report["cases"]
    assert blocked["missing_oracles"] == ["api"] and "UI" in blocked["questions"][0]
    assert ready["status"] == "ready_to_author" and report["status"] == "blocked"
    assert len(maps) == 1


def test_unknown_expected_needs_an_explicit_seed_source(project, maps):
    root, group = project
    path = root / "plan.json"
    plan = json.loads(path.read_text())
    item = plan["assertions"][0]
    del item["expected"]
    path.write_text(json.dumps(plan))
    assert prepare(project)["cases"][0]["status"] == "blocked"
    group["cases"][0]["seed_assertions"] = [item["id"]]
    check = prepare(project)["cases"][0]["assertions"][0]
    assert check["source"] == "seed" and check["expected"] is None


@pytest.mark.parametrize(
    "node",
    [
        "../other.py::test_x",
        "tests/test_login.py",
        "--help",
        "tests/test_login.py::test_01_allowed",
    ],
)
def test_distinct_exact_project_nodes_required(project, maps, node):
    project[1]["cases"][1]["node"] = node
    with pytest.raises(ValueError):
        prepare(project)
    assert not maps


def reviewed(project, actions):
    root, group = project
    path = root / "plan.json"
    plan = json.loads(path.read_text())
    plan["assertions"][0]["id"] = "a.visible"
    plan["x-testence-ui"] = {
        "a.visible": {"check": "expect_text", "target": "testid='result'", "actions": actions}
    }
    path.write_text(json.dumps(plan))
    return group["cases"][0]


SAVE = {"method": "click", "target": "role='button' name='Save'"}
FILL = {"method": "fill", "target": "role='textbox' name='Note'"}
BUTTON = {"role": "button", "name": "Save"}
FIELD = {"role": "textbox", "name": "Note"}


def test_wrong_button_is_blocked_even_if_unique(project, maps):
    case = reviewed(project, [SAVE])
    case["actions"] = [{"role": "button", "name": "Cancel"}]
    blocked, ready = prepare(project)["cases"]
    assert blocked["status"] == "blocked" and blocked["debug_argv"] is None
    question = blocked["questions"][0]
    assert all(
        part in question for part in ("a.visible", SAVE["target"], "role='button' name='Cancel'")
    )
    assert blocked["actions"] == case["actions"] and ready["status"] == "ready_to_author"
    assert all(p.name != "Save" for p in maps[0])
    case["actions"] = [BUTTON]
    assert prepare(project)["status"] == "ready_to_author"


@pytest.mark.parametrize(
    "requested", [[BUTTON, FIELD], [{**FIELD, "method": "click"}, BUTTON], [FIELD]]
)
def test_wrong_order_method_or_missing_later_screen_stays_open(project, maps, requested):
    case = reviewed(project, [FILL, SAVE])
    case["actions"] = requested
    blocked = prepare(project)["cases"][0]
    assert blocked["status"] == "blocked"
    assert SAVE["target"] in " ".join(blocked["questions"])
    case["actions"] = [FIELD, BUTTON]
    assert prepare(project)["status"] == "ready_to_author"


@pytest.mark.parametrize("predecessor", ["actions_after", "transition_from"])
def test_earlier_action_does_not_count_twice(project, maps, predecessor):
    case = reviewed(project, [SAVE])
    path = project[0] / "plan.json"
    plan = json.loads(path.read_text())
    plan["assertions"].insert(0, {**plan["assertions"][0], "id": "a.start", "expected": "Before"})
    rules = plan["x-testence-ui"]
    rules["a.start"] = dict(rules["a.visible"])
    rules["a.visible"][predecessor] = "a.start"
    path.write_text(json.dumps(plan))
    case["actions"] = [BUTTON]
    assert prepare(project)["cases"][0]["status"] == "blocked"
    case["actions"] = [BUTTON, BUTTON]
    assert prepare(project)["status"] == "ready_to_author"


def test_unconstrained_predecessor_and_intervening_action(project, maps):
    case = reviewed(project, [FILL, SAVE])
    path = project[0] / "plan.json"
    plan = json.loads(path.read_text())
    plan["assertions"].append({**plan["assertions"][0], "id": "a.start", "expected": "Before"})
    rules = plan["x-testence-ui"]
    rules["a.visible"]["actions_after"] = "a.start"
    path.write_text(json.dumps(plan))
    case["actions"] = [FIELD, {"role": "button", "name": "Other"}, BUTTON]
    assert prepare(project)["status"] == "ready_to_author"
    del rules["a.visible"]["actions_after"]
    rules["a.visible"]["transition_from"] = "a.start"
    rules["a.start"] = {"check": "expect_text", "target": "testid='result'"}
    path.write_text(json.dumps(plan))
    assert prepare(project)["cases"][0]["status"] == "blocked"
    case["actions"] = [FIELD, BUTTON]
    assert prepare(project)["status"] == "ready_to_author"


def test_unique_control_in_wrong_scope_cannot_satisfy_reviewed_target(project, maps):
    case = reviewed(project, [{**SAVE, "target": SAVE["target"] + " within=(role='main')"}])
    case["actions"] = [{**BUTTON, "within": {"role": "complementary"}}]
    report = prepare(project)
    assert report["actions"][0]["usable"] and report["cases"][0]["status"] == "blocked"
    question = report["cases"][0]["questions"][0]
    assert "within=(role='main')" in question and "within=(role='complementary')" in question
    case["actions"] = [{**BUTTON, "within": {"role": "main"}}]
    assert prepare(project)["status"] == "ready_to_author"


def test_sensitive_scope_never_reaches_questions_or_discovery(project, maps, monkeypatch):
    case = reviewed(project, [SAVE])
    case["actions"] = [{**BUTTON, "within": {"role": "region", "name": "private'area"}}]
    monkeypatch.setattr(
        authoring_batch.Settings, "redaction_values", lambda self: ("private'area",)
    )
    report = prepare(project)
    assert report["cases"][0]["status"] == "blocked"
    assert len(maps[0]) == 1 and maps[0][0].name == "Enter"
    # macOS temp roots commonly start with /private/var. Only the exact
    # project root in the other case's debug command can account for that
    # substring. Check the entire report, including both commands.
    blocked, ready = report["cases"]
    assert blocked["debug_argv"] is None
    root = str(project[0].resolve())
    assert ready["debug_argv"] == [
        "testence",
        "debug",
        "tests/test_login.py::test_02_denied",
        "--project",
        root,
        "--json",
    ]
    serialized = json.dumps(report)
    assert "private'area" not in serialized
    assert serialized.count("private") == root.count("private")


def test_named_scope_and_testid_are_distinct_and_shared_on_resume(project, maps):
    root, group = project
    group["cases"][1]["precondition"] = group["cases"][0]["precondition"]
    for row, scope in zip(
        group["cases"], ({"role": "region", "name": "Panel"}, {"testid": "panel"}), strict=True
    ):
        row["actions"] = [{**BUTTON, "within": scope}] * 2
    report = prepare(project)
    assert report["status"] == "ready_to_author"
    assert len(report["actions"]) == 2 and len(maps) == 1 and len(maps[0]) == 4
    assert {p.within.describe() for p in maps[0] if p.within} == {
        "role='region' name='Panel'",
        "testid='panel'",
    }
    old = root / "previous.json"
    old.write_text(json.dumps(report))
    manual = root / "tests/test_login.py"
    manual.write_text('raise RuntimeError("manual")')
    assert prepare(project, old)["files"][0]["status"] == "changed"
    assert manual.read_text() == 'raise RuntimeError("manual")' and len(maps) == 2
    group["cases"][1]["actions"][0] = BUTTON
    with pytest.raises(ValueError, match="different group"):
        prepare(project, old)


@pytest.mark.parametrize(
    "within",
    [
        None,
        {},
        {"role": "main", "nth": 0},
        {"role": "main", "testid": "x"},
        {"role": "unknown"},
        {"testid": "?"},
    ],
)
def test_invalid_scope_is_never_discovered(project, maps, within):
    project[1]["cases"][0]["actions"] = [{**BUTTON, "within": within}]
    with pytest.raises(ValueError, match="within"):
        prepare(project)
    assert not maps


def test_live_batch_keeps_hidden_and_duplicate_actions_open(project, capsys):
    root, group = project
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(
                b'<main data-testid="start"><button>Enter</button>'
                b"<button>Open</button><button hidden>Secret</button></main>"
                b"<aside><button>Open</button></aside><button>Save</button><button>Cancel</button>"
                b'<div data-testid="same"><button>Edit</button></div><div data-testid="same">B</div>'
            )

        def log_message(self, *args):
            pass

    with LoopbackHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            config = root / "testence.json"
            config.write_text(
                config.read_text().replace("127.0.0.1:1", f"127.0.0.1:{server.server_port}")
            )
            group["marker"] = "start"
            group["cases"][1]["actions"] = [
                {"role": "button", "name": n} for n in ("Open", "Secret")
            ]
            (root / "group.json").write_text(json.dumps(group))
            code = main(
                [
                    "plan",
                    "batch",
                    str(root / "plan.json"),
                    "--group",
                    str(root / "group.json"),
                    "--project",
                    str(root),
                    "--json",
                ]
            )
            report = json.loads(capsys.readouterr().out)
            assert code == 3 and requests.count("/login") == 1
            assert [r["status"] for r in report["cases"]] == ["ready_to_author", "blocked"]
            assert [a["matches"] for a in report["actions"]] == [1, 2, 0]
            assert [a["usable"] for a in report["actions"]] == [True, False, False]
            assert report["map"]["aria"] and report["map"]["elements"]
            first = reviewed(project, [SAVE])
            first["actions"] = [{"role": "button", "name": "Cancel"}]
            second = group["cases"][1]
            second["actions"] = [{"role": "button", "name": "Open", "within": {"role": "main"}}]
            report = prepare(project)
            assert requests.count("/login") == 2 and report["shared"]["maps"] == 1
            assert all(a["usable"] for a in report["actions"])
            assert [r["status"] for r in report["cases"]] == ["blocked", "ready_to_author"]
            assert "Cancel" in report["cases"][0]["questions"][0]
            first["actions"] = [BUTTON]
            second["actions"] = [{"role": "button", "name": "Edit", "within": {"testid": "same"}}]
            report = prepare(project)
            assert requests.count("/login") == 3 and report["shared"]["maps"] == 1
            assert [r["status"] for r in report["cases"]] == ["ready_to_author", "blocked"]
            edit = report["actions"][1]
            assert edit["matches"] == 1 and edit["scope_probe"]["matches"] == 2
            assert not edit["usable"]
        finally:
            server.shutdown()
            thread.join()
