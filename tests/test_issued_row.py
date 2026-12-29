"""An ID learned after a UI action belongs to one attempt and one collection."""

import json
import subprocess
import sys
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from testence.assurance import evaluate_attempt
from testence.contracts import PlanSpec, load_plan
from testence.contracts._validation import ContractError
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.persistence import PersistenceTracker, _read_digest, persistence_rules
from testence.ui_policy import ui_plan_errors
from tests.test_collection_persistence import ROOT, RULE
from tests.test_collection_transition import LIST, revoke, rows
from tests.test_delete_oracle import BASE, PATH, deletion, owner
from tests.test_persistence import _events
from tests.test_ui_policy import plan


def reviewed():
    doc = plan()
    doc["claims"].append(dict(id="issue", statement="A single active pass", oracles=["api"]))
    doc["scenarios"][0]["claims"].append("issue")
    doc["assertions"].extend(
        [
            dict(id="a.active", claim_id="visible", oracle="ui", expected="Active"),
            dict(id="a.issued", claim_id="issue", oracle="api", expected="one active pass"),
        ]
    )
    doc["x-testence-ui"]["a.active"] = {
        "check": "expect_text",
        "target": "testid='message'",
        "actions": [dict(method="click", target="role='button' name='Issue'")],
    }
    path = RULE["read"]
    doc["x-testence-persistence"] = {
        "a.stored": dict(
            ui="a.visible",
            method="DELETE",
            read=path,
            write=path + "/{row.id}",
            row_from="a.issued",
        ),
        "a.issued": dict(ui="a.active", method="POST", read=path, write=path),
    }
    return doc


def tracker():
    rules = persistence_rules(PlanSpec.from_dict(reviewed()), {"shop": 31})
    return PersistenceTracker(rules, BASE)


@pytest.mark.parametrize(
    ("key", "changes"),
    [
        ("a.stored", dict(row_from=None)),
        ("a.stored", dict(row_from="a.active")),
        ("a.stored", dict(row_from="a.stored")),
        ("a.stored", dict(row_from="a.other")),
        ("a.stored", dict(row_id="widget")),
        ("a.stored", dict(method="PATCH")),
        ("a.stored", dict(write=RULE["write"])),
        ("a.stored", dict(write=RULE["read"] + "/other/{row.id}")),
        ("a.stored", dict(write=RULE["read"] + "/{row.id}?staff=1")),
        ("a.issued", dict(method="PUT")),
        ("a.issued", dict(ui="a.visible")),
        ("a.issued", dict(ui=" a.visible ")),
        ("a.issued", dict(read="/api/other/{shop}")),
        ("a.issued", dict(write="/api/other/{shop}")),
    ],
)
def test_review_requires_same_collection_and_separate_ui(key, changes):
    doc = reviewed()
    doc["x-testence-persistence"][key].update(changes)
    with pytest.raises(ContractError):
        PlanSpec.from_dict(doc)


def test_source_claim_must_be_present_even_in_partial_execution():
    doc = reviewed()
    with pytest.raises(ContractError, match="row_from"):
        persistence_rules(PlanSpec.from_dict(doc), {"shop": 31}, ("visible", "stored"))
    doc["scenarios"].append(dict(id="other", title="Other", claims=["visible", "stored"]))
    with pytest.raises(ContractError, match="row_from"):
        PlanSpec.from_dict(doc)


def begin(t, *, mocked=False):
    engine = Mock(spec=["network_log"])
    engine.network_log.return_value = [
        SimpleNamespace(method="POST", url=BASE + LIST, status=201, mocked=mocked, failure=None)
    ]
    t.clicked("s1", t.rules["a.issued"].click, 0, 1, engine=engine)
    writer = Mock()
    writer.emit.return_value = SimpleNamespace(worker="w", seq=3)
    return t.begin("a.issued", engine, writer, "case")


def record(guard, items, *, status=200, url=BASE + LIST, event="w:4"):
    response = rows(*items)
    payload = dict(method="GET", url=url, status=status, response={"body": items})

    def read():
        guard.capture(payload, response)
        if guard.calls > 1:
            payload["attempts"] = guard.calls
        if event is not None:
            guard.recorded(event, payload)
        guard.fresh(response)
        return response

    guard.observe(read)


def preflight(t, value=7):
    return t.collection_preflight("a.stored", BASE + LIST, PATH, value, "id")


@pytest.mark.parametrize(
    "items",
    [
        [],
        [{}],
        [None],
        [{"id": 7}, {"id": 8}],
        [{"id": 7}, {"id": 7}],
        [{"id": None}],
        [{"id": True}],
        [{"id": 7.0}],
        [{"id": []}],
        [{"id": ".."}],
        [{"id": "a/b"}],
        [{"id": "a%2fb"}],
        [{"id": ""}],
    ],
)
def test_ambiguous_or_unsafe_source_blocks_both_read_and_click(monkeypatch, items):
    t = tracker()
    guard = begin(t)
    record(guard, items)
    guard.accept(items)
    action = owner(monkeypatch, [], deletion())
    action._persistence = t
    with pytest.raises(ValueError, match="single-row"):
        revoke(action, assertion_id="a.stored")
    action.click.assert_not_called()
    assert not action.calls


@pytest.mark.parametrize(
    "damage",
    [
        "mocked",
        "redirected-origin",
        "failed",
        "not-accepted",
        "typed-copy",
        "bad-final",
        "unrecorded-final",
        "stale",
        "new-attempt",
    ],
)
def test_only_successful_final_recorded_read_can_supply_identity(damage):
    t = tracker()
    guard = begin(t, mocked=damage == "mocked")
    items = [{"id": 7}]
    record(
        guard,
        items,
        status=503 if damage == "failed" else 200,
        url="https://other.test" + LIST if damage == "redirected-origin" else BASE + LIST,
    )
    if damage == "bad-final":
        record(guard, [], event="w:5")
    if damage == "unrecorded-final":
        record(guard, items, event=None)
    if damage != "not-accepted":
        guard.accept([{"id": 7.0}] if damage == "typed-copy" else items)
    if damage == "stale":
        begin(t, mocked=True)
    if damage == "new-attempt":
        t = tracker()
    with pytest.raises(ValueError, match="single-row"):
        preflight(t)


def test_last_poll_is_bound_without_mutating_the_plan():
    t = tracker()
    rule = t.rules["a.stored"]
    guard = begin(t)
    record(guard, [{"id": 8}])
    record(guard, [{"id": 7}], event="w:5")
    guard.accept([{"id": 7}])
    assert preflight(t).source_read_id == "w:5"
    assert rule.row_value is None and rule.write == LIST + "/{row.id}"
    assert rule.declaration()["row_from"] == "a.issued"
    assert "row_id" not in rule.declaration()
    with pytest.raises(ValueError, match="reviewed rule"):
        preflight(t, "7")
    with pytest.raises(ValueError, match="reviewed rule"):
        t.collection_preflight("a.stored", BASE + LIST, LIST + "/8", 8, "id")


@pytest.fixture(scope="module")
def proof(tmp_path_factory):
    out = tmp_path_factory.mktemp("issued") / "valid"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "bench/issued_row_proof.py"), "--out", str(out)],
        cwd=ROOT,
        timeout=300,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    receipt = json.loads((out / "result.json").read_text())
    assert receipt["attempts"] == 2 and receipt["quality"] == 0
    return out, load_run(out / "runs" / receipt["id"])


@pytest.mark.parametrize(("variant", "entity"), [("reference", 7), ("text", "007")])
def test_two_browser_clicks_three_independent_list_reads(proof, variant, entity):
    _, events = proof
    attempt = _events(events, variant)
    assert evaluate_attempt(attempt, attempt[-1])["assurance"] == "verified"
    issued, initial, final = [e for e in attempt if e["kind"] == "api.request"]
    assert [e["method"] for e in attempt if e["kind"] == "persistence.write"] == ["POST", "DELETE"]
    assert (
        issued["response"]["body"]
        == initial["response"]["body"]
        == [dict(id=entity, revoked=False)]
    )
    assert final["response"]["body"] == [dict(id=entity, revoked=True)]
    deletion = next(e for e in attempt if e["kind"] == "oracle" and e.get("operation"))
    link = deletion["operation"]["preflight"]
    assert link["source_read_id"] == issued["event_id"] and link["read_id"] == initial["event_id"]


@pytest.mark.parametrize(
    "damage",
    [
        "removed",
        "invalid-ref",
        "unknown-ref",
        "wrong-link",
        "late",
        "other-attempt",
        "missing-ui",
        "bad-status",
        "different-origin",
        "different-parent",
        "typed",
        "other-id",
        "duplicate",
        "bool-field",
        "bad-oracle",
        "wrong-post",
        "unbound",
    ],
)
def test_replay_rejects_replaced_source_even_if_read_digest_is_recomputed(proof, damage):
    _, events = proof
    attempt = _events(events)
    start = next(e for e in attempt if e["kind"] == "test.start")
    rule = next(s for s in start["assertions"] if s["id"] == "a.stored")["persistence"]
    source, before, _ = [e for e in attempt if e["kind"] == "api.request"]
    issue, delete = [e for e in attempt if e["kind"] == "oracle" and e.get("persistence")]
    assertion = next(
        e for e in attempt if e["kind"] == "assertion" and e.get("assertion_id") == "a.issued"
    )
    rows = source["response"]["body"]
    if damage == "removed":
        del rule["row_from"]
    elif damage == "invalid-ref":
        rule["row_from"] = []
    elif damage == "unknown-ref":
        rule["row_from"] = "a.other"
    elif damage == "wrong-link":
        delete["operation"]["preflight"]["source_read_id"] = before["event_id"]
    elif damage == "late":
        attempt.remove(before)
        attempt.insert(attempt.index(assertion), before)
    elif damage == "other-attempt":
        source["attempt_id"] = "different"
    elif damage == "missing-ui":
        attempt.remove(
            next(
                e
                for e in attempt
                if e["kind"] == "assertion" and e.get("assertion_id") == "a.active"
            )
        )
    elif damage == "bad-status":
        source["status"] = 201
    elif damage == "different-origin":
        source["url"] = "https://other.test/api/grants/reference"
    elif damage == "different-parent":
        source["url"] = source["url"].replace("/grants/", "/passes/")
    elif damage == "typed":
        rows[0]["id"] = "7"
    elif damage == "other-id":
        rows[0]["id"] = 8
    elif damage == "duplicate":
        rows.append(rows[0].copy())
    elif damage == "bool-field":
        issue["actual"][0]["revoked"] = 0
    elif damage == "bad-oracle":
        issue["ok"] = False
    elif damage == "wrong-post":
        next(e for e in attempt if e["kind"] == "persistence.write")["method"] = "PUT"
    elif damage == "unbound":
        del assertion["persistence"]
    if damage != "unbound":
        for event in (issue, assertion):
            event["persistence"]["read_digest"] = _read_digest(source)
            if damage != "bool-field":
                event["actual"] = deepcopy(rows)
    result = evaluate_attempt(attempt, attempt[-1])
    assert result["assurance"] == "unverified"
    assert any("unverified persistence a.stored" in line for line in result["assurance_reasons"])


def test_external_plan_rejects_lost_issuance_rule(proof):
    out, events = proof
    changed = deepcopy(events)
    for event in changed:
        if event["kind"] == "test.start":
            for spec in event["assertions"]:
                if spec["id"] == "a.stored":
                    del spec["persistence"]["row_from"]
    errors = ui_plan_errors(LoadedRun.from_events(changed), load_plan(out / "plan.json"))
    assert sum("missing or changed persistence rule" in error for error in errors) == 2
