"""An existing ID does not guarantee that the approved question was asked."""

import json
from copy import deepcopy
from io import BytesIO

import pytest

from testence.cli import main
from testence.contracts import DocumentError, load_plan, validate_document
from testence.contracts._validation import ContractError
from testence.readiness import ReadinessError, ReadinessScope, check_plan_bindings, prepare_plan

KEY = "x-testence-readiness"
PINS = KEY + "-digests"


def write(path, doc):
    path.write_text(json.dumps(doc), encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    plan = tmp_path / "plan.json"
    write(
        plan,
        {
            "schema": "testence/planspec/2",
            "project_id": "store",
            "id": "order",
            "title": "Order",
            "claims": [{"id": "saved", "statement": "Cart", "oracles": ["ui"]}],
            "scenarios": [{"id": "checkout", "title": "Order", "claims": ["saved"]}],
            "assertions": [{"id": "row", "claim_id": "saved", "oracle": "ui"}],
            KEY: {"checkout": ["cart", "client", "seed"]},
        },
    )
    config = {
        "project_id": "store",
        "base_url": "http://127.0.0.1:1/shop",
        "profiles": {"other": {"base_url": "http://127.0.0.1:2/shop"}},
        "readiness": {
            "schema": "testence/readiness/1",
            "checks": [
                {
                    "type": "http",
                    "id": "cart",
                    "path": "/cart?owner=synthetic-private",
                    "json_pointer": "/items/0",
                    "equals": {"ok": True, "name": "synthetic-private"},
                    "status": [200, 201],
                },
                {"type": "env", "id": "client", "variables": ["STORE_A", "STORE_B"]},
                {"type": "file", "id": "seed", "path": "fixture"},
                {"type": "http", "id": "global", "path": "/health"},
            ],
            "scenarios": {
                "checkout": ["cart", "client", "seed", "global"],
                "browse": ["global"],
            },
        },
    }
    write(tmp_path / "testence.json", config)
    return plan, config


def args(plan):
    return ["plan", "validate", str(plan), "--check-bindings", str(plan.parent), "--json"]


def pin(plan, capsys):
    original = load_plan(plan)
    assert main([*args(plan), "--draft-readiness"]) == 0
    captured = capsys.readouterr()
    assert "synthetic-private" not in captured.out and "STORE_A" not in captured.out
    summary = json.loads(captured.out)
    assert summary["bindings_valid"] and "status" not in summary
    draft = summary["readiness_draft"]
    assert original.digest == load_plan(plan).digest
    doc = {**json.loads(plan.read_text()), **draft}
    validate_document(doc, "planspec.schema.json")
    write(plan, doc)
    assert original.digest != load_plan(plan).digest
    return draft


def test_offline_draft_preserves_minimum_without_contacting_target(project, monkeypatch, capsys):
    plan, config = project
    monkeypatch.setattr("testence.readiness.create_engine", lambda *a, **k: pytest.fail("engine"))
    assert main(args(plan)) == 0
    assert "readiness_draft" not in json.loads(capsys.readouterr().out)
    draft = pin(plan, capsys)
    assert set(draft[PINS]) == {"cart", "client", "seed"}
    assert main([*args(plan), "--draft-readiness"]) == 0
    assert json.loads(capsys.readouterr().out)["readiness_draft"] == draft
    doc = json.loads(plan.read_text())
    del doc[KEY], doc[PINS]
    write(plan, doc)
    fresh = pin(plan, capsys)
    assert set(fresh[PINS]) == {"cart", "client", "seed", "global"}
    assert fresh[KEY]["checkout"] == config["readiness"]["scenarios"]["checkout"]


@pytest.mark.parametrize("missing", ["--json", "--check-bindings"])
def test_draft_requires_explicit_offline_output(project, capsys, missing):
    plan, _ = project
    cmd = args(plan)
    cmd = cmd[:-1] if missing == "--json" else cmd[:3] + cmd[-1:]
    assert main([*cmd, "--draft-readiness"]) == 2
    assert "--draft-readiness" in capsys.readouterr().err


@pytest.mark.parametrize(
    "index,change",
    [
        (0, {"path": "/catalog"}),
        (0, {"path": "/cart?owner=other"}),
        (0, {"status": [200, 201, 404]}),
        (0, {"json_pointer": "/items/1"}),
        (0, {"equals": {"ok": 1, "name": "synthetic-private"}}),
        (0, {"timeout_ms": 1050}),
        (0, {"connect_timeout_ms": 150}),
        (0, {"fix": {"argv": ["do-not-run", "synthetic-private"]}}),
        (0, "drop_body"),
        (0, "drop_equals"),
        (0, "absolute"),
        (0, "kind"),
        (0, "base_path"),
        (1, {"variables": ["STORE_A"]}),
        (2, {"path": "different"}),
    ],
)
def test_known_id_with_changed_check_never_runs(project, monkeypatch, capsys, index, change):
    plan, config = project
    pin(plan, capsys)
    cfg = config["readiness"]
    check = cfg["checks"][index]
    if change == "drop_body":
        del check["json_pointer"], check["equals"]
    elif change == "drop_equals":
        del check["equals"]
    elif change == "absolute":
        check["url"] = config["base_url"] + check.pop("path")
    elif change == "kind":
        cfg["checks"][index] = {"id": "cart", "type": "file", "path": "fixture"}
    elif change == "base_path":
        config["base_url"] += "/other"
    else:
        check.update(change)
    write(plan.parent / "testence.json", config)

    def forbidden(*args, **kwargs):
        pytest.fail("no browser, HTTP, or fix before definition validation")

    for name in ("_initial_checks", "_run_check", "_apply_fix", "create_engine"):
        monkeypatch.setattr("testence.readiness." + name, forbidden)
    for cmd in (
        args(plan),
        [*args(plan), "--draft-readiness"],
        ["plan", "prepare", str(plan), "--project", str(plan.parent), "--apply-fixes"],
    ):
        assert main(cmd) == 2
        output = capsys.readouterr()
        assert "synthetic-private" not in output.err and not output.out
        assert f"readiness definition changed: {check['id']}" in output.err
    scope = ReadinessScope(common=("client", "seed", "global"), scenario_http=("cart",))
    with pytest.raises(ReadinessError, match="definition changed"):
        prepare_plan(plan, plan.parent, scope=scope)


def test_pins_allow_another_host_and_equivalent_sets_but_keep_fresh_checks(
    project, monkeypatch, capsys
):
    plan, config = project
    pin(plan, capsys)
    checks = config["readiness"]["checks"]
    checks[0]["status"].reverse()
    checks[0]["equals"] = dict(reversed(list(checks[0]["equals"].items())))
    checks[1]["variables"].reverse()
    checks.reverse()
    write(plan.parent / "testence.json", config)
    (plan.parent / "fixture").touch()
    for name in ("STORE_A", "STORE_B"):
        monkeypatch.setenv(name, "synthetic-private")
    hits = []

    class Response(BytesIO):
        status = 200

    def request(req, **kwargs):
        hits.append(req.full_url.split("?")[0])
        return Response(
            json.dumps({"items": [{"ok": available, "name": "synthetic-private"}]}).encode()
        )

    monkeypatch.setattr("urllib.request.urlopen", request)
    check_plan_bindings(load_plan(plan), plan.parent, profile="other")
    for available in (True, False, True):
        result = prepare_plan(plan, plan.parent, profile="other")
        assert (result["status"] == "ready") is available
        assert "synthetic-private" not in json.dumps(result)
    assert hits == ["http://127.0.0.1:2/shop/health", "http://127.0.0.1:2/shop/cart"] * 3


def test_partial_or_malformed_digests_fail_plan_validation(project, capsys):
    plan, _ = project
    pin(plan, capsys)
    doc = json.loads(plan.read_text())
    malformed = [None, {}, {"cart": False}, {"cart": "sha256:" + "0" * 63}]
    for bad in malformed:
        with pytest.raises(DocumentError):
            validate_document({**doc, PINS: bad}, "planspec.schema.json")
    for bad in [*malformed, {"cart": doc[PINS]["cart"]}, {**doc[PINS], "extra": doc[PINS]["cart"]}]:
        write(plan, {**doc, PINS: bad})
        with pytest.raises(ContractError, match=PINS):
            load_plan(plan)
    unbound = deepcopy(doc)
    del unbound[KEY]
    write(plan, unbound)
    with pytest.raises(ContractError, match=PINS):
        load_plan(plan)
