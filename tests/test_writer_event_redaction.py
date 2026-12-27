"""An event may reuse text analysis, never an earlier field's disclosure rules."""

import importlib
import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from typing import Any
from urllib.parse import quote, quote_plus

import pytest

from testence.evidence import REDACTED, EvidenceWriter
from testence.evidence.sanitize import RedactionPolicy, sanitize


def bind(writer, test="case"):
    writer.bind_test(test, identity={"case_id": test}, pytest_nodeid=test + "@worker")


@pytest.mark.parametrize("slot", ["name", "field", "header", "key", "param", "parameter"])
@pytest.mark.parametrize("reverse", [False, True])
def test_each_field_keeps_its_context_across_events(tmp_path, slot, reverse):
    value = "synthetic field"
    public: dict[str, Any] = dict(
        label=value, target=dict(kind="role", name="Password", value=value)
    )
    hidden: dict[str, Any] = {slot: "Password", "token": value, "value": value, "expected": value}
    payloads = [public, hidden, public]
    if reverse:
        payloads = [hidden, public, hidden]
    with EvidenceWriter(tmp_path, deferred=True) as writer:
        bind(writer)
        for data in payloads:
            event = writer.emit("note", test="case@worker", **data)
            assert event.payload == sanitize({**writer.context_for("case"), **data})
            if data is hidden:
                assert value not in event.to_json()
            else:
                assert event.payload["target"]["value"] == value


@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.parametrize("mode", ["test", "step"])
def test_learning_a_secret_invalidates_all_spellings_and_preserves_delivery(
    tmp_path, deferred, mode
):
    secret = "sample &value"
    forms = [secret, quote(secret, safe=""), quote_plus(secret)]
    seen: list[dict[str, Any]] = []
    with EvidenceWriter(tmp_path, deferred=deferred, durability=mode) as writer:
        writer.add_listener(seen.append)
        bind(writer)
        before = writer.emit("note", test="case", labels=forms)
        assert before.payload["labels"] == forms
        writer.remember_secret(secret)
        assert writer._event_memo is None
        after = writer.emit("note", test="case@worker", labels=forms)
        assert after.payload["labels"] == [REDACTED] * len(forms)
        assert all(value not in after.to_json() for value in forms)
        writer.activate()
        after.payload["labels"].clear()
        assert seen[-1]["labels"] == [REDACTED] * len(forms)
    assert [json.loads(line) for line in writer.path.read_bytes().splitlines()] == seen


@pytest.mark.parametrize("boundary", ["bind", "unbind", "start", "end", "switch", "close"])
def test_only_the_current_attempt_can_retain_values(tmp_path, boundary):
    with EvidenceWriter(tmp_path, deferred=True) as writer:
        bind(writer, "other")
        bind(writer)
        writer.emit("note", test="case", label="prior attempt")
        assert writer._event_memo is not None
        _, memo = writer._event_memo
        assert "prior attempt" in memo.unchanged
        if boundary == "bind":
            bind(writer)
        elif boundary == "unbind":
            writer.unbind_test("case@worker")
        elif boundary == "switch":
            writer.emit("note", test="other", label="new attempt")
        elif boundary == "close":
            writer.close()
        else:
            writer.emit(f"test.{boundary}", test="case")
        current = writer._event_memo
        if boundary in ("switch", "start"):
            assert current is not None and current[1] is not memo
            assert "prior attempt" not in current[1].unchanged
        else:
            assert current is None


def test_repeated_values_never_reuse_mutable_output(tmp_path):
    value = {"items": [{"label": "initial"}]}
    with EvidenceWriter(tmp_path, deferred=True) as writer:
        bind(writer)
        first = writer.emit("note", test="case", nested=value)
        second = writer.emit("note", test="case", nested=value)
        original = deepcopy(value)
        first.payload["nested"]["items"].clear()
        value["items"][0]["label"] = "changed"
        third = writer.emit("note", test="case", nested=value)
        assert second.payload["nested"] == original
        assert third.payload["nested"] == value


def test_policy_with_live_sets_cannot_reuse_decisions(tmp_path):
    names: set[str] = set()
    policy = RedactionPolicy(keys=names)  # type: ignore[arg-type]
    with EvidenceWriter(tmp_path, deferred=True, redaction_policy=policy) as writer:
        bind(writer)
        assert writer.emit("note", test="case", ticket="abc").payload["ticket"] == "abc"
        names.add("ticket")
        assert writer.emit("note", test="case", ticket="abc").payload["ticket"] == REDACTED
        assert writer._event_memo is None


def test_only_short_unchanged_native_strings_are_reused(tmp_path, monkeypatch):
    module = importlib.import_module("testence.evidence.sanitize")
    original = module.sanitize_text
    visits = []

    class Label(str):
        pass

    def track(text, **kwargs):
        visits.append(text)
        return original(text, **kwargs)

    public = "repeated"
    email = "sample@example.org"
    long = "x" * 513
    nested = '{"password":"sample-value"}'
    policy = RedactionPolicy.from_config({"pii": ["email"]})
    monkeypatch.setattr(module, "sanitize_text", track)
    with EvidenceWriter(tmp_path, deferred=True, redaction_policy=policy) as writer:
        bind(writer)
        for _ in range(3):
            event = writer.emit(
                "note", test="case", labels=[public, email, long, Label("custom"), nested]
            )
            assert event.payload["labels"] == [
                public,
                REDACTED,
                long,
                "custom",
                '{"password":"<redacted>"}',
            ]
        assert visits.count(public) == 1
        assert visits.count(email) == visits.count(long) == visits.count("custom") == 3
        assert writer._event_memo is not None
        assert writer._event_memo[1].unchanged.isdisjoint([email, long, "custom", nested])


def test_eviction_and_mutable_parameters_still_recheck_sensitive_fields(tmp_path):
    policy = RedactionPolicy.from_config({"keys": ["ticket"]})
    with EvidenceWriter(tmp_path, deferred=True, redaction_policy=policy) as writer:
        params = {"label": "same text"}
        writer.bind_test("case", identity={"case_id": "case", "parameters": params})
        writer.emit("note", test="case", ticket="same text")
        params.update(ticket="same text")
        many = {f"key{i}": f"entry{i}" for i in range(2200)}
        event = writer.emit("note", test="case", many=many, ticket="same text")
        assert writer._event_memo is not None
        memo = writer._event_memo[1]
        assert len(memo.unchanged) <= 2048 and len(memo.keys) <= 512
        assert event.payload["many"] == many
        assert event.payload["ticket"] == event.payload["parameters"]["ticket"] == REDACTED


def test_callbacks_cannot_use_an_old_snapshot_after_secret_registration(tmp_path):
    with EvidenceWriter(tmp_path, deferred=True) as writer:
        bind(writer)
        bind(writer, "other")
        secret = "runtime-example"

        def emit(i):
            return writer.emit("note", test="case" if i % 2 else "other", label=secret).payload[
                "label"
            ]

        with ThreadPoolExecutor(max_workers=3) as pool:
            assert list(pool.map(emit, range(16))) == [secret] * 16
            writer.remember_secret(secret)
            assert list(pool.map(emit, range(16))) == [REDACTED] * 16
