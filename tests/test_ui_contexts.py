"""The same button in two browsers needs two correctly owned clicks."""

import json
from collections import UserDict
from pathlib import Path

import pytest

from testence.ci import evaluate_ci
from testence.contracts import PlanSpec, load_plan
from testence.contracts._validation import ContractError, known_fields, mapping
from testence.debug import debug
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors


def doc():
    labels = {"left": "Left", "right": "Right", "sent": "Left done", "received": "Right done"}
    click = {"method": "click", "target": "testid='confirm'"}
    rules = {k: {"check": "expect_text", "target": "testid='state'"} for k in labels}
    rules["sent"].update(context_from="left", actions=[click.copy()])
    rules["received"].update(
        context_from="right",
        actions_after="right",
        actions=[dict(click, context_from="left"), click.copy()],
    )
    return {
        "schema": "testence/planspec/2",
        "id": "pair",
        "project_id": "audit",
        "title": "Two devices",
        "scenarios": [{"id": "confirm", "title": "Confirm on each device", "claims": ["both"]}],
        "claims": [{"id": "both", "statement": "Both devices confirmed", "oracles": ["ui"]}],
        "assertions": [
            dict(id=k, claim_id="both", oracle="ui", expected=v) for k, v in labels.items()
        ],
        "x-testence-ui": rules,
    }


def test_context_rules_survive_load():
    data = doc()
    assert PlanSpec.from_dict(data).extensions["x-testence-ui"] == data["x-testence-ui"]


@pytest.mark.parametrize("kind", [dict, UserDict])
def test_context_fields_still_reject_all_unknowns_in_sorted_order(kind):
    spec = kind({"context_from": "left", "method": "click"})
    assert mapping(spec, "rule") is spec
    fields = {"method", "context_from"}
    known_fields(spec, fields, "rule")
    spec.update(unreviewed=True, actor="other")
    with pytest.raises(ContractError, match=r"unknown field\(s\): actor, unreviewed$"):
        known_fields(spec, fields, "rule")
    with pytest.raises(ContractError, match="must be an object"):
        mapping(list(spec), "rule")


def test_group_cannot_supply_its_own_context():
    data = doc()
    rules = data["x-testence-ui"]
    rules["left"].update(together="both", target="css='.left'")
    rules["right"].update(together="both", target="css='.right'", context_from="left")
    with pytest.raises(ContractError, match="cycle in context_from"):
        PlanSpec.from_dict(data)


@pytest.mark.parametrize(
    "damage",
    [
        "cycle",
        "mixed-cycle",
        "self",
        "unknown",
        "blank",
        "unbound",
        "partial",
        "other-case",
        "action-only",
        "transition",
        "group",
        "optional",
    ],
)
def test_invalid_context_fails_during_loading(damage):
    data = doc()
    rules = data["x-testence-ui"]
    result = rules["received"]
    if damage == "cycle":
        rules["left"]["context_from"] = "received"
    elif damage == "mixed-cycle":
        rules["left"].update(
            actions_after="received", actions=[dict(method="click", target="testid='confirm'")]
        )
    elif damage == "self":
        result["context_from"] = "received"
    elif damage == "unknown":
        result["actions"][0]["context_from"] = "absent"
    elif damage == "blank":
        result["context_from"] = " "
    elif damage == "unbound":
        del rules["left"]
    elif damage == "partial":
        del result["context_from"]
    elif damage == "other-case":
        data["claims"].append(dict(id="another", statement="Other case", oracles=["ui"]))
        data["assertions"][0]["claim_id"] = "another"
        data["scenarios"].append(dict(id="other", title="Other", claims=["another"]))
    elif damage == "action-only":
        for rule in rules.values():
            rule.pop("context_from", None)
    elif damage == "transition":
        result["transition_from"] = result.pop("actions_after")
    elif damage == "group":
        for key in ("sent", "received"):
            rules[key].update(together="both", target=f"css='.{key}'")
    else:
        data["assertions"][0]["required"] = False
        del rules["left"]
    with pytest.raises(ContractError, match="context_from"):
        PlanSpec.from_dict(data)


CASE = r"""import pytest
from testence.engine import Target

@pytest.mark.testence(plan="pair.json",case_id="confirm",claims=["both"])
def test_pair(ex):
    left=ex.engine
    right=left.sibling()
    state=Target("testid","state")
    button=Target("testid","confirm")
    ex.record_browser_context()
    try:
        for engine, name in ((left,"Left"),(right,"Right")):
            ex.engine=engine
            ex.goto('data:text/html,<output data-testid="state">'+name+'</output><button data-testid="confirm" onclick="document.querySelector(\'output\').textContent+=\' done\'">Confirm</button>')
            ex.expect_text(state,name,assertion_id=name.lower(),claim_id="both")
        for engine, name, aid in ((left,"Left","sent"),(right,"Right","received")):
            ex.engine=engine
            ex.click(button)
            ex.expect_text(state,name+" done",assertion_id=aid,claim_id="both")
    finally:
        ex.engine=left
        right.stop()
"""


@pytest.fixture(scope="module")
def observed(tmp_path_factory):
    return _run_pair(tmp_path_factory.mktemp("paired"), doc())


def _run_pair(root, document):
    (root / "testence.json").write_text(
        json.dumps({"project_id": "audit", "base_url": "http://127.0.0.1:1"})
    )
    path = root / "pair.json"
    path.write_text(json.dumps(document))
    (root / "test_pair.py").write_text(CASE)
    result = debug(root, "test_pair.py::test_pair")
    assert result["exit_code"] == 0, result["output_tail"]
    checked = evaluate_ci(
        run_dir=result["run_dir"], run_id=result["run_id"], test_exit=0, ui_plan=path
    )
    assert checked["final_exit"] == 0, checked["quality"]["errors"]
    return Path(result["run_dir"]), load_plan(path)


def test_result_only_context_without_action_rules(observed, tmp_path):
    directory, original = observed
    data = doc()
    for rule in data["x-testence-ui"].values():
        rule.pop("actions", None)
        rule.pop("actions_after", None)
    result_dir, plan = _run_pair(tmp_path, data)
    run = LoadedRun.from_events(load_run(directory))
    assert any("changed approved" in error for error in ui_plan_errors(run, plan))
    start = next(e for e in run.events if e["kind"] == "test.start")
    assert start["plan_digest"] == original.digest
    start["plan_digest"] = plan.digest
    assert any("different attempt" in error for error in ui_plan_errors(run, plan))
    # Only the independent replay actually ran with the result-only plan.
    run = LoadedRun.from_events(load_run(result_dir))
    assert ui_plan_errors(run, plan) == []
    pairs = [e for e in run.events if e.get("operation", {}).get("method") == "expect_text"]
    for edge in pairs[-2:]:
        edge["operation"]["browser_context"] = pairs[0]["operation"]["browser_context"]
    assert any("browser context of right" in error for error in ui_plan_errors(run, plan))


@pytest.mark.parametrize(
    "damage",
    [
        "left",
        "right",
        "result",
        "missing",
        "empty",
        "one-edge",
        "collapsed",
        "attempt",
        "worker",
        "swapped",
        "reuse",
        "late-anchor",
        "anchor-id",
        "failed-anchor",
        "wrong-source-attempt",
    ],
)
def test_two_live_engines_and_altered_evidence(observed, damage):
    directory, plan = observed
    run = LoadedRun.from_events(load_run(directory))
    assert ui_plan_errors(run, plan) == []

    def edges(method):
        return [e for e in run.events if e.get("operation", {}).get("method") == method]

    clicks = edges("click")
    checks = edges("expect_text")
    assert len(clicks) == 4 and len(checks) == 8
    first, second = clicks[:2], clicks[2:]
    left, right = (
        checks[0]["operation"]["browser_context"],
        checks[2]["operation"]["browser_context"],
    )
    assert left != right

    def move(pair, ctx):
        for event in pair:
            event["operation"]["browser_context"] = ctx

    if damage in {"left", "swapped"}:
        move(first, right)
    if damage in {"right", "swapped"}:
        move(second, left)
    elif damage == "result":
        move(checks[-2:], left)
    elif damage == "missing":
        for event in first:
            del event["operation"]["browser_context"]
    elif damage == "empty":
        move(checks[-2:], "")
    elif damage == "one-edge":
        move(first[:1], right)
    elif damage == "collapsed":
        move(checks + clicks, left)
    elif damage in {"attempt", "worker"}:
        for event in second:
            event["attempt_id" if damage == "attempt" else "worker"] = "other"
    elif damage == "reuse":
        for event in first:
            run.events.remove(event)
    elif damage == "late-anchor":
        start, end = map(run.events.index, checks[:2])
        segment = run.events[start : end + 1]
        del run.events[start : end + 1]
        pos = run.events.index(first[-1]) + 1
        run.events[pos:pos] = segment
    elif damage == "anchor-id":
        move(checks[:2], None)
    elif damage == "failed-anchor":
        next(e for e in run.events if e["kind"] == "assertion" and e["assertion_id"] == "left")[
            "outcome"
        ] = "failed"
    elif damage == "wrong-source-attempt":
        start, end = map(run.events.index, checks[:2])
        for event in run.events[start : end + 1]:
            event["attempt_id"] = "other"
    errors = ui_plan_errors(run, plan)
    assert any(" / received:" in msg for msg in errors), errors
