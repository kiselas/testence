"""Fast evidence filtering must obey the same policy for every field and shape."""

import importlib
import json

import pytest

from testence.evidence import REDACTED, EvidenceWriter
from testence.evidence.sanitize import RedactionPolicy, sanitize, sanitize_text


@pytest.mark.parametrize(
    ("text", "hidden"),
    [
        ("-----BEGIN PRIVATE KEY-----\nincomplete", "incomplete"),
        ("test+v1://name:pass@example.test", "pass"),
        ("AUTHORIZATION:\tCustom data", "data"),
        ("proxy-authorization:\u2003Digest user", "user"),
        ("eyJabcdefgh.abcdefgh.", "eyJabcdefgh"),
        ("xoxb-1234567890", "1234567890"),
        ("basic\u2003a", "\u2003a"),
        ("bearer\nabc", "abc"),
        ("Set-Cookie:\tid=example", "example"),
        ("?otp=synthetic", "synthetic"),
        ("field='raw value'", "raw value"),
        ("4222222222222", "4222222222222"),
        ("address a@b.io", "a@b.io"),
        ("0123456789", "0123456789"),
    ],
)
def test_literal_guards_cover_minimum_and_unicode_shapes(text, hidden):
    policy = RedactionPolicy.from_config(
        {"keys": ["field"], "url_params": ["otp"], "pii": ["email", "phone"]}
    )
    masked = sanitize_text(text, policy=policy)
    assert hidden not in masked and REDACTED in masked


def test_string_subclass_cannot_hide_mandatory_literal_or_length():
    class Label(str):
        def __contains__(self, value):
            return False

        def __len__(self):
            return 0

    text = "test+v1://name:pass@example.test 4222222222222"
    assert sanitize_text(Label(text)) == f"test+v1://name:{REDACTED}@example.test {REDACTED}"


def test_identifiers_do_not_scan_inapplicable_patterns(monkeypatch):
    module = importlib.import_module("testence.evidence.sanitize")

    class Inapplicable:
        def sub(self, *args):
            pytest.fail("tried a pattern despite a missing mandatory literal")

    patterns = (
        "_PEM_PRIVATE_KEY",
        "_URL_USERINFO",
        "_AUTHORIZATION_HEADER",
        "_JWT",
        "_COOKIE_HEADER",
        "_EMAIL",
    )
    policy = RedactionPolicy.from_config({"pii": ["email"]})
    # The outer pytest session may itself write a report before fixture teardown.
    with monkeypatch.context() as context:
        for name in patterns:
            context.setattr(module, name, Inapplicable())
        assert sanitize_text("public-menu.ru.core-140", policy=policy) == "public-menu.ru.core-140"
        assert sanitize_text("unusual-input", secrets=["unusual-input"], policy=policy) == REDACTED


def test_ledger_names_are_preclassified_only_under_the_matching_policy(monkeypatch):
    module = importlib.import_module("testence.evidence.sanitize")
    fields = (
        "expected",
        "scenario_title",
        "display_name",
        "statement",
        "claim_statements",
        "path",
        "schema",
        "capabilities",
        "requirements",
        "risk",
        "owner",
        "url",
    )
    data = dict.fromkeys(fields, "plain")
    policy = RedactionPolicy.from_config({"keys": list(fields)})
    assert sanitize(data, policy=policy) == dict.fromkeys(fields, REDACTED)
    assert sanitize({"field": "token", "expected": "plain"})["expected"] == REDACTED
    assert (
        sanitize({"expected": '{"password":"example"}'})["expected"] == '{"password":"<redacted>"}'
    )
    original = module._sensitive_key

    def classify(key, policy):
        assert key not in fields
        return original(key, policy)

    with monkeypatch.context() as context:
        context.setattr(module, "_sensitive_key", classify)
        assert sanitize(data) == data


def test_manifest_reapplies_secret_changes_to_the_selected_cases(tmp_path):
    with EvidenceWriter(tmp_path, run_id="checkpoint") as writer:
        cases = [{"expected": "sample-later", "display_name": "sample-now", "id": "visible"}]
        writer.remember_secret("sample-now")
        event = writer.emit("collection.end", selected=1, cases=cases)
        manifest = writer.run_dir / "manifest.json"
        first = json.loads(manifest.read_text(encoding="utf-8"))
        assert (
            first["selected"]
            == event.payload["cases"]
            == [{"expected": "sample-later", "display_name": REDACTED, "id": "visible"}]
        )
        event.payload["cases"][0]["id"] = "mutated"
        writer.remember_secret("sample-later")
        writer.emit("run.end", run_status="passed", exit_code=0)
        final = json.loads(manifest.read_text(encoding="utf-8"))
        assert final["selected"] == [
            {"expected": REDACTED, "display_name": REDACTED, "id": "visible"}
        ]
        assert cases[0]["display_name"] == "sample-now"
