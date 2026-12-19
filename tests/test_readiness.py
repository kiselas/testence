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
