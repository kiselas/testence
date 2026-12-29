"""Batch redaction must retain each field's own context under the run policy."""

import importlib
import json
from collections import Counter
from copy import deepcopy
from typing import Any

import pytest

from testence.evidence.sanitize import (
    LEDGER_STRING_LIMIT,
    REDACTED,
    RedactionPolicy,
    redact_events,
    sanitize,
)

module = importlib.import_module("testence.evidence.sanitize")


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("slot", ["name", "field", "header", "key", "param", "parameter"])
def test_same_text_can_be_public_an_address_and_a_credential(slot, reverse):
    text = "sample-value"
    target = {"kind": "role", "name": "Password", "value": text}
    public = {"text": text, "target": target, "nested": [text]}
    hidden = {slot: "Password", "value": text, "expected": text, "password": text}
    masked = {slot: "Password", "value": REDACTED, "expected": REDACTED, "password": REDACTED}
    events: list[dict[str, Any]] = [public, hidden, public]
    expected = [public, masked, public]
    if reverse:
        events = [hidden, public, hidden]
        expected = [masked, public, masked]
    before = deepcopy(events)
    result = redact_events(events)
    assert result == expected
    assert result == [sanitize(row) for row in events]
    assert events == before


@pytest.mark.parametrize("explicit", [True, False])
def test_identical_values_are_checked_again_after_a_policy_change(explicit):
    policy = RedactionPolicy.from_config({"keys": ["ticket"], "pii": ["email"]})
    email = "sample@example.org"
    plain = {"ticket": "admission", "label": email}
    events: list[dict[str, Any]] = [
        {"kind": "run.start", "redaction": policy.to_json()},
        plain,
        plain,
    ]
    assert redact_events([plain]) == [plain]
    rows = redact_events(events, policy if explicit else None)
    assert rows[1:] == [{"ticket": REDACTED, "label": REDACTED}] * 2
    assert redact_events([plain]) == [plain]


def test_repeated_documents_do_not_share_mutable_output():
    child = {"items": [{"title": "Начало"}]}
    row = {"plan": child, "copy": child}
    first, second = redact_events([row, row])
    first["plan"]["items"][0]["title"] = "Конец"
    assert first["copy"]["items"][0]["title"] == "Начало"
    assert second["plan"]["items"][0]["title"] == "Начало"
    assert row["plan"]["items"][0]["title"] == "Начало"


@pytest.mark.parametrize("length", [0, 40, 510, 512, 513, LEDGER_STRING_LIMIT + 10])
def test_embedded_json_and_json_lines_still_use_structural_rules(length):
    public = "x" * length
    body = json.dumps({"password": "sample-hidden", "text": public})
    nested = json.dumps({"data": body})
    lines = body + "\n" + json.dumps({"key": "password", "value": "sample-hidden"})
    events = [{"body": body, "json_lines": lines, "nested": nested, "label": public}] * 2
    result = redact_events(events)
    assert result == [sanitize(row) for row in events]
    assert "sample-hidden" not in json.dumps(result)
    if length > LEDGER_STRING_LIMIT:
        assert result[0]["label"].endswith("<truncated:10 chars>")


def test_reuse_is_bounded_and_expires_after_each_batch(monkeypatch):
    visits: Counter[str] = Counter()
    original = module.sanitize_text

    def track(value, **kwargs):
        visits[value] += 1
        return original(value, **kwargs)

    public = "repeat-this-field"
    changed = "sample@example.org"
    long = "x" * 513
    policy = RedactionPolicy.from_config({"pii": ["email"]})
    events = [{"text": public, "label": changed, "detail": long}] * 8
    with monkeypatch.context() as patch:
        patch.setattr(module, "sanitize_text", track)
        for _ in range(2):
            cleaned = redact_events(events, policy)
            assert all(row["label"] == REDACTED and row["text"] == public for row in cleaned)
    assert visits[public] == 2
    assert visits[changed] == visits[long] == 16


@pytest.mark.parametrize("reverse", [False, True])
def test_eviction_never_drops_checks_or_retains_mutable_records(reverse):
    strict = RedactionPolicy.from_config({"keys": ["ticket"]})
    allowed = RedactionPolicy.from_config({"allow_keys": ["token"]})
    first = {"label": "repeated", "ticket": "hidden", "token": "repeated"}
    events = [first, *({f"field{i}": f"value{i}"} for i in range(2200)), first]
    for policy in (allowed, strict) if reverse else (strict, allowed):
        result = redact_events(events, policy)
        assert result == [sanitize(row, policy=policy) for row in events]
        expected = (
            {"label": "repeated", "ticket": REDACTED, "token": REDACTED}
            if policy is strict
            else first
        )
        assert result[0] == result[-1] == expected
        assert result[0] is not result[-1]


@pytest.mark.parametrize("slot", ["value", "ui", "api", "expected", "actual", "old", "new"])
def test_masked_slots_remain_masked_after_a_plain_value_was_seen(slot):
    text = "repeat-in-all-contexts"
    events = [
        {"label": text},
        {"token": text},
        {"name": "Authorization", slot: text},
        {"label": text},
    ]
    assert redact_events(events) == [
        {"label": text},
        {"token": REDACTED},
        {"name": "Authorization", slot: REDACTED},
        {"label": text},
    ]
