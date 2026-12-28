"""Incremental redaction must match full expansion at each session boundary."""

import importlib
import json
from urllib.parse import quote, quote_plus

import pytest

from testence.evidence import REDACTED, EvidenceWriter
from testence.evidence.sanitize import _PreparedSecrets


@pytest.mark.parametrize("initial", [0, 1, 31, 32, 64])
def test_prepared_snapshots_match_rebuilding_every_prefix(tmp_path, initial):
    values = [f"seed-{i:03d} &/值" for i in range(initial)]
    # Equal length overlaps exercise the exact iteration order for this process.
    additions = [
        "ABCD",
        "BCDE",
        "ABCDE-long",
        "<redacted>-tail",
        "value\nwith spaces",
        "тест+😀",
        "a",
        "",
        "ABCD",
    ]
    with EvidenceWriter(tmp_path, run_id="sessions", redact_values=values) as writer:
        snapshots = [writer._redact_values]
        for extra in additions:
            writer.remember_secret(extra)
            if extra and extra not in values:
                values.append(extra)
            snapshot = writer._redact_values
            reference = _PreparedSecrets(values)
            assert snapshot.values == reference.values
            assert snapshot.forms == reference.forms
            assert snapshot.prefixes == reference.prefixes
            for sample in (
                "ABCDE",
                "ABCDE-long-tail",
                "ABCD-tail",
                "тест+😀",
                "name " + extra,
                quote(extra, safe=""),
                quote_plus(extra),
                json.dumps(extra)[1:-1],
                extra.encode("unicode_escape").decode("ascii"),
            ):
                assert writer.mask_text(sample) == reference.mask(sample)
            snapshots.append(snapshot)
        for previous in snapshots:
            assert previous.forms == _PreparedSecrets(previous.values).forms
        assert snapshots[0].mask("ABCD") == "ABCD"
        assert snapshots[-1].mask("ABCD") == REDACTED


def test_each_new_session_encodes_only_the_new_value(tmp_path, monkeypatch):
    module = importlib.import_module("testence.evidence.sanitize")
    original = module.urllib.parse.quote_plus
    seen = []

    def record(secret, *args, **kwargs):
        seen.append(secret)
        return original(secret, *args, **kwargs)

    with monkeypatch.context() as context:
        context.setattr(module.urllib.parse, "quote_plus", record)
        inputs = [f"test-session/{i} 值" for i in range(64)]
        with EvidenceWriter(tmp_path, run_id="first", redact_values=inputs[:2]) as writer:
            for secret in inputs[2:]:
                writer.remember_secret(secret)
                writer.remember_secret(secret)
            assert writer.redact_values == tuple(inputs)
            assert seen == inputs
            assert writer.mask_text(" ".join(inputs)) == " ".join([REDACTED] * len(inputs))
        with EvidenceWriter(tmp_path, run_id="other") as other:
            assert other.mask_text(inputs[0]) == inputs[0]
            other.remember_secret(inputs[0])
            assert other.mask_text(inputs[0]) == REDACTED
            assert other.mask_text(inputs[-1]) == inputs[-1]
        assert seen == inputs + inputs[:1]
