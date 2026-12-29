"""Frequent UI field names must still follow every masking rule for their values."""

import importlib
import json

import pytest

from testence.evidence import REDACTED, EvidenceWriter
from testence.evidence.sanitize import RedactionPolicy, sanitize, sanitize_text

UI_KEYS = (
    "weakenings fingerprint tag role ariaLabel testid classes oracle_kind outcome actual"
    " assertion_id diff source exact matched css label within placeholder"
).split()


def test_fixed_ui_names_avoid_reclassification_but_new_names_do_not(monkeypatch):
    module = importlib.import_module("testence.evidence.sanitize")
    original = module._sensitive_key
    seen = []

    def track(key, policy):
        seen.append(key)
        return original(key, policy)

    monkeypatch.setattr(module, "_sensitive_key", track)
    data = dict.fromkeys(UI_KEYS, "plain")
    assert sanitize(data) == data
    assert sanitize_text("css='#saved'") == "css='#saved'"
    assert not set(seen).intersection(UI_KEYS)
    assert sanitize({"appField": 1, "appFieldToken": 2}) == {
        "appField": 1,
        "appFieldToken": REDACTED,
    }
    assert "appField" in seen and "appFieldToken" in seen


def test_project_keys_and_nested_secrets_override_ordinary_field_names():
    policy = RedactionPolicy.from_config({"keys": UI_KEYS})
    assert sanitize(dict.fromkeys(UI_KEYS, "private"), policy=policy) == dict.fromkeys(
        UI_KEYS, REDACTED
    )
    assert sanitize_text("css='private'", policy=policy) == f"css='{REDACTED}'"
    assert sanitize({"field": "accessToken", "actual": "private"})["actual"] == REDACTED
    result = sanitize(
        {"fingerprint": {"ariaLabel": "Bearer synthetic-value"}, "actual": '{"password":"private"}'}
    )
    assert result["fingerprint"]["ariaLabel"] == "Bearer " + REDACTED
    assert json.loads(result["actual"]) == {"password": REDACTED}


@pytest.mark.parametrize("bound", [True, False])
def test_each_event_is_fresh_masked_and_flushed_before_close(tmp_path, bound):
    with EvidenceWriter(tmp_path, run_id="ui", worker="") as writer:
        for name in ("left", "right"):
            if bound:
                writer.bind_test(name, identity={"case_id": name, "attempt_id": f"attempt-{name}"})
        source = {"id": "left", "classes": ["visible"], "ariaLabel": "runtime-value"}
        first = writer.emit("step.end", "left", fingerprint=source)
        first.payload["fingerprint"]["classes"].clear()
        source["id"] = "right"
        writer.remember_secret("runtime-value")
        second = writer.emit("step.end", "right", fingerprint=source)
        source["id"] = "left"
        third = writer.emit("step.end", "left", fingerprint=source)
        rows = [json.loads(line) for line in writer.path.read_text(encoding="utf-8").splitlines()]
        assert [row["seq"] for row in rows] == [1, 2, 3]
        assert [row["test"] for row in rows] == ["left", "right", "left"]
        assert [row["fingerprint"]["id"] for row in rows] == ["left", "right", "left"]
        assert [row["fingerprint"]["ariaLabel"] for row in rows] == [
            "runtime-value",
            REDACTED,
            REDACTED,
        ]
        assert all(row["fingerprint"]["classes"] == ["visible"] for row in rows)
        assert first.payload["case_id"] == third.payload["case_id"] != second.payload["case_id"]
        assert rows[1] == json.loads(second.to_json()) and rows[2] == json.loads(third.to_json())
