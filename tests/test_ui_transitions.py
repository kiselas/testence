"""Only an approved action sequence can connect the before and after results."""

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from testence.assurance import evaluate_attempt
from testence.contracts import PlanSpec, load_plan
from testence.contracts._validation import ContractError
from testence.debug import debug
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors

ROOT = Path(__file__).resolve().parents[1]


def run(root, group):
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "bench/transition_proof.py"),
            "--group",
            group,
            "--policy",
            "strict",
            "--out",
            str(root),
        ],
        cwd=ROOT,
        timeout=300,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return json.loads((root / "result.json").read_text())


@pytest.fixture(scope="module")
def valid(tmp_path_factory):
    directory = tmp_path_factory.mktemp("transition") / "valid"
    data = run(directory, "valid")
    assert data["pytest"] == data["quality"] == 0
    assert data["reads"] == {"reference": 1, "setup-read": 2}
    return directory, load_run(directory / "runs" / data["id"])


def test_another_screen_extra_gesture_and_duplicate_click_fail_review(tmp_path):
    data = run(tmp_path / "gaps", "gaps")
    assert data["pytest"] == 0 and data["quality"] == 10
    assert data["writes"] == {
        "prior-screen": 1,
        "other-button": 1,
        "double-click": 2,
        "other-result": 1,
    }
    assert data["reads"] == dict.fromkeys(data["writes"], 1)


def test_exact_transition_and_intermediate_api_read_are_valid(valid):
    root, events = valid
    plan = load_plan(root / "plan.json")
    assert not ui_plan_errors(LoadedRun.from_events(events), plan)


@pytest.mark.parametrize(
    "method", ["GET", "HEAD", "OPTIONS", "POST", "PUT", "DELETE", "PATCH", None]
)
def test_transition_rejects_writes_by_the_test_client(valid, method):
    root, events = valid
    plan = load_plan(root / "plan.json")
    rows = deepcopy(events)
    click = next(
        e
        for e in rows
        if e["kind"] == "step.start" and e.get("operation", {}).get("method") == "click"
    )
    rows.insert(
        rows.index(click),
        {**click, "kind": "api.request", "method": method, "event_id": "gw0:9999"},
    )
    errors = ui_plan_errors(LoadedRun.from_events(rows), plan)
    if method in ("GET", "HEAD", "OPTIONS"):
        assert not errors
    else:
        assert len(errors) == 1 and "unexpected test API request" in errors[0]


@pytest.mark.parametrize(
    "damage",
    [
        "native",
        "extra-start",
        "extra-end",
        "wrong-target",
        "wrong-before",
        "inexact",
        "missing-before",
        "omit-action",
        "different-worker",
    ],
)
def test_damage_to_transition_is_rejected(valid, damage):
    root, events = valid
    rows = deepcopy(events)
    plan = load_plan(root / "plan.json")
    before = next(e for e in rows if e.get("assertion_id") == "a.ready")
    start = next(
        e
        for e in rows
        if e["kind"] == "step.start"
        and e.get("step") == before["step"]
        and e.get("proof_id") == before["proof_id"]
    )
    click = next(
        e
        for e in rows
        if e.get("proof_id") == before["proof_id"]
        and (e.get("operation") or {}).get("method") == "click"
    )
    if damage in {"native", "extra-start", "extra-end"}:
        kind = {"native": "native.used", "extra-start": "step.start", "extra-end": "step.end"}[
            damage
        ]
        rows.insert(
            rows.index(click), {**click, "kind": kind, "step": "s999", "event_id": "gw0:9999"}
        )
    elif damage == "wrong-before":
        before["expected"]["text"] = "Saved"
    elif damage == "wrong-target":
        before["expected"]["target"] = start["target"] = "testid='another'"
    elif damage == "inexact":
        before["expected"]["exact"] = False
    elif damage == "missing-before":
        rows.remove(before)
    elif damage == "omit-action":
        rows.remove(click)
    elif damage == "different-worker":
        click["worker"] = "other"
    assert ui_plan_errors(LoadedRun.from_events(rows), plan)


@pytest.mark.parametrize(
    "damage",
    [
        "missing-rule",
        "same-text",
        "no-expected",
        "no-actions",
        "another-target",
        "cycle",
        "both",
        "foreign",
        "reused",
        "missing-claim",
        "wrong-method",
    ],
)
def test_ambiguous_transition_fails_plan_validation(valid, damage):
    root, _ = valid
    doc = json.loads((root / "plan.json").read_text())
    # The transition contract also applies to plans without a storage rule.
    del doc["x-testence-persistence"]
    rules = doc["x-testence-ui"]
    before, after = rules["a.ready"], rules["a.visible"]
    if damage == "missing-rule":
        del rules["a.ready"]
    elif damage == "same-text":
        doc["assertions"][0]["expected"] = " Saved "
    elif damage == "no-expected":
        del doc["assertions"][0]["expected"]
    elif damage == "no-actions":
        del after["actions"]
    elif damage == "another-target":
        before["target"] = "testid='another'"
    elif damage == "cycle":
        before.update(transition_from="a.visible", actions=after["actions"])
    elif damage == "both":
        after["actions_after"] = "a.ready"
    elif damage == "foreign":
        after["transition_from"] = "a.stored"
    elif damage == "reused":
        doc["assertions"].append({**doc["assertions"][1], "id": "a.another"})
        rules["a.another"] = deepcopy(after)
    elif damage == "missing-claim":
        doc["scenarios"].append(
            {"id": "another", "title": "No previous state", "claims": ["visible"]}
        )
    elif damage == "wrong-method":
        before["check"] = "expect_visible"
    with pytest.raises(ContractError, match="transition_from"):
        PlanSpec.from_dict(doc)


def test_read_only_initial_state_and_opposite_enabled_result(tmp_path):
    doc = {
        "schema": "testence/planspec/2",
        "id": "lock",
        "project_id": "audit",
        "title": "Lock",
        "scenarios": [{"id": "lock", "title": "Lock", "claims": ["before", "after"]}],
        "claims": [dict(id=k, statement=k, oracles=["ui"]) for k in ("before", "after")],
        "assertions": [
            dict(id="a." + k, claim_id=k, oracle="ui", expected=value)
            for k, value in (("before", "enabled"), ("after", "disabled"))
        ],
        "x-testence-ui": {
            "a.before": dict(check="expect_enabled", target="testid='save'"),
            "a.after": dict(
                check="expect_disabled",
                target="testid='save'",
                actions=[dict(method="click", target="testid='save'")],
                transition_from="a.before",
            ),
        },
    }
    (tmp_path / "testence.json").write_text(
        json.dumps({"project_id": "audit", "base_url": "http://127.0.0.1:1"})
    )
    (tmp_path / "plan.json").write_text(json.dumps(doc))
    (tmp_path / "test_lock.py").write_text("""import pytest
from testence.engine import Target

@pytest.mark.testence(plan="plan.json",case_id="lock",claims=["before","after"])
def test_lock(ex):
    ex.goto("data:text/html,<button data-testid='save' onclick='this.disabled=true'>Lock</button>")
    target=Target("testid","save")
    ex.expect_enabled(target,assertion_id="a.before",claim_id="before")
    ex.click(target)
    ex.expect_disabled(target,assertion_id="a.after",claim_id="after")
""")
    result = debug(tmp_path, "test_lock.py::test_lock")
    assert result["exit_code"] == 0, result["output_tail"]
    plan = load_plan(tmp_path / "plan.json")
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    assert not ui_plan_errors(run, plan)
    # No approved actions precede the first state. A write inside that
    # observation must still leave exactly the second state supported.
    pos = next(i for i, e in enumerate(run.events) if e.get("assertion_id") == "a.before")
    end = next(e for e in run.events if e["kind"] == "test.end")
    for offset in (0, 1):
        for method in ("POST", "GET", None):
            event = {
                **run.events[pos],
                "kind": "api.request",
                "method": method,
                "event_id": "gw0:9999",
            }
            run.events.insert(pos + offset, event)
            state = evaluate_attempt(run.events, end)
            errors = ui_plan_errors(run, plan)
            run.events.pop(pos + offset)
            if method == "GET":
                assert state["assurance"] == "verified" and not errors
            else:
                assert state["assurance"] == "unverified"
                assert state["observed_required_assertions"] == 1
                assert len(errors) == 1 and "a.before: unexpected test API request" in errors[0]
                assert "a.before" in state["assurance_reasons"][0]
    for aid, flag in (("a.before", True), ("a.after", False)):
        observation = next(e for e in run.events if e.get("assertion_id") == aid)
        original = deepcopy(observation)
        for actual in (
            {"status": 200},
            {"target": "testid='save'"},
            {**original["actual"], "enabled": int(flag)},
            {**original["actual"], "enabled": not flag},
        ):
            observation["actual"] = actual
            assert any(
                aid in error and "enabled state" in error for error in ui_plan_errors(run, plan)
            )
            attempt = [e for e in run.events if e.get("test")]
            terminal = next(e for e in attempt if e["kind"] == "test.end")
            assert evaluate_attempt(attempt, terminal)["assurance"] == "unverified"
        observation.update(original)
    assert not ui_plan_errors(run, plan)
    next(e for e in run.events if e.get("assertion_id") == "a.after")["actual"]["enabled"] = True
    assert any("enabled state" in error for error in ui_plan_errors(run, plan))
    doc["assertions"][1]["expected"] = "enabled"
    with pytest.raises(ContractError, match="transition_from"):
        PlanSpec.from_dict(doc)
