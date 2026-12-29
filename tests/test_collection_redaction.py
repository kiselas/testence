"""Mask the entire collection without letting one field authorize another."""

import importlib
import json
from typing import Any

import pytest

from testence.evidence import REDACTED, EvidenceWriter
from testence.evidence.sanitize import RedactionPolicy, sanitize


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("worker", ["", "gw2"])
def test_inventory_rechecks_every_disclosure_context(tmp_path, worker, reverse):
    policy = RedactionPolicy.from_config({"keys": ["ticket"], "pii": ["email"]})
    text = "shared sample"
    visible: dict[str, Any] = {
        "display_name": text,
        "target": {"kind": "role", "name": "Password", "value": text},
    }
    hidden = {
        "field": "ticket",
        "expected": text,
        "ticket": text,
        "note": "guest@example.org",
        "detail": '{"password":"sample-value"}',
    }
    cases = [hidden, visible] if reverse else [visible, hidden]
    payload: dict[str, Any] = dict(nodeids=[text, text], cases=cases)
    expected = sanitize(payload, policy=policy)
    with EvidenceWriter(tmp_path, worker=worker, deferred=True, redaction_policy=policy) as writer:
        event = writer.emit("collection.end", **payload)
        assert event.payload == expected
        private = event.payload["cases"][0 if reverse else 1]
        assert private["ticket"] == private["expected"] == private["note"] == REDACTED
        assert private["detail"] == '{"password":"<redacted>"}'
        public = event.payload["cases"][1 if reverse else 0]
        assert public == visible
        public["target"]["value"] = "mutated"
        assert visible["target"]["value"] == text
        assert json.loads(writer._pending[0][1])["cases"] == expected["cases"]


def test_inventory_reuses_only_unchanged_text_within_one_record(tmp_path, monkeypatch):
    module = importlib.import_module("testence.evidence.sanitize")
    original = module.sanitize_text
    visits = []

    def observe(text, **kwargs):
        visits.append(text)
        return original(text, **kwargs)

    monkeypatch.setattr(module, "sanitize_text", observe)
    label = "inventory sample"
    rows = [{"id": label, "display_name": label} for _ in range(10)]
    with EvidenceWriter(tmp_path, deferred=True) as writer:
        writer.bind_test("case", identity={"case_id": "case"})
        writer.emit("note", test="case", label="attempt text")
        active = writer._event_memo
        assert active is not None
        for calls in (1, 2):
            assert writer.emit("collection.end", cases=rows).payload["cases"] == rows
            assert visits.count(label) == calls
            assert writer._event_memo is active and label not in active[1].unchanged
        writer.remember_secret(label)
        after = writer.emit("collection.end", cases=rows)
        assert after.payload["cases"] == [{"id": REDACTED, "display_name": REDACTED}] * 10
        assert label not in after.to_json()


def test_collection_honors_a_policy_change_during_the_walk(tmp_path):
    keys: set[str] = set()
    policy = RedactionPolicy(keys=keys)  # type: ignore[arg-type]

    class Cases(list):
        def __iter__(self):
            yield {"ticket": "synthetic"}
            keys.add("ticket")
            yield {"ticket": "synthetic"}

    with EvidenceWriter(tmp_path, deferred=True, redaction_policy=policy) as writer:
        result = writer.emit("collection.end", cases=Cases())
        assert result.payload["cases"] == [{"ticket": "synthetic"}, {"ticket": REDACTED}]
