"""History reuse stays local to the same policy, secret snapshot and text budget."""

import json
from typing import Any

import pytest

from testence.evidence import EvidenceWriter
from testence.evidence.sanitize import REDACTED, RedactionPolicy
from testence.evidence.writer import _HistoryMemo
from testence.triage.history import execution_history
from tests.test_pack import _bind_history


@pytest.mark.parametrize(
    "record",
    [
        {"password": "repeatable"},
        {"field": "password", "actual": "repeatable"},
        {"name": "Authorization", "value": "repeatable"},
        {"param": "access_token", "expected": "repeatable"},
        {"observation": {"key": "password", "old": "repeatable", "new": "repeatable"}},
    ],
)
def test_previously_ordinary_value_is_not_safe_under_another_key(tmp_path, record):
    writer = EvidenceWriter(tmp_path, worker="", deferred=True)
    memo = _HistoryMemo()
    assert writer.sanitized("repeatable", _history=memo) == "repeatable"
    result = writer.sanitized(record, _history=memo)
    assert result == writer.sanitized(record)
    assert "repeatable" not in repr(result)
    assert REDACTED in repr(result)


def test_typed_target_does_not_authorize_an_ordinary_value_slot(tmp_path):
    writer = EvidenceWriter(tmp_path, worker="", deferred=True)
    memo = _HistoryMemo()
    target = {"target": {"name": "Password", "kind": "role", "value": "textbox"}}
    assert writer.sanitized(target, _history=memo) == target
    result = writer.sanitized({"name": "Password", "value": "textbox"}, _history=memo)
    assert result["value"] == REDACTED


@pytest.mark.parametrize("value", ["runtime value", "runtime%20value", "runtime+value"])
def test_new_secret_discards_old_decisions(tmp_path, value):
    writer = EvidenceWriter(tmp_path, worker="", deferred=True)
    memo = _HistoryMemo()
    assert writer.sanitized(value, _history=memo) == value
    writer.remember_secret("runtime value")
    assert writer.sanitized(value, _history=memo) == writer.sanitized(value) == REDACTED


def test_repeated_values_still_honor_budget_and_fresh_policy(tmp_path):
    memo = _HistoryMemo()
    one = EvidenceWriter(tmp_path, worker="", deferred=True)
    raw = {"intent": "repeated text"}
    assert one.sanitized(raw, _history=memo) == raw
    assert one.sanitized(raw, limit=4, _history=memo) == one.sanitized(raw, limit=4) != raw
    assert one.sanitized(raw, _history=memo) == raw
    policy = RedactionPolicy.from_config({"keys": ["intent"]})
    two = EvidenceWriter(tmp_path, worker="", deferred=True, redaction_policy=policy)
    assert two.sanitized(raw, _history=memo) == {"intent": REDACTED}
    assert one.sanitized(raw, _history=memo) == raw


def test_mutable_policy_falls_back_to_full_inspection(tmp_path):
    names: Any = set()
    writer = EvidenceWriter(
        tmp_path, worker="", deferred=True, redaction_policy=RedactionPolicy(keys=names)
    )
    memo = _HistoryMemo()
    assert writer.sanitized({"intent": "ordinary"}, _history=memo) == {"intent": "ordinary"}
    names.add("intent")
    assert writer.sanitized({"intent": "ordinary"}, _history=memo) == {"intent": REDACTED}


@pytest.mark.parametrize(
    "value",
    [
        '{"password":"repeatable"}',
        '{"a":1}\n{"password":"repeatable"}',
        '[{"field":"password","actual":"repeatable"}]',
    ],
)
def test_nested_json_cannot_inherit_outer_text_decision(tmp_path, value):
    writer = EvidenceWriter(tmp_path, worker="", deferred=True)
    memo = _HistoryMemo()
    assert writer.sanitized("repeatable", _history=memo) == "repeatable"
    for _ in range(2):
        result = writer.sanitized(value, _history=memo)
        assert result == writer.sanitized(value)
        assert "repeatable" not in result


def test_two_histories_do_not_share_decisions_or_mutable_containers(tmp_path, monkeypatch):
    with EvidenceWriter(tmp_path, worker="gw1") as writer:
        _bind_history(writer)
        for i in range(4):
            writer.emit("step.start", test="test_toggle", step=f"s{i}", intent="ordinary value")
        seen = []
        original = writer.sanitized

        def inspect(value, **kwargs):
            if "_history" in kwargs:
                seen.append(kwargs["_history"])
            return original(value, **kwargs)

        monkeypatch.setattr(writer, "sanitized", inspect)
        context = writer.context_for("test_toggle")
        first = json.loads(execution_history(writer, "test_toggle", context))
        assert first["events"][-1]["event"]["intent"] == "ordinary value"
        writer.remember_secret("ordinary value")
        second = json.loads(execution_history(writer, "test_toggle", context))
        assert len(seen) == 8 and seen[0] is not seen[4]
        assert all(memo is seen[i // 4 * 4] for i, memo in enumerate(seen))
        assert len(second["events"]) == 4
        assert all(r["event"]["intent"] == REDACTED for r in second["events"])
        assert "ordinary value" not in repr(second)
