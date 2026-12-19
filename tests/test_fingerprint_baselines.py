"""Incomplete or ambiguous diagnostic memory cannot justify skipping a fresh read."""

import json

import pytest

from testence.fingerprints import FingerprintStore


@pytest.mark.parametrize(
    "data",
    [[], ["bad"], 42, None, {"t::i": "bad"}, {"t::i": {"target": "a", "fingerprint": ["x"]}}],
)
def test_bad_cache_shape_is_a_miss(tmp_path, data):
    path = tmp_path / "fp.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    store = FingerprintStore(path, worker="")
    assert store.holds("t", "i", "a") is False
    assert store.get("t", "i") is None
    store.record("t", "i", "a", {"tag": "button"})
    store.flush()
    assert FingerprintStore(path, worker="").holds("t", "i", "a")


def test_masked_targets_are_not_an_identity(tmp_path):
    path = tmp_path / "fp.json"
    secrets = ("synthetic-a-4242", "synthetic-b-8181")
    store = FingerprintStore(path, worker="", redact_values=secrets)
    store.record("t", "i", f"label={secrets[0]}", {"tag": "input"})
    store.flush()
    data = path.read_text(encoding="utf-8")
    assert not any(secret in data for secret in secrets)
    reloaded = FingerprintStore(path, worker="", redact_values=secrets)
    assert not reloaded.holds("t", "i", f"label={secrets[1]}")
    assert not reloaded.holds("t", "i", json.loads(data)["t::i"]["target"])
    assert reloaded.get("t", "i") == {"tag": "input"}


def test_long_targets_are_not_an_identity_by_prefix(tmp_path):
    store = FingerprintStore(tmp_path / "fp.json", worker="")
    prefix = "css=" + ("x" * 10000)
    store.record("t", "i", prefix + "-one", {"tag": "div"})
    assert not store.holds("t", "i", prefix + "-two")


def test_non_utf8_cache_is_a_miss(tmp_path):
    path = tmp_path / "fp.json"
    path.write_bytes(b"\xff")
    assert FingerprintStore(path, worker="").get("t", "i") is None
