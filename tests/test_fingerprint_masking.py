"""Fingerprint masking follows every live credential change without redoing stable expansion."""

import importlib
import json
from urllib.parse import quote, quote_plus

import pytest

from testence.evidence import REDACTED, EvidenceWriter
from testence.evidence.sanitize import _PreparedSecrets
from testence.fingerprints import FingerprintStore


@pytest.mark.parametrize("size", [0, 1, 31, 32, 64])
def test_store_matches_fresh_expansion_for_each_snapshot(tmp_path, size):
    configured = tuple(f"project/{i} +值" for i in range(size))
    with EvidenceWriter(tmp_path, run_id="live", redact_values=configured) as writer:
        store = FingerprintStore(
            tmp_path / "fp.json",
            worker="",
            redact_values=writer.redact_values,
            live_secrets=lambda: writer.redact_values,
        )
        for extra in ("", "ABCD", "BCDE", "ABCDE-long", "тест+😀", "new\n&/", "ABCD"):
            writer.remember_secret(extra)
            reference = _PreparedSecrets((*configured, *writer.redact_values))
            snapshot = store._redact_values
            assert snapshot.values == reference.values
            assert snapshot.forms == reference.forms
            assert snapshot.prefixes == reference.prefixes
            assert snapshot is store._redact_values
            for sample in ("ABCDE", "ABCDE-long-tail", "a", *reference.forms):
                assert snapshot.mask(sample) == reference.mask(sample)


def test_late_values_are_masked_in_each_field_and_on_disk(tmp_path, monkeypatch):
    module = importlib.import_module("testence.evidence.sanitize")
    original = module._known_forms
    calls = []

    def count(values, **kwargs):
        calls.append(tuple(values))
        return original(values, **kwargs)

    path = tmp_path / "store.json"
    seed = "local_fixture&seed"
    value = "новое + значение/🙂"
    with EvidenceWriter(tmp_path, run_id="ledger", redact_values=[seed]) as writer:
        store = FingerprintStore(
            path,
            worker="",
            redact_values=writer.redact_values,
            live_secrets=lambda: writer.redact_values,
        )
        with monkeypatch.context() as context:
            context.setattr(module, "_known_forms", count)
            store.record("test", "save", "Save", {"text": seed})
            assert store.get("test", "save") == {"text": REDACTED}
            assert store.holds("test", "save", "Save")
            assert calls == [(seed, seed)]
            writer.remember_secret(value)
            calls.clear()
            for item in (
                value,
                quote(value, safe=""),
                quote_plus(value),
                value.encode("unicode_escape").decode("ascii"),
            ):
                store.record(
                    "case-" + value,
                    "show " + item,
                    "label=" + value,
                    {"text": item, "classes": [seed]},
                )
                assert store.get("case-" + value, "show " + item) == {
                    "text": REDACTED,
                    "classes": [REDACTED],
                }
                assert not store.holds("case-" + value, "show " + item, "label=" + value)
            assert calls == [(seed, seed, value)]
            store.flush()
            assert store._prepared is None
            assert store.get("test", "save") == {"text": REDACTED}
            assert calls == [(seed, seed, value)] * 2
    data = path.read_text(encoding="utf-8")
    assert len(json.loads(data)) == 2
    for secret in (
        seed,
        value,
        quote(value, safe=""),
        quote_plus(value),
        value.encode("unicode_escape").decode("ascii"),
    ):
        assert secret not in data
    other = FingerprintStore(tmp_path / "other.json", worker="")
    other.record("test", "save", "Save", {"text": value})
    assert other.get("test", "save") == {"text": value}


def test_supplier_is_checked_for_each_field_in_a_single_write(tmp_path):
    calls = []

    def provider():
        calls.append(1)
        return tuple(f"private-{i}" for i in range(1, len(calls) + 1))

    path = tmp_path / "store.json"
    store = FingerprintStore(path, worker="", live_secrets=provider)
    # record sanitizes the locator, the fingerprint, then the test id and intent.
    store.record("test-private-3", "label-private-4", "field-private-1", {"text": "private-2"})
    assert len(calls) == 4
    store.flush()
    raw = path.read_text(encoding="utf-8")
    assert "private-" not in raw
    assert raw.count(REDACTED) == 4


def test_mutable_live_input_does_not_reuse_a_snapshot(tmp_path):
    values = ["first_value"]
    store = FingerprintStore(tmp_path / "fp.json", worker="", live_secrets=lambda: values)
    store.record("one", "go", "Go", {"text": values[0]})
    values.append("second_value")
    store.record("two", "go", "Go", {"text": values[1]})
    assert store._prepared is None
    assert store.get("two", "go") == {"text": REDACTED}


def test_store_follows_replaced_session_of_same_size(tmp_path):
    old = ("sample-old",)
    current = old
    store = FingerprintStore(tmp_path / "store.json", worker="", live_secrets=lambda: current)
    store.record("a", "save", "Save", {"text": current[0]})
    current = ("sample-new",)
    store.record("b", "save", "Save", {"text": current[0]})
    current = old
    store.record("c", "save", "Save", {"text": current[0]})
    assert all(store.get(item, "save") == {"text": REDACTED} for item in "abc")
    store.flush()
    assert "sample-" not in store.path.read_text(encoding="utf-8")
