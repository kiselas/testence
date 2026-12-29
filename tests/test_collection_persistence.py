"""An adjacent row or a generic list read cannot establish a reviewed DELETE."""

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from testence.assurance import evaluate_attempt
from testence.contracts import PlanSpec, load_plan
from testence.contracts._validation import ContractError
from testence.export import LoadedRun
from testence.identity import parameter_fingerprints
from testence.metrics import load_run
from testence.oracle import OracleInconclusive
from testence.persistence import PersistenceTracker, persistence_rules
from testence.ui_policy import ui_plan_errors
from tests.test_collection_transition import ACTIVE, LIST, REVOKED, revoke, rows
from tests.test_delete_oracle import BASE, PATH, deletion, owner
from tests.test_persistence import _events
from tests.test_ui_policy import plan

ROOT = Path(__file__).resolve().parents[1]
RULE = dict(
    ui="a.visible",
    method="DELETE",
    write="/api/shops/{shop}/widgets/{widget}",
    read="/api/shops/{shop}/widgets",
    row_id="widget",
)


def reviewed(**changes):
    doc = plan()
    doc["x-testence-persistence"] = {"a.stored": {**RULE, **changes}}
    return PlanSpec.from_dict(doc)


def tracker(**changes):
    params = {"shop": 31, "widget": 7, **changes}
    rule = persistence_rules(reviewed(), params)["a.stored"]
    return PersistenceTracker({"a.stored": rule}, BASE)


@pytest.mark.parametrize(
    "changes",
    [
        dict(row_id=None),
        dict(row_id=""),
        dict(row_id="other"),
        dict(row_id=True),
        dict(method="PATCH"),
        dict(read="/api/shops/{other}/widgets"),
        dict(read="/api/shops/{shop}/other"),
        dict(write="/api/shops/{shop}/widgets/7"),
        dict(write="/api/shops/{shop}/widgets/{widget}/extra"),
        dict(write="/api/{widget}/widgets/{widget}", read="/api/{widget}/widgets"),
        dict(read="/api/shops/{shop}/widgets?filter=all"),
    ],
)
def test_rule_names_only_the_distinct_terminal_parameter(changes):
    with pytest.raises(ContractError):
        reviewed(**changes)


def test_plain_rule_cannot_drop_a_parameter():
    doc = plan()
    rule = RULE.copy()
    del rule["row_id"]
    doc["x-testence-persistence"] = {"a.stored": rule}
    with pytest.raises(ContractError, match="same parameters"):
        PlanSpec.from_dict(doc)


@pytest.mark.parametrize("bad", [None, False, 7.0, "../7", "/7", "a%2fb", ""])
def test_row_id_must_still_be_an_unambiguous_segment(bad):
    with pytest.raises(ContractError):
        tracker(widget=bad)


def test_declaration_only_contains_the_reviewed_parameter_name():
    rule = tracker(widget="synthetic-private-id").rules["a.stored"]
    assert rule.declaration() == persistence_rules(reviewed())["a.stored"].declaration()
    assert rule.declaration()["row_id"] == "widget"
    assert "synthetic-private-id" not in json.dumps(rule.declaration())
    assert rule.write == LIST + "/synthetic-private-id" and rule.read == LIST


@pytest.mark.parametrize(
    ("url", "write", "entity", "path"),
    [
        (BASE + LIST, PATH, "7", "id"),
        (BASE + LIST, PATH, 7.0, "id"),
        (BASE + LIST, PATH, 8, "id"),
        (BASE + LIST, PATH, 7, "alternate"),
        (BASE + LIST, PATH.replace("31", "32"), 7, "id"),
        ("https://other.test" + LIST, PATH, 7, "id"),
        (BASE + LIST + "/7", PATH, 7, "id"),
    ],
)
def test_bad_row_or_scope_is_rejected_before_io(url, write, entity, path):
    with pytest.raises(ValueError, match="reviewed rule"):
        tracker().collection_preflight("a.stored", url, write, entity, path)


def test_unrecorded_initial_response_blocks_the_action(monkeypatch):
    action = owner(monkeypatch, [rows(ACTIVE), rows(REVOKED)], deletion())
    action._persistence = tracker()
    with pytest.raises(OracleInconclusive):
        revoke(action, assertion_id="a.stored")
    action.click.assert_not_called()
    assert len(action.calls) == 1


def test_typed_variant_mismatch_does_not_send_any_request(monkeypatch):
    action = owner(monkeypatch, [], deletion())
    action._persistence = tracker(widget="7")
    with pytest.raises(ValueError, match="reviewed rule"):
        revoke(action, assertion_id="a.stored")
    assert not action.calls


@pytest.fixture(scope="module")
def proof(tmp_path_factory):
    out = tmp_path_factory.mktemp("row-proof") / "cases"
    result = subprocess.run(
        [sys.executable, str(ROOT / "bench/collection_proof.py"), "--out", str(out)],
        cwd=ROOT,
        timeout=300,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    receipt = json.loads((out / "result.json").read_text())
    return out, receipt, load_run(out / "runs" / receipt["id"])


def test_xdist_clicks_and_reads_are_independent(proof):
    _, receipt, events = proof
    assert receipt["attempts"] == 7 and receipt["quality"] == 10
    assert receipt["results"] == dict(
        reference="verified",
        stable="verified",
        manual="unverified",
        stateful="unverified",
        clipped="unverified",
        lost="violated",
        offline="inconclusive",
    )
    for variant in ("reference", "stable"):
        selected = _events(events, variant)
        reads = [e for e in selected if e["kind"] == "api.request"]
        oracle = next(e for e in selected if e["kind"] == "oracle" and e.get("persistence"))
        assert len(reads) == (3 if variant == "stable" else 2)
        assert oracle["operation"]["preflight"]["read_id"] == reads[0]["event_id"]
        assert oracle["persistence"]["read_id"] == reads[-1]["event_id"]
        assert oracle["actual"] == {"id": 7, "revoked": True, "scopes": [{"can_edit": False}]}
        assert "write_id" not in reads[0]
        assert all(e["write_id"] == oracle["persistence"]["write_id"] for e in reads[1:])
        assert evaluate_attempt(selected, selected[-1])["assurance"] == "verified"


def test_masked_oracle_cannot_confirm_a_collection_row(proof):
    from testence.evidence.sanitize import REDACTED, sanitize

    _, _, events = proof
    attempt = _events(events)
    oracle = next(e for e in attempt if e["kind"] == "oracle" and e.get("persistence"))
    assert oracle["name"] == "grant" and isinstance(oracle["actual"], dict)
    # A sensitive field name masks both values. The unmasked assertion
    # and a successful HTTP exchange alone cannot supply the lost proof.
    oracle.update(sanitize({**oracle, "name": "pass"}))
    assert oracle["expected"] == oracle["actual"] == REDACTED
    state = evaluate_attempt(attempt, attempt[-1])
    assert state["assurance"] == "unverified"
    assert "unverified persistence a.stored: missing matching oracle" in state["assurance_reasons"]


@pytest.mark.parametrize(
    "damage",
    [
        "missing",
        "late",
        "different-worker",
        "other-proof",
        "other-parameter",
        "changed-body",
        "wrong-link",
        "wrong-id",
        "wrong-type",
        "unexpected-entity",
        "operation",
        "status",
        "late-id",
        "wrong-path",
        "no-row-rule",
        "bool-attempts",
        "wrong-outcome",
        "nested-bool",
    ],
)
def test_replay_rejects_broken_collection_provenance(proof, damage):
    _, _, events = proof
    attempt = _events(events)
    start = next(e for e in attempt if e["kind"] == "test.start")
    oracle = next(e for e in attempt if e["kind"] == "oracle" and e.get("persistence"))
    action = oracle["operation"]
    assertion = next(
        e for e in attempt if e.get("assertion_id") == "a.stored" and e["kind"] == "assertion"
    )
    before, after = [e for e in attempt if e["kind"] == "api.request"]
    if damage == "missing":
        attempt.remove(before)
    elif damage == "late":
        attempt.remove(before)
        attempt.insert(attempt.index(after), before)
    elif damage == "different-worker":
        before["worker"] = "other"
    elif damage == "other-proof":
        before["proof_id"] = "another"
    elif damage == "other-parameter":
        for e in attempt:
            e["parameters"].update(parameter_fingerprints({"grant": "7"}))
    elif damage == "changed-body":
        before["response"]["body"][1]["revoked"] = True
    elif damage == "wrong-link":
        action["preflight"]["read_id"] = after["event_id"]
    elif damage == "wrong-id":
        action["before"]["entity_id"] = 8
    elif damage == "wrong-type":
        action["before"]["entity_id"] = 7.0
    elif damage == "unexpected-entity":
        for event in (assertion, oracle):
            event["actual"]["id"] = 8
    elif damage == "operation":
        del action["preflight"]
    elif damage == "status":
        next(e for e in attempt if e["kind"] == "persistence.write")["status"] = 200
    elif damage == "late-id":
        assertion["actual"]["id"] = 7.0
    elif damage == "wrong-path":
        action["collection_path"] = "/api/grants/other"
    elif damage == "no-row-rule":
        del next(a for a in start["assertions"] if a["id"] == "a.stored")["persistence"]["row_id"]
    elif damage == "bool-attempts":
        oracle["observation"]["attempts"] = True
    elif damage == "wrong-outcome":
        oracle["ok"] = False
    elif damage == "nested-bool":
        oracle["actual"]["scopes"][0]["can_edit"] = 0
    result = evaluate_attempt(attempt, attempt[-1])
    assert result["assurance"] == "unverified"
    assert any("unverified persistence a.stored" in line for line in result["assurance_reasons"])


def test_external_review_keeps_the_row_binding(proof):
    out, _, events = proof
    changed = deepcopy(events)
    for event in changed:
        if event["kind"] == "test.start":
            for spec in event["assertions"]:
                if spec["id"] == "a.stored":
                    spec["persistence"].pop("row_id")
    errors = ui_plan_errors(LoadedRun.from_events(changed), load_plan(out / "plan.json"))
    assert sum("missing or changed persistence rule" in e for e in errors) == 7
