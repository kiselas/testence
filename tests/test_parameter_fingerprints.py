"""Parameter identity must remain safe for deliberately malformed test input."""

import json

import pytest

from testence.identity import parameter_fingerprints, variant_id


@pytest.mark.parametrize(
    "value",
    ["\ud800", "\udfff", "\ud800\udc00", {"nested": ["\ud800", "α"]}],
    ids=["high", "low", "pair", "nested"],
)
def test_surrogate_parameters_collect_with_distinct_digest_only_identities(value):
    parameters = {"sample": value}
    variant, metadata = variant_id(parameters)
    assert (variant, metadata) == variant_id(parameters)
    assert list(metadata) == ["sample"]
    assert len(metadata["sample"]) == 64 and int(metadata["sample"], 16) >= 0
    assert len(variant) == len("variant-") + 20
    json.dumps(metadata, ensure_ascii=False).encode("utf-8")


def test_variant_fingerprints_keep_code_units_separate_from_text_and_scalar_values():
    values = [
        "\ud800",
        "\ud801",
        "\udc00",
        "\ud800\udc00",
        "\U00010000",
        r"\ud800",
        "?",
        "\ufffd",
        "",
    ]
    variants = [variant_id({"value": value}) for value in values]
    assert len({key for key, _ in variants}) == len(values)
    assert len({metadata["value"] for _, metadata in variants}) == len(values)


def test_parameter_fingerprint_keeps_existing_utf8_bytes():
    import hashlib

    value = {"z": [True, None, "🍲"], "a": "Привет"}
    payload = '{"a":"Привет","z":[true,null,"🍲"]}'.encode("utf-8")
    assert parameter_fingerprints({"data": value}) == {"data": hashlib.sha256(payload).hexdigest()}
