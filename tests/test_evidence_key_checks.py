"""Fast evidence key checks must retain whole words, parts and surrounding context."""

import pytest

from testence.evidence import REDACTED, EvidenceWriter
from testence.evidence.sanitize import RedactionPolicy, is_sensitive_key, sanitize, sanitize_text


@pytest.mark.parametrize(
    "key",
    [
        "pin",
        "otp",
        "creds",
        "pwd",
        "sid",
        "pass",
        "session",
        "authToken2",
        "clientsecret7",
        "bearerid",
        "cookie",
        "api_key",
        "UserPin",
        "one.PIN",
        "a-pass-code",
        "authKey",
        "account/session",
        "password",
        "private-key",
    ],
)
def test_sensitive_fields_still_mask_nested_containers(key):
    assert is_sensitive_key(key)
    assert sanitize({key: {"value": "sample"}}) == {key: REDACTED}


@pytest.mark.parametrize(
    "key",
    [
        "pinned",
        "passage",
        "passwordlesslabeltoken",
        "sessionms",
        "0",
        "sha256",
        "testid",
        "уровень",
    ],
)
def test_ordinary_labels_and_embedded_fragments(key):
    expected = key == "passwordlesslabeltoken"
    assert is_sensitive_key(key) is expected
    assert sanitize({key: "sample"}) == {key: REDACTED if expected else "sample"}


@pytest.mark.parametrize(
    "key",
    [
        "code",
        "issues",
        "value",
        "test_method",
        "title",
        "links",
        "testid",
        "exact",
        "waited_ms",
        "by_op",
        "near",
        "confirmation",
        "failure_capture",
        "sha256",
        "http",
        "https",
        "css",
        "label",
        "placeholder",
        "within",
    ],
)
def test_fixed_fields_remain_sensitive_under_project_rules(tmp_path, key):
    assert not is_sensitive_key(key)
    policy = RedactionPolicy.from_config({"keys": [key]})
    assert is_sensitive_key(key, policy)
    assert "private" not in sanitize_text(f"{key}=private", policy=policy)
    with EvidenceWriter(tmp_path, worker="", deferred=True, redaction_policy=policy) as writer:
        writer.bind_test("case", identity={"case_id": "case"})
        for value in ("first private", "second private"):
            event = writer.emit("note", test="case", detail={key: value})
            assert event.payload["detail"] == {key: REDACTED}
            assert value not in event.to_json()


@pytest.mark.parametrize("slot", ["FIELD", "NaMe", "hEaDeR", "PARAM", "Parameter", "Key"])
def test_check_all_name_slots_even_after_an_ordinary_one(slot):
    data = {"name": "label", "actual": "sample", slot: "pin", "VALUE": "sample", "new": None}
    result = sanitize(data)
    assert result["actual"] == result["VALUE"] == REDACTED
    assert result["new"] is None
    assert result[slot] == "pin"


def test_plain_code_remains_distinct_from_url_only_credential():
    assert sanitize({"code": "ordinary"}) == {"code": "ordinary"}
    assert "private" not in sanitize_text("https://example.test/a?code=private")
    assert "private" not in sanitize_text("https://example.test/a?%63ode=private")


def test_custom_word_and_fragment_checks_still_use_policy():
    policy = RedactionPolicy.from_config({"keys": ["amount"], "allow_keys": ["session"]})
    assert is_sensitive_key("amount", policy)
    assert is_sensitive_key("totalAmount", policy)
    assert not is_sensitive_key("session", policy)
    assert not is_sensitive_key("amounts", policy)
    assert "private" not in sanitize_text("amount=private", policy=policy)


def test_string_subclass_does_not_choose_fast_path():
    class Key(str):
        def isascii(self):
            raise AssertionError("custom classifier")

        def lower(self):
            raise AssertionError("custom classifier")

    assert is_sensitive_key(Key("clientPin"))
    assert not is_sensitive_key(Key("label"))
