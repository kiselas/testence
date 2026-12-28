"""Repeated saves need their own actions when the reviewer pins a boundary."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from testence.ci import QUALITY_FAILURE_EXIT, evaluate_ci
from testence.contracts import load_plan
from testence.debug import debug
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors, ui_rules


def plan():
    first = {
        "check": "expect_text",
        "target": "testid='message'",
        "actions": [
            {"method": "fill", "target": "role='textbox' name='Order'"},
            {"method": "click", "target": "role='button' name='Save'"},
        ],
    }
    return {
        "schema": "testence/planspec/2",
        "id": "edits",
        "project_id": "shop",
        "title": "Two saves",
        "scenarios": [{"id": "save", "title": "Change order twice", "claims": ["one", "two"]}],
        "claims": [
            {"id": cid, "statement": f"Confirm change {cid}", "oracles": ["ui"]}
            for cid in ("one", "two")
        ],
        "assertions": [
            {"id": f"a.{cid}", "claim_id": cid, "oracle": "ui", "expected": "Saved"}
            for cid in ("one", "two")
        ],
        "x-testence-ui": {"a.one": first, "a.two": {**deepcopy(first), "actions_after": "a.one"}},
    }


TEST = """import pytest
from testence.engine import Target

FORM='''data:text/html,<label>Order<input oninput="document.querySelector('output').textContent='Pending'"></label>
<button onclick="document.querySelector('output').textContent='Saved'">Save</button>
<output data-testid="message">Pending</output>'''
field=Target("role","textbox",name="Order")
save=Target("role","button",name="Save")
message=Target("testid","message")

@pytest.mark.parametrize("both",[True,False])
@pytest.mark.testence(plan="approved.json",case_id="save",claims=["one","two"])
def test_save(ex,both):
    ex.goto(FORM)
    ex.fill(field,"order-1")
    ex.click(save)
    ex.expect_text(message,"Saved",assertion_id="a.one",claim_id="one")
    if both:
        ex.fill(field,"order-2")
        ex.click(save)
    ex.expect_text(message,"Saved",assertion_id="a.two",claim_id="two")
"""


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    root = tmp_path_factory.mktemp("two-saves")
    (root / "testence.json").write_text(
        json.dumps({"project_id": "shop", "base_url": "http://127.0.0.1:1"})
    )
    (root / "approved.json").write_text(json.dumps(plan()))
    (root / "test_save.py").write_text(TEST)
    return root


@pytest.fixture(scope="module")
def both(project):
    result = debug(project, "test_save.py::test_save[True]")
    assert result["exit_code"] == 0, result["output_tail"]
    return result


def receipt(result, project):
    return evaluate_ci(
        run_dir=result["run_dir"],
        run_id=result["run_id"],
        test_exit=0,
        ui_plan=project / "approved.json",
    )


def test_two_completed_saves(project, both):
    assert receipt(both, project)["final_exit"] == 0


def test_reviewed_unique_rule_requires_the_same_observation(tmp_path):
    approved = plan()
    approved["x-testence-ui"]["a.two"]["unique"] = True
    (tmp_path / "testence.json").write_text(
        json.dumps({"project_id": "shop", "base_url": "http://127.0.0.1:1"})
    )
    path = tmp_path / "approved.json"
    path.write_text(json.dumps(approved))
    (tmp_path / "test_save.py").write_text(
        TEST.replace('assertion_id="a.two"', 'unique=False,assertion_id="a.two"')
    )
    result = debug(tmp_path, "test_save.py::test_save[True]")
    assert result["exit_code"] == 0, result["output_tail"]
    assert receipt(result, tmp_path)["final_exit"] == 0
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    one, two = [e for e in run.events if e["kind"] == "assertion"]
    assert "unique" not in one["expected"] and "unique" not in one["actual"]
    assert two["expected"]["unique"] is two["actual"]["unique"] is True
    pinned = load_plan(path)
    for arm, field in (
        ("expected", "unique"),
        ("actual", "unique"),
        ("actual", "matched"),
        ("actual", "target"),
    ):
        original = two[arm].pop(field)
        assert any("a.two" in error for error in ui_plan_errors(run, pinned))
        two[arm][field] = original
    for arm in ("expected", "actual"):
        two[arm].pop("unique")
    assert any("missing unique text proof" in error for error in ui_plan_errors(run, pinned))


@pytest.mark.parametrize(
    "check,value",
    [("expect_text", 1), ("expect_text", False), ("expect_text", "true"), ("expect_visible", True)],
)
def test_only_literal_true_on_a_text_rule_can_request_uniqueness(tmp_path, check, value):
    approved = plan()
    approved["x-testence-ui"]["a.one"].update(check=check, unique=value)
    path = tmp_path / "approved.json"
    path.write_text(json.dumps(approved))
    with pytest.raises(ValueError, match="unique requires"):
        load_plan(path)


def test_repeated_observation_cannot_reuse_first_save(project):
    result = debug(project, "test_save.py::test_save[False]")
    assert result["exit_code"] == 0, result["output_tail"]
    checked = receipt(result, project)
    assert checked["final_exit"] == QUALITY_FAILURE_EXIT
    assert any(
        "a.two: missing ordered UI action fill after a.one and before check" in msg
        for msg in checked["quality"]["errors"]
    )


@pytest.mark.parametrize(
    "fault",
    [
        "fill",
        "click",
        "wrong_attempt",
        "wrong_worker",
        "straddle",
        "order",
        "late",
        "missing_anchor",
    ],
)
def test_action_window_respects_both_edges_and_attempt(project, both, fault):
    run = LoadedRun.from_events(load_run(Path(both["run_dir"])))
    approved = load_plan(project / "approved.json")
    assert not ui_plan_errors(run, approved)

    def pair(method):
        return [e for e in run.events if (e.get("operation") or {}).get("method") == method][-2:]

    fill, click, check = map(pair, ("fill", "click", "expect_text"))
    first_check = next(
        e for e in run.events if (e.get("operation") or {}).get("method") == "expect_text"
    )
    if fault in ("fill", "click"):
        for e in pair(fault):
            run.events.remove(e)
    elif fault in ("wrong_attempt", "wrong_worker"):
        for e in click:
            e["attempt_id" if fault == "wrong_attempt" else "worker"] = "other"
    elif fault == "straddle":
        run.events.remove(fill[0])
        run.events.insert(run.events.index(first_check), fill[0])
    elif fault == "order":
        for e in click:
            run.events.remove(e)
            run.events.insert(run.events.index(fill[0]), e)
    elif fault == "late":
        for e in click:
            run.events.remove(e)
        pos = run.events.index(check[1]) + 1
        run.events[pos:pos] = click
    else:
        run.events.remove(first_check)
    assert any("a.two:" in msg for msg in ui_plan_errors(run, approved))


@pytest.mark.parametrize(
    "position,method,blocked",
    [
        ("setup", "POST", False),
        ("anchor", "POST", True),
        ("fill", "PUT", True),
        ("between", "PATCH", True),
        ("click", "DELETE", True),
        ("after_click", "POST", True),
        ("after_click", None, True),
        ("after_click", "private-method", True),
        ("between", "GET", False),
        ("click", "OPTIONS", False),
        ("after_click", "HEAD", False),
        ("cleanup", "DELETE", False),
    ],
)
def test_reviewed_sequence_excludes_test_client_writes(project, both, position, method, blocked):
    run = LoadedRun.from_events(load_run(Path(both["run_dir"])))
    approved = load_plan(project / "approved.json")
    events = run.events
    edges = [i for i, e in enumerate(events) if (e.get("operation") or {}).get("method") == "fill"]
    checks = [
        i for i, e in enumerate(events) if (e.get("operation") or {}).get("method") == "expect_text"
    ]
    clicks = [
        i for i, e in enumerate(events) if (e.get("operation") or {}).get("method") == "click"
    ]
    offset = {
        "setup": edges[0],
        "anchor": checks[1] + 1,
        "fill": edges[2] + 1,
        "between": edges[3] + 1,
        "click": clicks[2] + 1,
        "after_click": checks[2],
        "cleanup": checks[3] + 1,
    }[position]
    request = dict(events[edges[2]], kind="api.request", event_id="gw0:9999", url="/private-path")
    if method:
        request["method"] = method
    events.insert(offset, request)
    errors = ui_plan_errors(run, approved)
    if blocked:
        assert len(errors) == 1
        assert "a.two: unexpected test API request during reviewed UI actions" in errors[0]
        assert "api.request #1 in attempt" in errors[0]
        assert "private" not in errors[0]
    else:
        assert not errors


@pytest.mark.parametrize(
    "fault", ["cycle", "self", "unknown", "api", "other_case", "empty", "optional"]
)
def test_anchor_must_be_an_earlier_required_ui_result(tmp_path, fault):
    doc = plan()
    rules = doc["x-testence-ui"]
    if fault == "cycle":
        rules["a.one"]["actions_after"] = "a.two"
    elif fault in ("self", "unknown"):
        rules["a.two"]["actions_after"] = "a.two" if fault == "self" else "no-such-id"
    elif fault == "other_case":
        doc["scenarios"].append({"id": "other", "title": "Other", "claims": ["two"]})
    elif fault == "empty":
        rules["a.two"]["actions"] = []
    else:
        del rules["a.one"]
        if fault == "api":
            doc["claims"][0]["oracles"] = ["api"]
            doc["assertions"][0]["oracle"] = "api"
        else:
            doc["assertions"].append(
                {**doc["assertions"][0], "id": "a.optional", "required": False}
            )
            rules["a.two"]["actions_after"] = "a.optional"
    p = tmp_path / "plan.json"
    p.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="actions_after"):
        ui_rules(load_plan(p))


@pytest.mark.parametrize(
    "method", ["GET", "OPTIONS", "HEAD", "POST", "DELETE", "PUT", "PATCH", None]
)
def test_review_checks_client_writes_from_each_window_start(project, both, method):
    run = LoadedRun.from_events(load_run(Path(both["run_dir"])))
    approved = load_plan(project / "approved.json")
    events = run.events
    starts = [
        i
        for i, e in enumerate(events)
        if e["kind"] == "step.start" and e.get("operation", {}).get("method") == "fill"
    ]
    checks = [
        i
        for i, e in enumerate(events)
        if e["kind"] == "step.end" and e.get("operation", {}).get("method") == "expect_text"
    ]
    assert len(starts) == len(checks) == 2
    for pos in range(starts[0], checks[1] + 2):
        event = {
            **events[starts[0]],
            "kind": "api.request",
            "method": method,
            "event_id": "controller:9999",
        }
        events.insert(pos, event)
        errors = ui_plan_errors(run, approved)
        events.pop(pos)
        if pos == starts[0] or pos > checks[1] or method in ("GET", "HEAD", "OPTIONS"):
            assert errors == []
        else:
            aid = "a.one" if pos <= checks[0] else "a.two"
            assert len(errors) == 1 and f"{aid}: unexpected test API request" in errors[0]


@pytest.mark.parametrize("method", ["fill", "click"])
@pytest.mark.parametrize("fault", ["absent", "false", "count", "nested", "missing_flags", "flags"])
def test_approved_gestures_require_complete_leaf_evidence(project, both, method, fault):
    run = LoadedRun.from_events(load_run(Path(both["run_dir"])))
    approved = load_plan(project / "approved.json")
    start, end = [e for e in run.events if e.get("operation", {}).get("method") == method][-2:]
    if fault == "absent":
        del end["children"]
    elif fault == "false":
        end["children"] = False
    elif fault == "count":
        end["children"] = 1
    elif fault == "missing_flags":
        del start["weakenings"]
    elif fault == "flags":
        start["weakenings"] = False
    else:
        pos = run.events.index(end)
        run.events[pos:pos] = [
            {**edge, "step": "s999", "operation": {}, "target": "other", "depth": 1}
            for edge in (start, end)
        ]
    assert any(
        f"a.two: missing ordered UI action {method}" in e for e in ui_plan_errors(run, approved)
    )


@pytest.mark.parametrize("method", ["fill", "click"])
@pytest.mark.parametrize(
    "flags", [["fast-actionability"], False, "", None, {}, [""], [{"private": "not a label"}]]
)
def test_closing_action_flags_cannot_hide_behind_a_clean_start(project, both, method, flags):
    events = load_run(Path(both["run_dir"]))
    end = [
        e
        for e in events
        if e["kind"] == "step.end" and e.get("operation", {}).get("method") == method
    ][-1]
    end["weakenings"] = flags
    run = LoadedRun.from_events(events)
    (test,) = run.tests
    assert test.status == "passed" and test.assurance == "unverified"
    if flags == ["fast-actionability"]:
        assert "actionability weakened: fast-actionability" in test.assurance_reasons
    else:
        assert "invalid step weakenings" in test.assurance_reasons
        assert "not a label" not in str(test.assurance_reasons)
    errors = ui_plan_errors(run, load_plan(project / "approved.json"))
    assert any(f"a.two: missing ordered UI action {method}" in e for e in errors)
    assert not any("a.one:" in e for e in errors)


@pytest.mark.parametrize("method", ["click", "fill", "upload", "click_with"])
def test_client_write_is_detected_inside_a_typed_gesture(project, both, method):
    from testence.assurance import evaluate_attempt

    events = load_run(Path(both["run_dir"]))
    terminal = next(e for e in events if e["kind"] == "test.end")
    start, stop = [e for e in events if e.get("operation", {}).get("method") == "click"][-2:]
    for e in (start, stop):
        e["operation"].update(method=method, producer=f"testence.dsl.steps.Actions.{method}")
    i, j = events.index(start), events.index(stop)
    for pos in (i, i + 1, j + 1):
        for verb in ("GET", "HEAD", "OPTIONS", "POST", "DELETE", "PUT", "PATCH", None):
            event = {**start, "kind": "api.request", "method": verb, "event_id": "controller:9999"}
            state = evaluate_attempt(events[:pos] + [event] + events[pos:], terminal)
            if pos == i + 1 and verb not in ("GET", "HEAD", "OPTIONS"):
                assert state["assurance"] == "unverified"
                assert (
                    f"unexpected test API request during UI action: {method}"
                    in state["assurance_reasons"]
                )
            else:
                assert state["assurance"] == "verified"
            assert state["observed_required_assertions"] == state["required_assertions"] == 2


def test_missing_click_does_not_hide_client_write_during_fill(project, both):
    run = LoadedRun.from_events(load_run(Path(both["run_dir"])))
    approved = load_plan(project / "approved.json")
    fill = [e for e in run.events if e.get("operation", {}).get("method") == "fill"][-2]
    for e in [e for e in run.events if e.get("operation", {}).get("method") == "click"][-2:]:
        run.events.remove(e)
    run.events.insert(
        run.events.index(fill) + 1,
        {**fill, "kind": "api.request", "method": "POST", "event_id": "controller:9999"},
    )
    errors = ui_plan_errors(run, approved)
    assert len(errors) == 2
    assert any("a.two: missing ordered UI action click" in msg for msg in errors)
    assert any("unexpected test API request during UI action: fill" in msg for msg in errors)


@pytest.mark.parametrize("approved_empty", [False, True])
def test_unfiltered_role_cannot_stand_in_for_an_empty_accessible_name(tmp_path, approved_empty):
    # Both buttons show the same confirmation, but filtering by an empty name
    # before nth(0) selects the second button. A broad target selects the first.
    approved = plan()
    target = "role='button' name='' nth=0" if approved_empty else "role='button' nth=0"
    for rule in approved["x-testence-ui"].values():
        rule["actions"][1]["target"] = target
    (tmp_path / "testence.json").write_text(
        json.dumps({"project_id": "shop", "base_url": "http://127.0.0.1:1"})
    )
    (tmp_path / "approved.json").write_text(json.dumps(approved))
    anonymous = """<button id="anonymous" style="width:40px;height:20px"
onclick="document.querySelector('output').textContent='Saved'"></button>"""
    page = TEST.replace("<output ", anonymous + "\n<output ")
    (tmp_path / "test_save.py").write_text(page.replace('name="Save"', 'name="",nth=0'))
    result = debug(tmp_path, "test_save.py::test_save[True]")
    assert result["exit_code"] == 0, result["output_tail"]
    checked = receipt(result, tmp_path)
    if approved_empty:
        assert checked["final_exit"] == 0
    else:
        assert checked["final_exit"] == QUALITY_FAILURE_EXIT
        for aid in ("a.one", "a.two"):
            assert any(
                f"{aid}: missing ordered UI action click" in msg
                for msg in checked["quality"]["errors"]
            )
    run = LoadedRun.from_events(load_run(Path(result["run_dir"])))
    clicks = [e for e in run.events if (e.get("operation") or {}).get("method") == "click"]
    assert [e["target"] for e in clicks if e["kind"] == "step.start"] == [
        "role='button' name='' nth=0"
    ] * 2
    assert [e["fingerprint"]["id"] for e in clicks if e["kind"] == "step.end"] == ["anonymous"] * 2
