"""An updated event must contain every masked field in its original slot."""

import json
from copy import deepcopy
from typing import Any
from unittest.mock import patch

import pytest

from testence.evidence import REDACTED, EvidenceWriter
from testence.evidence.sanitize import sanitize


def _bind(writer):
    writer.bind_test(
        "case",
        pytest_nodeid="case@worker",
        identity={
            "case_id": "case",
            "parameters": {"label": "bound"},
            "variant_id": "first",
            "proof_id": "p",
        },
        plan={"id": "original"},
        claims=["read"],
        assertions=[{"id": "visible"}],
        test_digest="bound-digest",
    )


@pytest.mark.parametrize("kind", ["step.start", "step.end", "note", "test.end"])
@pytest.mark.parametrize(
    "override",
    [
        {"plan": {"id": "explicit", "meta": {"token": "confidential"}}},
        {"claims": ["alternate", "confidential"]},
        {"proof_id": "explicit", "variant_id": "later", "test_digest": "replacement"},
        {"parameters": {"label": "explicit", "actual": "confidential"}},
        {"assertions": [{"id": "explicit", "actual": "confidential"}]},
        {"name": "password", "actual": "confidential", "value": "confidential"},
    ],
)
def test_explicit_and_inherited_values_preserve_order_and_isolation(tmp_path, kind, override):
    secrets = ("confidential",)
    with EvidenceWriter(tmp_path, worker="", deferred=True, redact_values=secrets) as writer:
        _bind(writer)
        baseline = writer.context_for("case")
        writer.emit("test.start", test="case")
        payload = {"detail": "before", **deepcopy(override), "tail": "after"}
        expected = deepcopy(baseline)
        if kind != "test.end":
            del expected["assertions"]
        expected.update(payload)
        clean = sanitize(expected, secrets=secrets)
        row = writer.emit(kind, test="case@worker", **payload)
        assert list(row.payload.items()) == list(clean.items())
        assert "confidential" not in row.to_json()
        queued = writer._pending[-1][1]
        assert queued == (row.to_json() + "\n").encode()
        row.payload["plan"].clear()
        row.payload["claims"].clear()
        row.payload["parameters"].clear()
        if "assertions" in row.payload:
            row.payload["assertions"].clear()
        assert writer.context_for("case") == baseline
        next_row = (
            writer.emit("test.end", test="case")
            if kind != "test.end"
            else writer.emit("note", test="case")
        )
        assert list(next_row.payload.items()) == list(baseline.items())
        assert next_row.payload["plan"] == {"id": "original"}
        assert queued == writer._pending[-2][1]


@pytest.mark.parametrize("damage", ["drop", "rename", "add"])
def test_redaction_field_mismatch_cannot_commit_a_partial_event(tmp_path, damage):
    with EvidenceWriter(tmp_path, worker="", deferred=True) as writer:
        _bind(writer)
        emitted: list[dict[str, Any]] = []
        writer.add_listener(emitted.append)
        start = writer.emit("test.start", test="case")
        clean = writer._masked_fields

        def damaged(test, kind, fresh):
            result = clean(test, kind, fresh)
            if damage != "add":
                result.pop("token")
            if damage != "drop":
                result["other"] = "unexpected"
            return result

        queued = list(writer._pending)
        with patch.object(writer, "_masked_fields", damaged):
            with pytest.raises(ValueError, match="redaction changed event field names"):
                writer.emit("note", test="case", token="confidential")
        assert writer._pending == queued
        assert emitted == [json.loads(start.to_json())]
        following = writer.emit("note", test="case", token="confidential")
        assert following.seq == start.seq + 1
        assert following.payload["token"] == REDACTED
        assert "confidential" not in repr(emitted)


def test_late_secret_applies_to_cached_binding_and_explicit_replacement(tmp_path):
    with EvidenceWriter(tmp_path, worker="", deferred=True) as writer:
        _bind(writer)
        before = writer.emit("note", test="case")
        assert before.payload["plan"]["id"] == "original"
        writer.remember_secret("original")
        for payload in ({}, {"plan": {"id": "original"}}, {}):
            after = writer.emit("note", test="case", **payload)
            assert after.payload["plan"]["id"] == REDACTED
            assert "original" not in after.to_json()
