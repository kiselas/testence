from __future__ import annotations

import json
import subprocess
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest

from testence.cli import main
from testence.contracts import READINESS_REPORT_SCHEMA, validate_document
from testence.readiness import ReadinessError, prepare_plan


def _write_plan(path: Path, *, oracle: str = "api") -> Path:
    document = {
        "schema": "testence/planspec/2",
        "project_id": "shop",
        "id": "shop.checkout",
        "title": "Checkout",
        "claims": [
            {
                "id": "shop.checkout.saved",
                "statement": "The order is saved.",
                "oracles": ["ui", oracle],
            }
        ],
        "assertions": [
            {
                "id": "assert.checkout.saved",
                "claim_id": "shop.checkout.saved",
                "oracle": oracle,
            }
        ],
        "scenarios": [
            {
                "id": "checkout",
                "title": "Submit an order",
                "claims": ["shop.checkout.saved"],
                "capabilities": ["browser.dom"],
            }
        ],
    }
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _write_settings(path: Path, readiness: dict) -> None:
    path.write_text(
        json.dumps(
            {
                "project_id": "shop",
                "base_url": "https://qa.example.test",
                "headed": False,
                "readiness": readiness,
            }
        ),
        encoding="utf-8",
    )


def _http_plan(tmp_path, checks):
    plan = _write_plan(tmp_path / "plan.json")
    _write_settings(
        tmp_path / "testence.json",
        {
            "schema": "testence/readiness/1",
            "oracle_adapters": ["api"],
            "checks": checks,
            "scenarios": {"checkout": [item["id"] for item in checks]},
        },
    )
    return plan


def _http(name):
    return {"id": name, "type": "http", "path": "/" + name + "?token=private"}


@pytest.mark.parametrize("kind", ["file", "env"])
def test_http_workers_preserve_order_and_barriers(tmp_path, monkeypatch, kind):
    from threading import Event, Lock, get_ident

    gate = (
        {"id": "gate", "type": kind, "path": "seed"}
        if kind == "file"
        else {"id": "gate", "type": kind, "variables": ["SEED"]}
    )
    checks = [_http("slow"), _http("fast"), _http("third"), gate, _http("after")]
    plan = _http_plan(tmp_path, checks)
    main_thread = get_ident()
    seen = []
    issues = []
    done = Event()
    lock = Lock()
    active = set()

    def probe(check, **kwargs):
        name = check["id"]
        with lock:
            active.add(name)
            if len(active) > 2:
                issues.append("worker limit exceeded")
            if name == "gate" and (
                set(seen) != {"slow", "fast", "third"} or get_ident() != main_thread
            ):
                issues.append("crossed barrier")
            if name == "after" and "gate" not in seen:
                issues.append("started early")
        if name == "slow" and not done.wait(timeout=4):
            issues.append("did not overlap")
        with lock:
            seen.append(name)
            active.remove(name)
        if name == "fast":
            done.set()
        return name != "slow", name

    monkeypatch.setattr("testence.readiness._run_check", probe)
    result = prepare_plan(plan, tmp_path, http_workers=2)
    assert not issues and seen.index("fast") < seen.index("slow")
    assert sorted(seen) == sorted(c["id"] for c in checks)
    assert [row["detail"] for row in result["checks"]] == [c["id"] for c in checks]
    assert result["status"] == "blocked"
    assert [x["detail"] for x in result["scenarios"][0]["blockers"]] == ["slow"]
    validate_document(result, "readiness-report.schema.json")


def test_http_default_stays_on_caller_thread(tmp_path, monkeypatch):
    from threading import get_ident

    plan = _http_plan(tmp_path, [_http("first"), _http("second")])
    seen = []

    def probe(check, **kwargs):
        seen.append((check["id"], get_ident()))
        return True, "ok"

    monkeypatch.setattr("testence.readiness._run_check", probe)
    assert prepare_plan(plan, tmp_path)["status"] == "ready"
    assert seen == [("first", get_ident()), ("second", get_ident())]


def test_http_workers_keep_blockers_and_fresh_reads(tmp_path, monkeypatch, capsys):
    class Response(BytesIO):
        status = 200

    class Limited(Response):
        status = 429

    plan = _http_plan(
        tmp_path,
        [
            _http("limit"),
            {**_http("timeout"), "timeout_ms": 125},
            {**_http("seed"), "json_pointer": "/exists", "equals": True},
        ],
    )
    hits = []
    valid = True

    def request(req, *, timeout, context):
        hits.append((req.selector, timeout))
        if req.selector.startswith("/limit"):
            return Limited()
        if req.selector.startswith("/timeout"):
            raise TimeoutError("private")
        return Response(json.dumps({"exists": valid}).encode())

    monkeypatch.setattr("urllib.request.urlopen", request)
    args = ["plan", "prepare", str(plan), "--project", str(tmp_path), "--json"]
    reports = []
    for options in [[], ["--http-workers", "2"]]:
        assert main(args + options) == 3
        report = json.loads(capsys.readouterr().out)
        assert "private" not in json.dumps(report)
        assert "429" in report["checks"][0]["detail"]
        assert "TimeoutError" in report["checks"][1]["detail"]
        assert report["checks"][2]["ok"] is True
        del report["timings"]
        for check in report["checks"]:
            del check["duration_ms"]
        reports.append(report)
    assert reports[0] == reports[1]
    valid = False
    result = prepare_plan(plan, tmp_path, http_workers=2)
    assert len(result["scenarios"][0]["blockers"]) == 3
    assert len(hits) == 9
    assert hits.count(("/timeout?token=private", 0.125)) == 3


@pytest.mark.parametrize("workers", [0, -1, 3, 2.0, True, None, "2"])
def test_reject_invalid_worker_limit_before_network(tmp_path, workers):
    with pytest.raises(ReadinessError, match="http_workers"):
        prepare_plan(tmp_path / "absent", tmp_path, http_workers=workers)


def test_http_workers_no_fixes_or_invalid_config(tmp_path, monkeypatch):
    plan = _http_plan(tmp_path, [{**_http("bad"), "timeout_ms": 0}, _http("other")])
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: pytest.fail("unexpected request"))
    with pytest.raises(ReadinessError, match="apply_fixes"):
        prepare_plan(plan, tmp_path, http_workers=2, apply_fixes=True)
    with pytest.raises(ReadinessError, match="timeout_ms"):
        prepare_plan(plan, tmp_path, http_workers=2)


@pytest.mark.parametrize(
    "change",
    [
        {"timeout_ms": 99},
        {"url": "https://qa.example.test:invalid"},
        {"json_pointer": 42},
        {"status": 200.0},
        {"status": [200, []]},
        {"status": [200, 200.0]},
    ],
)
def test_invalid_last_http_check_stops_whole_group(tmp_path, monkeypatch, change):
    plan = _http_plan(tmp_path, [_http("first"), {**_http("bad"), **change}])
    contacted = []

    def request(*args, **kwargs):
        contacted.append(True)
        raise TimeoutError

    monkeypatch.setattr("urllib.request.urlopen", request)
    with pytest.raises(ReadinessError, match="bad"):
        prepare_plan(plan, tmp_path, http_workers=2)
    assert not contacted


@pytest.mark.parametrize("workers", [1, 2])
def test_probe_exception_does_not_disclose_url(tmp_path, monkeypatch, workers):
    plan = _http_plan(tmp_path, [_http("one"), _http("two")])

    def request(req, **kwargs):
        raise RuntimeError(req.full_url)

    monkeypatch.setattr("urllib.request.urlopen", request)
    result = prepare_plan(plan, tmp_path, http_workers=workers)
    assert "private" not in json.dumps(result)
    assert result["status"] == "blocked"
    assert [row["detail"] for row in result["checks"]] == ["RuntimeError", "RuntimeError"]


def test_prepare_reports_ready_without_starting_a_browser(tmp_path, monkeypatch):
    plan = _write_plan(tmp_path / "plan.json")
    fixture = tmp_path / "seed.ready"
    fixture.write_text("ready", encoding="utf-8")
    monkeypatch.setenv("SHOP_TEST_USER", "synthetic-user")
    _write_settings(
        tmp_path / "testence.json",
        {
            "schema": "testence/readiness/1",
            "oracle_adapters": ["api"],
            "checks": [
                {"id": "credentials", "type": "env", "variables": ["SHOP_TEST_USER"]},
                {"id": "seed", "type": "file", "path": "seed.ready"},
            ],
            "scenarios": {"checkout": ["credentials", "seed"]},
        },
    )

    result = prepare_plan(plan, tmp_path)

    assert result["schema"] == READINESS_REPORT_SCHEMA
    validate_document(result, "readiness-report.schema.json")
    assert result["status"] == "ready", json.dumps(result, indent=2)
    assert result["summary"] == {"ready": 1, "blocked": 0, "total": 1}
    assert result["scenarios"][0]["blockers"] == []
    assert result["timings"]["total_ms"] >= 0


def test_prepare_names_missing_prerequisites_without_exposing_values(tmp_path, monkeypatch):
    plan = _write_plan(tmp_path / "plan.json", oracle="a11y")
    monkeypatch.delenv("SHOP_SECRET_TOKEN", raising=False)
    _write_settings(
        tmp_path / "testence.json",
        {
            "schema": "testence/readiness/1",
            "checks": [
                {"id": "token", "type": "env", "variables": ["SHOP_SECRET_TOKEN"]},
            ],
            "scenarios": {"checkout": ["token"]},
        },
    )

    result = prepare_plan(plan, tmp_path)

    assert result["status"] == "blocked"
    blockers = result["scenarios"][0]["blockers"]
    assert [item["kind"] for item in blockers] == ["oracle", "check"]
    assert "a11y" in blockers[0]["detail"]
    assert "SHOP_SECRET_TOKEN" in blockers[1]["detail"]


def test_prepare_blocks_unmapped_scenario_by_default(tmp_path):
    plan = _write_plan(tmp_path / "plan.json")
    _write_settings(
        tmp_path / "testence.json",
        {
            "schema": "testence/readiness/1",
            "oracle_adapters": ["api"],
            "checks": [],
            "scenarios": {},
        },
    )

    result = prepare_plan(plan, tmp_path)

    assert result["scenarios"][0]["blockers"] == [
        {"kind": "configuration", "detail": "scenario has no readiness check mapping"}
    ]


@pytest.mark.parametrize("workers", [1, 2])
def test_strict_preparation_blocks_empty_mapping_despite_declared_check(tmp_path, workers):
    plan = _write_plan(tmp_path / "plan.json")
    _write_settings(
        tmp_path / "testence.json",
        {
            "schema": "testence/readiness/1",
            "oracle_adapters": ["api"],
            "checks": [{"id": "seed", "type": "file", "path": "absent"}],
            "scenarios": {"checkout": []},
        },
    )
    result = prepare_plan(plan, tmp_path, http_workers=workers)
    assert result["checks"][0]["ok"] is False
    assert result["status"] == "blocked"
    assert result["scenarios"][0]["blockers"][0]["kind"] == "configuration"
    validate_document(result, "readiness-report.schema.json")


@pytest.mark.parametrize(
    ("mapping", "message"),
    [
        ({}, "checkout"),
        ({"checkout": []}, "checkout"),
        ({"checkout": ["missing"]}, "unknown check"),
        ({"checkout": ["seed"]}, None),
    ],
)
def test_offline_bindings_never_probe_or_issue_readiness(
    tmp_path, monkeypatch, capsys, mapping, message
):
    plan = _write_plan(tmp_path / "plan.json")
    _write_settings(
        tmp_path / "testence.json",
        {
            "schema": "testence/readiness/1",
            "require_scenario_checks": False,
            "checks": [{"id": "seed", "type": "http", "path": "/seed"}],
            "scenarios": mapping,
        },
    )

    def forbidden(*args, **kwargs):
        pytest.fail("offline validation must not touch the target")

    for name in ("_initial_checks", "_run_check", "_apply_fix", "create_engine"):
        monkeypatch.setattr("testence.readiness." + name, forbidden)
    cmd = ["plan", "validate", str(plan), "--json"]
    assert main(cmd) == 0
    original = json.loads(capsys.readouterr().out)
    assert "bindings_valid" not in original
    code = main([*cmd, "--check-bindings", str(tmp_path)])
    captured = capsys.readouterr()
    if message:
        assert code == 2 and message in captured.err and not captured.out
    else:
        assert code == 0
        summary = json.loads(captured.out)
        assert summary == {**original, "bindings_valid": True}
        assert "status" not in summary and "checks" not in summary


def test_binding_validation_uses_requested_profile_and_rejects_another_project(tmp_path, capsys):
    plan = _write_plan(tmp_path / "plan.json")
    settings = tmp_path / "testence.json"
    _write_settings(
        settings,
        {
            "schema": "testence/readiness/1",
            "checks": [{"id": "seed", "type": "file", "path": "absent"}],
            "scenarios": {"checkout": ["seed"]},
        },
    )
    config = json.loads(settings.read_text())
    config["profiles"] = {"other": {"project_id": "different"}}
    settings.write_text(json.dumps(config))
    cmd = ["plan", "validate", str(plan)]
    assert main([*cmd, "--profile", "other"]) == 2
    assert "--check-bindings" in capsys.readouterr().err
    cmd.extend(["--check-bindings", str(tmp_path)])
    assert main(cmd) == 0
    assert "offline" in capsys.readouterr().out
    assert main([*cmd, "--profile", "other"]) == 2
    assert "project_id" in capsys.readouterr().err
    assert prepare_plan(plan, tmp_path)["status"] == "blocked"


def test_prepare_without_readiness_config_returns_actionable_blockers(tmp_path):
    plan = _write_plan(tmp_path / "plan.json")
    (tmp_path / "testence.json").write_text(
        json.dumps({"project_id": "shop", "headed": False}), encoding="utf-8"
    )

    result = prepare_plan(plan, tmp_path)

    assert result["status"] == "blocked"
    assert [item["kind"] for item in result["scenarios"][0]["blockers"]] == [
        "oracle",
        "configuration",
    ]


def test_prepare_rejects_unknown_check_reference(tmp_path):
    plan = _write_plan(tmp_path / "plan.json")
    _write_settings(
        tmp_path / "testence.json",
        {
            "schema": "testence/readiness/1",
            "oracle_adapters": ["api"],
            "checks": [],
            "scenarios": {"checkout": ["missing"]},
        },
    )

    with pytest.raises(ReadinessError, match="unknown check"):
        prepare_plan(plan, tmp_path)


def test_plan_prepare_cli_uses_exit_three_for_actionable_blockers(tmp_path, capsys):
    plan = _write_plan(tmp_path / "plan.json")
    _write_settings(
        tmp_path / "testence.json",
        {
            "schema": "testence/readiness/1",
            "oracle_adapters": ["api"],
            "checks": [],
            "scenarios": {},
        },
    )

    exit_code = main(["plan", "prepare", str(plan), "--project", str(tmp_path), "--json"])
    result = json.loads(capsys.readouterr().out)

    assert exit_code == 3
    assert result["status"] == "blocked"


def test_http_check_can_prove_a_json_fixture(tmp_path, monkeypatch):
    class Response(BytesIO):
        status = 200

    plan = _write_plan(tmp_path / "plan.json")
    _write_settings(
        tmp_path / "testence.json",
        {
            "schema": "testence/readiness/1",
            "oracle_adapters": ["api"],
            "checks": [
                {
                    "id": "seed",
                    "type": "http",
                    "path": "/api/seed?token=must-not-enter-report",
                    "status": 200,
                    "json_pointer": "/tenant/slug",
                    "equals": "qa-tenant",
                }
            ],
            "scenarios": {"checkout": ["seed"]},
        },
    )
    monkeypatch.setattr(
        "testence.readiness.urllib.request.urlopen",
        lambda *_args, **_kwargs: Response(b'{"tenant":{"slug":"qa-tenant"}}'),
    )

    result = prepare_plan(plan, tmp_path)

    assert result["status"] == "ready", json.dumps(result, indent=2)
    assert result["checks"][0]["detail"].endswith("returned 200")
    assert "must-not-enter-report" not in json.dumps(result)


def test_apply_fixes_runs_argv_without_shell_and_rechecks(tmp_path, monkeypatch):
    plan = _write_plan(tmp_path / "plan.json")
    _write_settings(
        tmp_path / "testence.json",
        {
            "schema": "testence/readiness/1",
            "oracle_adapters": ["api"],
            "checks": [
                {
                    "id": "seed",
                    "type": "file",
                    "path": "seed.ready",
                    "fix": {"argv": ["seed-tool", "prepare"], "timeout_ms": 5_000},
                }
            ],
            "scenarios": {"checkout": ["seed"]},
        },
    )
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        (Path(kwargs["cwd"]) / "seed.ready").write_text("ready", encoding="utf-8")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("testence.readiness.subprocess.run", run)

    blocked = prepare_plan(plan, tmp_path)
    result = prepare_plan(plan, tmp_path, apply_fixes=True)

    assert blocked["status"] == "blocked"
    assert blocked["fixes"] == []
    assert result["status"] == "ready"
    assert result["fixes"][0]["status"] == "applied"
    assert result["fixes"][0]["check_ok_after"] is True
    assert calls == [
        (
            ["seed-tool", "prepare"],
            {
                "cwd": tmp_path.resolve(),
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
                "check": False,
                "timeout": 5.0,
            },
        )
    ]


def test_fix_recipe_rejects_shell_command_strings(tmp_path):
    plan = _write_plan(tmp_path / "plan.json")
    _write_settings(
        tmp_path / "testence.json",
        {
            "schema": "testence/readiness/1",
            "oracle_adapters": ["api"],
            "checks": [
                {
                    "id": "seed",
                    "type": "file",
                    "path": "seed.ready",
                    "fix": {"argv": "seed-tool prepare"},
                }
            ],
            "scenarios": {"checkout": ["seed"]},
        },
    )

    with pytest.raises(ReadinessError, match="fix.argv must be an array"):
        prepare_plan(plan, tmp_path)


def _pin_readiness(path, mapping):
    document = json.loads(path.read_text(encoding="utf-8"))
    document["x-testence-readiness"] = mapping
    path.write_text(json.dumps(document), encoding="utf-8")


@pytest.mark.parametrize(
    "mapping",
    [
        None,
        [],
        {},
        {"other": ["cart"]},
        {"checkout": ["cart"], "other": ["catalog"]},
        {"checkout": []},
        {"checkout": "cart"},
        {"checkout": [""]},
        {"checkout": [False]},
        {"checkout": ["cart", "cart"]},
        {"checkout": [" cart"]},
    ],
)
def test_invalid_readiness_inventory_is_a_plan_error(tmp_path, capsys, mapping):
    plan = _write_plan(tmp_path / "plan.json")
    _pin_readiness(plan, mapping)
    assert main(["plan", "validate", str(plan), "--json"]) == 2
    captured = capsys.readouterr()
    assert "x-testence-readiness" in captured.err and not captured.out


@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.parametrize("refs", [None, [], ["login"], ["login", "catalog"]])
def test_reviewed_readiness_rejects_drift_before_any_probe(
    tmp_path, monkeypatch, capsys, strict, refs
):
    from testence.readiness import ReadinessScope

    plan, config = _scope_project(tmp_path)
    _pin_readiness(plan, {"checkout": ["login", "cart"]})
    config["require_scenario_checks"] = strict
    if refs is None:
        del config["scenarios"]["checkout"]
    else:
        config["scenarios"]["checkout"] = refs
    _write_settings(tmp_path / "testence.json", config)

    def forbidden(*args, **kwargs):
        pytest.fail("the binding mismatch must precede all probes and fixes")

    for name in ("_initial_checks", "_run_check", "_apply_fix", "create_engine"):
        monkeypatch.setattr("testence.readiness." + name, forbidden)
    for args in (
        ["validate", str(plan), "--check-bindings", str(tmp_path)],
        ["prepare", str(plan), "--project", str(tmp_path), "--apply-fixes"],
    ):
        assert main(["plan", *args, "--json"]) == 2
        captured = capsys.readouterr()
        assert "checkout missing required readiness checks: cart" in captured.err
        assert "private" not in captured.err and not captured.out
    scope = ReadinessScope(common=("login",), scenario_http=("cart", "catalog"))
    with pytest.raises(ReadinessError, match="checkout missing required"):
        prepare_plan(plan, tmp_path, scope=scope)


def test_common_check_does_not_restore_lost_explicit_binding(tmp_path):
    from testence.readiness import ReadinessScope

    plan, _ = _scope_project(tmp_path)
    _pin_readiness(plan, {"checkout": ["login", "cart"]})
    scope = ReadinessScope(common=("login",), scenario_http=("cart", "catalog"))
    with pytest.raises(ReadinessError, match="checkout missing required readiness checks: login"):
        prepare_plan(plan, tmp_path, scope=scope)


def test_reviewed_minimum_preserves_additional_fresh_checks(tmp_path, capsys):
    from testence.contracts import load_plan

    plan = _write_plan(tmp_path / "plan.json")
    previous = load_plan(plan).digest
    _pin_readiness(plan, {"checkout": ["login", "cart"]})
    assert previous != load_plan(plan).digest
    _write_settings(
        tmp_path / "testence.json",
        {
            "schema": "testence/readiness/1",
            "oracle_adapters": ["api"],
            "checks": [
                {"id": name, "type": "file", "path": name} for name in ("login", "cart", "extra")
            ],
            "scenarios": {"checkout": ["extra", "cart", "login"]},
        },
    )
    assert main(["plan", "validate", str(plan), "--check-bindings", str(tmp_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["bindings_valid"]
    for name in ("login", "cart", "extra"):
        (tmp_path / name).touch()
    assert prepare_plan(plan, tmp_path)["status"] == "ready"
    for name in ("extra", "cart"):
        (tmp_path / name).unlink()
        report = prepare_plan(plan, tmp_path)
        assert report["status"] == "blocked"
        assert report["scenarios"][0]["blockers"][0]["check_id"] == name
        (tmp_path / name).touch()


def test_exchanging_known_scenario_routes_is_not_a_valid_mapping(tmp_path):
    plan, config = _scope_project(tmp_path)
    doc = json.loads(plan.read_text(encoding="utf-8"))
    doc["scenarios"].append(dict(doc["scenarios"][0], id="browse"))
    plan.write_text(json.dumps(doc), encoding="utf-8")
    _pin_readiness(plan, config["scenarios"])
    config["scenarios"] = {"browse": ["cart"], "checkout": ["catalog", "login"]}
    _write_settings(tmp_path / "testence.json", config)
    with pytest.raises(ReadinessError, match="checkout missing required readiness checks: cart"):
        prepare_plan(plan, tmp_path)


def test_readiness_inventory_schema(tmp_path):
    from testence.contracts import DocumentError

    doc = json.loads(_write_plan(tmp_path / "plan.json").read_text(encoding="utf-8"))
    key = "x-testence-readiness"
    validate_document({**doc, key: {"checkout": ["a", "cart"]}}, "planspec.schema.json")
    for bad in (
        None,
        {},
        {"checkout": []},
        {"checkout": [False]},
        {"checkout": ["a", "a"]},
        {"checkout": [" cart"]},
        {"checkout": ["cart\n"]},
    ):
        with pytest.raises(DocumentError):
            validate_document({**doc, key: bad}, "planspec.schema.json")


def _scope_project(tmp_path):
    plan = _write_plan(tmp_path / "plan.json")
    config = {
        "schema": "testence/readiness/1",
        "oracle_adapters": ["api"],
        "checks": [_http("cart"), _http("login"), _http("catalog")],
        "scenarios": {"checkout": ["cart"], "browse": ["catalog", "login"]},
    }
    _write_settings(tmp_path / "testence.json", config)
    return plan, config


@pytest.mark.parametrize("workers", [1, 2])
def test_reviewed_scope_reads_fresh_and_blocks_common_failure(tmp_path, workers):
    from http.server import BaseHTTPRequestHandler
    from threading import Thread

    from testence.loopback import LoopbackHTTPServer
    from testence.readiness import ReadinessScope

    plan, _ = _scope_project(tmp_path)
    scope = ReadinessScope(common=("login",), scenario_http=("cart", "catalog"))
    requests = []
    down = set()

    class Endpoint(BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.partition("?")[0]
            requests.append(path)
            self.send_response(503 if path in down else 200)
            self.end_headers()

        def log_message(self, *args):
            pass

    with LoopbackHTTPServer(("127.0.0.1", 0), Endpoint) as server:
        thread = Thread(target=server.serve_forever, args=(0.02,))
        thread.start()
        try:
            path = tmp_path / "testence.json"
            settings = json.loads(path.read_text(encoding="utf-8"))
            settings["base_url"] = f"http://127.0.0.1:{server.server_port}"
            path.write_text(json.dumps(settings), encoding="utf-8")
            default = prepare_plan(plan, tmp_path)
            assert requests == ["/cart", "/login", "/catalog"]
            assert default["scenarios"][0]["checks"] == ["cart"]
            for failed in (None, "login", "cart", None):
                requests.clear()
                down.clear()
                if failed:
                    down.add("/" + failed)
                report = prepare_plan(plan, tmp_path, scope=scope, http_workers=workers)
                validate_document(report, "readiness-report.schema.json")
                assert sorted(requests) == ["/cart", "/login"]
                assert [r["id"] for r in report["checks"]] == ["cart", "login"]
                assert "private" not in json.dumps(report)
                assert report["status"] == ("blocked" if failed else "ready")
                scene = report["scenarios"][0]
                assert scene["checks"] == ["cart", "login"]
                assert [b["check_id"] for b in scene["blockers"]] == ([failed] if failed else [])
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize("kind", ["file", "env"])
def test_scoped_common_gate_is_fresh_even_without_direct_references(tmp_path, monkeypatch, kind):
    from testence.readiness import ReadinessScope

    plan, config = _scope_project(tmp_path)
    config["checks"][1] = (
        {"id": "login", "type": "file", "path": "stand.ready"}
        if kind == "file"
        else {"id": "login", "type": "env", "variables": ["TESTENCE_SCOPE_FIXTURE"]}
    )
    config["scenarios"]["browse"] = ["catalog"]
    _write_settings(tmp_path / "testence.json", config)
    calls = []

    def observe(check, *_args):
        calls.append(check["id"])
        return True, "ok"

    monkeypatch.setattr("testence.readiness._http_get", observe)
    scope = ReadinessScope(common=("login",), scenario_http=("cart", "catalog"))
    gate = tmp_path / "stand.ready"
    gate.write_text("ready", encoding="utf-8")
    monkeypatch.setenv("TESTENCE_SCOPE_FIXTURE", "available")
    assert prepare_plan(plan, tmp_path, scope=scope)["status"] == "ready"
    if kind == "file":
        gate.unlink()
    else:
        monkeypatch.delenv("TESTENCE_SCOPE_FIXTURE")
    report = prepare_plan(plan, tmp_path, scope=scope)
    assert report["status"] == "blocked"
    assert report["scenarios"][0]["blockers"][0]["check_id"] == "login"
    assert calls == ["cart", "cart"]


def test_scope_keeps_union_and_blocks_per_scenario(tmp_path, monkeypatch):
    from testence.readiness import ReadinessScope

    plan, _ = _scope_project(tmp_path)
    data = json.loads(plan.read_text(encoding="utf-8"))
    data["scenarios"].append({**data["scenarios"][0], "id": "browse"})
    plan.write_text(json.dumps(data), encoding="utf-8")
    visited = []

    def probe(check, **kwargs):
        visited.append(check["id"])
        return check["id"] != broken, "probe"

    monkeypatch.setattr("testence.readiness._run_check", probe)
    scope = ReadinessScope(common=("login",), scenario_http=("cart", "catalog"))
    for broken, count in (("login", 2), ("cart", 1), ("catalog", 1)):
        visited.clear()
        report = prepare_plan(plan, tmp_path, scope=scope)
        assert visited == ["cart", "login", "catalog"]
        assert report["summary"]["blocked"] == count
        assert report["scenarios"][1]["checks"] == ["catalog", "login"]
        for scene in report["scenarios"]:
            assert (scene["status"] == "blocked") == (broken in scene["checks"])


@pytest.mark.parametrize(
    "case",
    [
        "unclassified",
        "unknown",
        "overlap",
        "duplicate",
        "unmapped",
        "empty",
        "missing",
        "unknown_reference",
        "file",
        "env",
        "fix",
        "invalid_status",
        "bad_pointer",
        "non_strict",
        "apply_fixes",
        "bad_scope",
        "no_common",
    ],
)
def test_scope_rejects_drift_before_io(tmp_path, monkeypatch, case):
    from testence.readiness import ReadinessScope

    plan, config = _scope_project(tmp_path)
    common = ("login",)
    local = ("cart", "catalog")
    if case == "unclassified":
        local = ("cart",)
    elif case == "unknown":
        common += ("extra",)
    elif case == "overlap":
        common += ("cart",)
    elif case == "duplicate":
        local += ("cart",)
    elif case == "unmapped":
        del config["scenarios"]["browse"]
    elif case == "empty":
        config["scenarios"]["checkout"] = []
    elif case == "missing":
        del config["scenarios"]["checkout"]
    elif case == "unknown_reference":
        config["scenarios"]["browse"].append("oops")
    elif case == "file":
        config["checks"][2] = {"id": "catalog", "type": "file", "path": "seed"}
    elif case == "env":
        config["checks"][2] = {"id": "catalog", "type": "env", "variables": ["SEED"]}
    elif case == "fix":
        config["checks"][2]["fix"] = {"argv": ["tool"]}
    elif case == "invalid_status":
        config["checks"][2]["status"] = 0
    elif case == "bad_pointer":
        config["checks"][2]["json_pointer"] = "broken"
    elif case == "non_strict":
        config["require_scenario_checks"] = False
    elif case == "no_common":
        common = ()
        local += ("login",)
    _write_settings(tmp_path / "testence.json", config)
    monkeypatch.setattr(
        "testence.readiness._run_check", lambda *_a, **_kw: pytest.fail("unexpected I/O")
    )
    with pytest.raises(ReadinessError):
        scope = False if case == "bad_scope" else ReadinessScope(common=common, scenario_http=local)
        prepare_plan(plan, tmp_path, scope=scope, apply_fixes=case == "apply_fixes")


@pytest.mark.parametrize("limit", [None, False, 99, 100.0, "100", 501])
def test_local_connect_limit_is_bounded_by_http_timeout(tmp_path, limit):
    check = {
        "id": "local",
        "type": "http",
        "url": "http://127.0.0.1",
        "timeout_ms": 500,
        "connect_timeout_ms": limit,
    }
    with pytest.raises(ReadinessError, match="local.connect_timeout_ms"):
        prepare_plan(_http_plan(tmp_path, [check]), tmp_path)


@pytest.mark.parametrize(
    "host",
    [
        "localhost",
        "127.0.0.1.example",
        "127.0.0.1@other",
        "[2001:db8::1]",
        "192.0.2.1",
        "user@127.0.0.1",
    ],
)
def test_local_connect_limit_needs_literal_loopback_before_batch(tmp_path, monkeypatch, host):
    plan = _http_plan(
        tmp_path,
        [
            _http("first"),
            {"id": "bad", "type": "http", "url": f"https://{host}/", "connect_timeout_ms": 100},
        ],
    )
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: pytest.fail("unexpected request"))
    with pytest.raises(ReadinessError, match="bad.connect_timeout_ms"):
        prepare_plan(plan, tmp_path, http_workers=2)


@pytest.mark.parametrize("scheme,host", [("http", "127.0.0.1"), ("https", "[::1]")])
def test_local_connect_restores_timeout_before_tls_and_http(tmp_path, monkeypatch, scheme, host):
    import socket
    import ssl

    events = []

    class Socket:
        def settimeout(self, timeout):
            events.append(("restore", timeout))

        def setsockopt(self, *args):
            pass

        def sendall(self, *args):
            events.append("request")
            raise TimeoutError("private")

        def close(self):
            pass

    def connect(address, timeout, source):
        events.append(("connect", timeout))
        return Socket()

    def tls(self, sock, **kwargs):
        events.append("tls")
        return sock

    monkeypatch.setattr("socket.create_connection", connect)
    monkeypatch.setattr(ssl.SSLContext, "wrap_socket", tls)
    monkeypatch.setattr("urllib.request.getproxies", lambda: {})
    url = f"{scheme}://{host}:8080/check"
    check = {
        "id": "local",
        "type": "http",
        "url": url + "?token=private",
        "timeout_ms": 3750,
        "connect_timeout_ms": 250,
    }
    report = prepare_plan(_http_plan(tmp_path, [check]), tmp_path)
    assert events == [
        ("connect", 0.25),
        ("restore", 3.75),
        *(["tls"] if scheme == "https" else []),
        "request",
    ]
    assert report["checks"][0]["detail"] == f"GET {url} failed: URLError"
    assert report["status"] == "blocked"
    assert socket.create_connection is connect


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_local_connect_limit_does_not_apply_to_proxy(tmp_path, monkeypatch, scheme):
    events = []

    def connect(address, timeout, source):
        events.append((address, timeout))
        raise ConnectionRefusedError

    monkeypatch.setattr("socket.create_connection", connect)
    monkeypatch.setattr("urllib.request.getproxies", lambda: {scheme: "http://proxy.test:8081"})
    monkeypatch.setattr("urllib.request.proxy_bypass", lambda host: False)
    check = {
        "id": "local",
        "type": "http",
        "url": f"{scheme}://127.0.0.1/",
        "timeout_ms": 3750,
        "connect_timeout_ms": 250,
    }
    report = prepare_plan(_http_plan(tmp_path, [check]), tmp_path)
    assert events == [(("proxy.test", 8081), 3.75)]
    assert report["status"] == "blocked"


def test_local_connect_limit_stops_at_redirect_and_rejects_foreign_answer(tmp_path, monkeypatch):
    calls = []

    class Socket:
        def settimeout(self, timeout):
            assert timeout == 4.0

        def setsockopt(self, *args):
            pass

        def sendall(self, *args):
            pass

        def close(self):
            pass

        def makefile(self, *args):
            if len(calls) == 1:
                return BytesIO(b"HTTP/1.1 302 Found\r\nLocation: http://example.test/other\r\n\r\n")
            return BytesIO(b"HTTP/1.1 200 OK\r\n\r\n")

    def connect(address, timeout, source):
        calls.append((address, timeout))
        return Socket()

    monkeypatch.setattr("socket.create_connection", connect)
    monkeypatch.setattr("urllib.request.getproxies", lambda: {})
    check = {
        "id": "local",
        "type": "http",
        "url": "http://127.0.0.1/",
        "timeout_ms": 4000,
        "connect_timeout_ms": 250,
    }
    report = prepare_plan(_http_plan(tmp_path, [check]), tmp_path)
    assert calls == [(("127.0.0.1", 80), 0.25), (("example.test", 80), 4.0)]
    assert report["status"] == "blocked"
    assert "redirected to another origin" in report["checks"][0]["detail"]


@pytest.mark.parametrize("workers", [1, 2])
@pytest.mark.parametrize(
    "change",
    [
        {"equals": True},
        {"json_pointer": None, "equals": None},
        {"json_pointer": "ready"},
        {"json_pointer": "/key~2"},
    ],
)
def test_invalid_json_requirement_cannot_degrade_to_a_status_check(
    tmp_path, monkeypatch, workers, change
):
    plan = _http_plan(tmp_path, [{**_http("seed"), **change}])
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: pytest.fail("unexpected request"))
    with pytest.raises(ReadinessError, match="seed.json_pointer"):
        prepare_plan(plan, tmp_path, http_workers=workers)


@pytest.mark.parametrize(
    ("body", "pointer", "expected", "ready"),
    [
        (1, "", True, False),
        (False, "", 0, False),
        ({"rows": [{"ready": 1}]}, "/rows", [{"ready": True}], False),
        ([1, 2], "/-1", 2, False),
        ([1, 2], "/01", 2, False),
        ("ok", "/0", "o", False),
        ({"a/b~c": {"01": True}}, "/a~1b~0c/01", True, True),
        ({"rows": [{"ready": True}]}, "/rows", [{"ready": True}], True),
        ([0, 1.0], "/1", 1, True),
        ({"ok": None}, "/ok", None, True),
    ],
)
def test_http_json_proof_respects_pointer_and_boolean_identity(
    tmp_path, monkeypatch, body, pointer, expected, ready
):
    class Response(BytesIO):
        status = 200

    plan = _http_plan(tmp_path, [{**_http("seed"), "json_pointer": pointer, "equals": expected}])
    monkeypatch.setattr(
        "urllib.request.urlopen", lambda *a, **k: Response(json.dumps(body).encode())
    )
    report = prepare_plan(plan, tmp_path)
    assert report["checks"][0]["ok"] is ready
    assert (report["status"] == "ready") is ready
    assert "private" not in json.dumps(report)


@pytest.mark.parametrize("workers", [1, 2])
@pytest.mark.parametrize(
    "change",
    [
        {"equals": False},
        {"json_pointer": None},
        {"json_pointer": "/bad~"},
        {"json_pointer": "", "equals": float("nan")},
        {"status": True},
        {"url": "http://127.0.0.1/other"},
        {"type": "env", "variables": []},
        {"type": "file", "path": ""},
    ],
)
def test_invalid_last_condition_rejects_all_work(tmp_path, monkeypatch, workers, change):
    from testence.contracts import load_plan
    from testence.readiness import check_plan_bindings

    last = _http("last") if "type" not in change else {"id": "last"}
    plan = _http_plan(tmp_path, [_http("first"), {**last, **change}])

    def forbidden(*args, **kwargs):
        pytest.fail("no probes before validating the final check")

    for name in ("_initial_checks", "_run_check", "_apply_fix", "create_engine"):
        monkeypatch.setattr("testence.readiness." + name, forbidden)
    with pytest.raises(ReadinessError, match="last"):
        check_plan_bindings(load_plan(plan), tmp_path)
    with pytest.raises(ReadinessError, match="last"):
        prepare_plan(plan, tmp_path, http_workers=workers)


@pytest.mark.parametrize(
    "body",
    [
        b'{"ok":false,"ok":true}',
        b'{"flags":{"x":1,"x":1},"ok":true}',
        b'{"ok":true,"other":NaN}',
        b'{"ok":true,"other":Infinity}',
    ],
)
def test_no_ambiguous_json_fixture(tmp_path, monkeypatch, body):
    class Response(BytesIO):
        status = 200

    plan = _http_plan(tmp_path, [{**_http("seed"), "json_pointer": "/ok", "equals": True}])
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: Response(body))
    report = prepare_plan(plan, tmp_path)
    assert report["status"] == "blocked"
    assert report["checks"][0]["detail"].endswith("did not return JSON")
    assert "private" not in json.dumps(report)


@pytest.mark.parametrize("workers", [1, 2])
def test_parse_http_once_per_prepare_and_observe_again(tmp_path, monkeypatch, workers):
    from testence import readiness

    plan = _http_plan(tmp_path, [_http("first"), _http("last")])
    seen = []
    original = readiness._http_parameters

    def parameters(check, settings):
        seen.append(("parsed", check["id"]))
        return original(check, settings)

    def send(check, settings, url, statuses, timeout_ms):
        seen.append(("sent", check["id"]))
        assert url.endswith("/" + check["id"] + "?token=private")
        return available, "synthetic"

    monkeypatch.setattr(readiness, "_http_parameters", parameters)
    monkeypatch.setattr(readiness, "_http_get", send)
    for available in (True, False, True):
        seen.clear()
        report = prepare_plan(plan, tmp_path, http_workers=workers)
        assert (report["status"] == "ready") is available
        assert seen[:2] == [("parsed", "first"), ("parsed", "last")]
        assert sorted(seen[2:]) == [("sent", "first"), ("sent", "last")]
