"""A retained row must change, even if a different row would satisfy the check."""

import ast
import json
from unittest.mock import Mock

import pytest

from testence.api import ApiClient
from testence.oracle import (
    ExpectedState,
    OracleFailed,
    OracleInconclusive,
    RequestExpectation,
    delete_and_verify_collection_update,
)
from testence.oracle_suggest import suggest
from testence.persistence import PersistenceTracker, ReadGuard, Rule
from tests.test_delete_oracle import BASE, PATH, deletion, hint, owner, reply

LIST = PATH.rpartition("/")[0]
ACTIVE = {"id": 7, "revoked_at": None}
REVOKED = {"id": 7, "revoked_at": "2026-01-03T17:00:00Z"}
OTHER = {**REVOKED, "id": 8, "internal": "not evidence"}
BEFORE = ExpectedState.fields("active", {"revoked_at": None}, entity_id=7)
AFTER = ExpectedState(
    "revoked",
    lambda row: isinstance(row["revoked_at"], str) and bool(row["revoked_at"]),
    entity_id=7,
)


def rows(*items):
    return reply(body=json.dumps(items))


def revoke(actions, *, recorder=None, **options):
    with ApiClient(BASE, recorder=recorder) as api:
        args = dict(
            request=RequestExpectation(PATH, "DELETE"),
            api=api,
            read_path=LIST,
            before=BEFORE,
            expected=AFTER,
            deadline_ms=0,
            name="access",
            claim_id="widgets.revoke",
            assertion_id="revoked",
        )
        return delete_and_verify_collection_update(actions, object(), **{**args, **options})


def test_original_collection_reads_reach_the_guard_only_after_the_click(monkeypatch):
    guard = ReadGuard(BASE + LIST, "write")
    events = []

    def record(**fields):
        events.append(fields)
        if "write_id" in fields:
            guard.recorded(str(len(events)), fields)

    actions = owner(monkeypatch, [rows(ACTIVE), rows(ACTIVE), rows(OTHER, REVOKED)], deletion())
    rule = Rule("visible", "button", "DELETE", PATH, LIST, "a" * 64)
    actions._persistence = PersistenceTracker({"revoked": rule}, BASE)
    monkeypatch.setattr(actions._persistence, "begin", Mock(return_value=guard))
    result = revoke(actions, recorder=record, deadline_ms=2000, poll_ms=1)
    assert result.attempts == 2 and result.actual == REVOKED
    actions.click.assert_called_once()
    first, unchanged, final = events
    assert "write_id" not in first
    assert unchanged["write_id"] == final["write_id"] == "write"
    assert final["response"]["body"] == [OTHER, REVOKED]
    evidence = actions.writer.emit.call_args.kwargs["persistence"]
    assert evidence["calls"] == 2 and evidence["read_id"] == "3"


@pytest.mark.parametrize("path", ["meta.key", "/meta/key"])
def test_nested_string_identity_is_exact(monkeypatch, path):
    item = {"meta": {"key": "7"}}
    old, new = {"active": True}, {"active": False}
    options = dict(entity_id="7", entity_path=path)
    actions = owner(monkeypatch, [rows({**item, **old}), rows({**item, **new})], deletion())
    result = revoke(
        actions,
        before=ExpectedState.fields("active", old, **options),
        expected=ExpectedState.fields("revoked", new, **options),
    )
    assert result.actual == {**item, **new}


def test_only_the_seeded_row_survives_in_oracle_evidence(monkeypatch):
    actions = owner(monkeypatch, [rows(OTHER, ACTIVE), rows(REVOKED, OTHER)], deletion())
    observation = revoke(actions)
    assert observation.outcome == "passed" and observation.actual == REVOKED
    first, click, last = actions.calls
    assert click == "click"
    for method, url, headers in (first, last):
        assert (method, url) == ("GET", BASE + LIST)
        assert headers["Cache-Control"] == headers["Pragma"] == "no-cache"
    oracle, assertion = actions.writer.emit.call_args_list
    operation = oracle.kwargs["operation"]
    assert operation["collection_path"] == LIST and operation["before"] == BEFORE.public()
    assert operation["present_before"] and operation["matching_requests"] == 1
    assert oracle.kwargs["actual"] == assertion.kwargs["actual"] == REVOKED
    assert assertion.kwargs["claim_id"] == "widgets.revoke"
    assert assertion.kwargs["assertion_id"] == "revoked"
    assert "test_collection_transition.py:" in assertion.kwargs["source"]


@pytest.mark.parametrize(
    "value",
    [
        rows(),
        rows(OTHER),
        rows(ACTIVE, ACTIVE),
        rows(REVOKED),
        rows({"id": 7}),
        rows({**ACTIVE, "id": 7.0}),
        rows({**ACTIVE, "id": "7"}),
        rows(ACTIVE, None),
        rows(ACTIVE, {"id": True}),
        reply(body=json.dumps(ACTIVE)),
        reply(403),
    ],
)
def test_bad_precondition_never_clicks(monkeypatch, value):
    actions = owner(monkeypatch, [value, rows(REVOKED)], deletion())
    with pytest.raises(OracleInconclusive, match="before deletion"):
        revoke(actions)
    actions.click.assert_not_called()
    assert len(actions.calls) == 1


@pytest.mark.parametrize("predicate", [lambda row: True, lambda row: row["missing"]])
def test_precondition_alone_cannot_justify_a_click(monkeypatch, predicate):
    actions = owner(monkeypatch, [rows(ACTIVE), rows(REVOKED)], deletion())
    with pytest.raises(OracleInconclusive):
        revoke(actions, expected=ExpectedState("after", predicate, entity_id=7))
    actions.click.assert_not_called()


@pytest.mark.parametrize(
    "value",
    [
        rows(),
        rows(OTHER),
        rows(REVOKED, REVOKED),
        rows(ACTIVE, REVOKED),
        rows({**REVOKED, "id": 7.0}),
        rows({**REVOKED, "id": "7"}),
        rows(REVOKED, {}),
        reply(body=json.dumps({"results": [REVOKED]})),
        reply(404),
        reply(401),
        reply(body=json.dumps([REVOKED]), redirected=True),
    ],
)
def test_missing_or_ambiguous_evidence_is_inconclusive(monkeypatch, value):
    actions = owner(monkeypatch, [rows(ACTIVE), value], deletion())
    with pytest.raises(OracleInconclusive):
        revoke(actions)
    actions.click.assert_called_once()
    assert actions.writer.emit.call_args.kwargs["actual"] is None


def test_wrong_row_changed_is_a_failure(monkeypatch):
    actions = owner(monkeypatch, [rows(ACTIVE), rows(OTHER, ACTIVE)], deletion())
    with pytest.raises(OracleFailed):
        revoke(actions)
    actions.click.assert_called_once()
    assert actions.writer.emit.call_args.kwargs["actual"] == ACTIVE


@pytest.mark.parametrize(
    "options",
    [
        {"read_path": PATH},
        {"read_path": LIST + "?page=2"},
        {"read_path": LIST.replace("31", "32")},
        {"expected": ExpectedState.absent("gone", entity_id=7)},
        {"before": ExpectedState.fields("active", ACTIVE, entity_id="7")},
        {"before": ExpectedState.fields("active", ACTIVE, entity_id=7, entity_path="other")},
        {"before": ExpectedState.fields("active", ACTIVE, entity_id=7, stability_ms=1)},
        {
            "expected": ExpectedState.fields(
                "changed", REVOKED, entity_id=7, accepted_statuses=(200, 404)
            )
        },
        {"request": RequestExpectation(PATH, "DELETE", origin="https://other.test")},
        {"request": RequestExpectation(LIST + "/8", "DELETE")},
    ],
)
def test_invalid_contract_is_rejected_before_io(monkeypatch, options):
    actions = owner(monkeypatch, [], deletion())
    with pytest.raises(ValueError):
        revoke(actions, **options)
    assert actions.calls == []


@pytest.mark.parametrize(
    "records", [[], [deletion(), deletion()], [deletion(mocked=True)], [deletion(status=200)]]
)
def test_collection_requires_exactly_one_real_delete_204(monkeypatch, records):
    actions = owner(monkeypatch, [rows(ACTIVE), rows(REVOKED)], *records)
    with pytest.raises(OracleFailed):
        revoke(actions)
    assert len(actions.calls) == 2


def get(**changes):
    return deletion(
        **{"method": "GET", "status": 200, "url": BASE + LIST, "started_ms": 5, **changes}
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"url": BASE + LIST.replace("31", "32")},
        {"url": "https://other.test" + LIST},
        {"url": BASE + LIST + "?page=2"},
        {"mocked": True},
        {"failure": "aborted"},
        {"status": 404},
        {"method": "HEAD"},
    ],
)
def test_no_template_or_status_collision(changes):
    row = hint(deletion(), get(**changes))
    (candidate,) = suggest([row])["candidates"]
    assert candidate["read_source"] != "traffic"
    assert candidate["template"] == "delete_and_verify_absence"


def test_collection_match_survives_display_limits_but_stops_at_the_next_write():
    noise = [get(url=f"{BASE}/noise/word{i}") for i in range(40)]
    first = hint(deletion(), *noise, get())
    second = hint(get(), deletion(), deletion(method="POST"), get())
    assert len(first["reads"]) == 30 and len(first["mutations"][0]["reads_after"]) == 5
    assert first["mutations"][0]["collection_read_match"] is True
    assert second["mutations"][0]["collection_read_match"] is False
    assert "read_match" not in first["mutations"][0]


def test_attempt_cache_separates_old_paths_exact_matches_and_missing_reads():
    old = hint(deletion(), get(), proof_id="old")
    old["mutations"][0].pop("collection_read_match")
    old["mutations"][0].pop("mocked")
    rows = suggest(
        [old, hint(deletion(), proof_id="item"), hint(deletion(), get(), proof_id="list")]
    )["candidates"]
    assert [r["proof_id"] for r in rows] == ["old", "item", "list"]
    review, item, matched = rows
    assert review["template"] == "review_collection" and not review["snippet"]
    assert review["read_source"] == "unverified collection path"
    assert item["template"] == "delete_and_verify_absence"
    assert matched["template"] == "delete_and_verify_collection_update"
    assert matched["read_source"] == "traffic" and matched["strength"] == "weak"
    assert matched["read"] == "GET /api/shops/{id}/widgets"
    snippet = matched["snippet"]
    ast.parse(snippet, feature_version=(3, 10))
    assert snippet.count("{parent_id_1}") == 2 and snippet.count("{entity_id}") == 1
    assert "before_fields" in snippet and "after_fields" in snippet
    assert "absent" not in snippet and "revoked_at" not in snippet
