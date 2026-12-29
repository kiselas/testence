"""An anchor must cover every case using it, including the last shared case."""

from dataclasses import replace

import pytest

from testence import ui_policy
from testence.contracts import PlanSpec
from testence.contracts._validation import ContractError
from testence.export import LoadedRun
from testence.ui_policy import _scenario_specs, ui_plan_errors, ui_rules


def document():
    return {
        "schema": "testence/planspec/2",
        "project_id": "shop",
        "id": "checkout",
        "title": "Checkout",
        "claims": [
            dict(id=k, statement=k, oracles=["ui", "api"] if k == "saved" else ["ui"])
            for k in ("before", "saved")
        ],
        "scenarios": [
            dict(id="first", title="First", claims=["before", "saved"]),
            dict(id="other", title="Other", claims=["before"]),
            dict(id="last", title="Last", claims=["saved", "before"]),
        ],
        "assertions": [
            dict(id="read", claim_id="saved", oracle="api"),
            dict(id="start", claim_id="before", oracle="ui", expected="Pending"),
            dict(id="extra", claim_id="saved", oracle="ui", required=False),
            dict(id="done", claim_id="saved", oracle="ui", expected="Saved"),
        ],
        "x-testence-ui": {
            "start": dict(check="expect_text", target="testid='status'"),
            "done": dict(
                check="expect_text",
                target="testid='status'",
                actions=[dict(method="click", target="role='button' name='Save'")],
            ),
        },
    }


@pytest.mark.parametrize("ref", ["actions_after", "transition_from", "context_from"])
def test_scopes_require_the_anchor_in_every_scenario(ref):
    doc = document()
    doc["x-testence-ui"]["done"][ref] = "start"
    approved = PlanSpec.from_dict(doc)
    assert ui_rules(approved)["done"][ref] == "start"
    # The first case still has both claims. A partial overlap cannot authorize the last.
    broken = replace(
        approved,
        scenarios=(*approved.scenarios[:-1], replace(approved.scenarios[-1], claims=("saved",))),
    )
    with pytest.raises(ValueError, match=rf"done\.{ref}.*same scenario"):
        ui_rules(broken)
    assert ui_rules(approved)["done"][ref] == "start"


def test_interleaved_ui_and_independent_specs_keep_plan_order():
    plan = PlanSpec.from_dict(document())
    expected = [
        ("first", ["read", "start", "done"]),
        ("other", ["start"]),
        ("last", ["read", "start", "done"]),
    ]

    def describe(plan):
        return [(case.id, [a.id for a in specs]) for case, specs in _scenario_specs(plan)]

    assert describe(plan) == expected
    for i, case in enumerate(plan.scenarios):
        assert describe(replace(plan, scenarios=(case,))) == expected[i : i + 1]
    assert ui_plan_errors(LoadedRun(project_id="shop"), plan) == [
        f"{case}: missing approved UI scenario" for case, _ in expected
    ]


@pytest.mark.parametrize("where", ["claims", "scenarios", "assertions"])
def test_plan_claim_inventory_cannot_be_reused_after_source_change(where):
    doc = document()
    assert PlanSpec.from_dict(doc).claim_ids == ("before", "saved")
    if where == "claims":
        doc["claims"].append(dict(doc["claims"][0]))
    elif where == "scenarios":
        doc["scenarios"][-1]["claims"].append("unknown")
    else:
        doc["assertions"][-1]["claim_id"] = "unknown"
    with pytest.raises(ContractError, match="unique IDs|unknown claim"):
        PlanSpec.from_dict(doc)


def test_only_cross_references_build_scopes_and_each_review_starts_fresh(monkeypatch):
    plan = PlanSpec.from_dict(document())
    calls = []
    original = ui_policy._claim_scopes

    def counted(current):
        calls.append(current)
        return original(current)

    monkeypatch.setattr(ui_policy, "_claim_scopes", counted)
    rules = plan.extensions["x-testence-ui"]
    assert ui_rules(plan) == rules
    assert not calls
    rules["done"].update(actions_after="start", context_from="start")
    assert ui_rules(plan) == rules and calls == [plan]
    rules["done"]["context_from"] = "missing"
    with pytest.raises(ValueError, match="same scenario"):
        ui_rules(plan)
    assert calls == [plan, plan]


def test_empty_rules_do_not_hide_missing_proof_or_later_invalid_rules():
    plan = PlanSpec.from_dict(document())
    rules = plan.extensions["x-testence-ui"]
    rules.clear()
    assert ui_rules(plan) == {}
    assert len(ui_plan_errors(LoadedRun(project_id="shop"), plan)) == 3
    rules["extra"] = dict(check="expect_text", target="testid='note'")
    with pytest.raises(ContractError, match="unknown field"):
        ui_rules(plan)
    rules.clear()
    rules["done"] = dict(check="expect_text", target="testid='status'", together="row")
    with pytest.raises(ValueError, match="2 to 8 assertions"):
        ui_rules(plan)
    del rules["done"]["together"]
    rules["done"]["actions"] = [dict(method="post", target="testid='save'")]
    with pytest.raises(ValueError, match="only click, fill, select and upload"):
        ui_rules(plan)
