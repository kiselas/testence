"""Known-value masking stays equivalent across a long series of independent sessions."""

import json
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import quote, quote_plus

import pytest

from testence.evidence import REDACTED, EvidenceWriter
from testence.evidence.events import Event
from testence.evidence.sanitize import RedactionPolicy, sanitize, sanitize_text


@pytest.mark.parametrize("deferred", [False, True])
def test_listener_uses_the_single_serialized_ledger_line(tmp_path, monkeypatch, deferred):
    original = Event.to_json
    calls = []

    def count(event):
        calls.append(event.seq)
        return original(event)

    monkeypatch.setattr(Event, "to_json", count)
    with EvidenceWriter(
        tmp_path, run_id="single", deferred=deferred, redact_values=["synthetic-private"]
    ) as writer:
        received: list[dict[str, Any]] = []
        writer.add_listener(received.append)
        event = writer.emit("note", values=["строка\nвторая", "synthetic-private", {"ok": True}])
        assert calls == [event.seq]
        assert "synthetic-private" not in repr(received)
        writer.activate()
    (line,) = writer.path.read_text(encoding="utf-8").splitlines()
    assert received == [json.loads(line)]
    received[0]["values"][2]["ok"] = False
    assert event.payload["values"][2]["ok"] is True
    assert json.loads(line)["values"][2]["ok"] is True


def test_failing_listener_cannot_change_another_listeners_outcome(tmp_path):
    with EvidenceWriter(tmp_path, run_id="isolation") as writer:
        received: list[dict[str, Any]] = []

        def faulty(document):
            document["result"]["ok"] = True
            raise RuntimeError("synthetic failure")

        writer.add_listener(faulty)
        writer.add_listener(received.append)
        writer.emit("step.end", test="test_failure", result={"ok": False})

    original, note = map(json.loads, writer.path.read_text(encoding="utf-8").splitlines())
    assert received == [original]
    assert original["result"] == {"ok": False}
    assert note["kind"] == "note" and note["text"] == "evidence listener failed"


def test_listener_can_emit_nested_event_without_replacing_outer_line(tmp_path):
    with EvidenceWriter(tmp_path, run_id="nested") as writer:
        seen: list[dict[str, Any]] = []

        def nest(event):
            if event["text"] == "outer":
                writer.emit("note", text="inner")

        writer.add_listener(nest)
        writer.add_listener(seen.append)
        writer.emit("note", text="outer")

    lines = [json.loads(row) for row in writer.path.read_text(encoding="utf-8").splitlines()]
    assert [row["text"] for row in lines] == ["outer", "inner"]
    assert seen == lines[::-1]


@pytest.mark.parametrize("deferred", [False, True])
def test_inventory_is_losslessly_referenced_only_inside_its_attempt(tmp_path, deferred):
    writer = EvidenceWriter(
        tmp_path, run_id="proof", deferred=deferred, redact_values=["private-key"]
    )
    emitted: list[dict[str, Any]] = []
    writer.add_listener(emitted.append)
    test = "test_save"
    first: list[Mapping[str, Any]] = [{"id": "a.1", "expected": "private-key"}]
    writer.bind_test(test, assertions=first, claims=["saved"], plan_digest="sha256:example")
    before = writer.emit("note", test=test).payload
    start = writer.emit("test.start", test=test).payload
    assert before == start and "private-key" not in json.dumps(start)
    assert start["assertions"][0]["id"] == "a.1"
    for kind in ("step.start", "step.end", "note", "assertion"):
        data: dict[str, str | bool] = {"detail": "still recorded"}
        if kind == "assertion":
            data.update(
                assertion_id="a.1",
                claim_id="saved",
                oracle_kind="api",
                expected=True,
                actual=True,
                outcome="passed",
                source="test.py:1",
            )
        row = writer.emit(kind, test=test, **data).payload
        assert "assertions" not in row
        assert {**row, "assertions": start["assertions"]} == {**start, **data}
    assert writer.context_for(test)["assertions"] == first
    assert writer.emit("note", test=test, assertions=["explicit"]).payload["assertions"] == [
        "explicit"
    ]
    assert writer.emit("test.end", test=test).payload == start
    assert writer.emit("note", test=test).payload == start
    writer.emit("test.start", test=test)
    writer.bind_test(test, assertions=[{"id": "a.2"}])
    assert writer.emit("note", test=test).payload["assertions"] == [{"id": "a.2"}]
    writer.emit("test.start", test=test)
    writer.unbind_test(test)
    assert not writer.context_for(test)
    writer.activate()
    writer.close()
    assert emitted == [json.loads(row) for row in writer.path.read_text().splitlines()]


def test_preparation_is_per_writer_and_per_change(tmp_path, monkeypatch):
    import importlib

    module = importlib.import_module("testence.evidence.sanitize")
    original = module._known_forms
    calls = []

    def spy(values, **kwargs):
        calls.append(len(values))
        return original(values, **kwargs)

    monkeypatch.setattr(module, "_known_forms", spy)
    first, second = "session-value-1", "other/值&2"
    writer = EvidenceWriter(tmp_path, run_id="long", redact_values=[first])
    before = len(calls)
    for i in range(10):
        writer.emit("note", test=f"test_{i}", detail=[first, json.dumps([first, first])])
    assert len(calls) == before
    writer.remember_secret(second)
    writer.remember_secret(second)
    writer.remember_secret("")
    assert len(calls) == before + 1
    assert calls[-1] == 1
    assert writer.redact_values == (first, second)
    assert writer.mask_text(f"{first} + {second}") == f"{REDACTED} + {REDACTED}"
    writer.emit("note", text=quote(second, safe=""))
    writer.close()
    ledger = writer.path.read_text(encoding="utf-8")
    assert first not in ledger and quote(second, safe="") not in ledger
    other = EvidenceWriter(tmp_path, run_id="other")
    assert other.mask_text(first) == first
    other.close()


@pytest.mark.parametrize("count", [0, 1, 31, 32, 33, 250])
def test_long_session_prefix_filter_matches_sequential_substitution(count):
    from testence.evidence.sanitize import _known_forms, _PreparedSecrets

    values = tuple(f"item-{i:04d} &值" for i in range(count))
    if count:
        values += ("ABCD", "ABCD-extra", "\nnew-line", "😀👍💡界")
    prepared = _PreparedSecrets(values)
    forms = sorted(_known_forms(values), key=len, reverse=True)
    samples = [
        "",
        "none",
        "abc",
        "ABC",
        "ABCD",
        "ABCD-extra",
        "prefix-ABCD",
        "ABCX",
        "😀👍💡界",
        "ABCD" + "a" * 4000,
    ]
    for v in values[:: max(1, count // 7)]:
        samples.extend(
            [
                v,
                "end " + v,
                v + " tail",
                quote(v, safe=""),
                quote_plus(v),
                repr(v)[1:-1],
                json.dumps(v)[1:-1],
                v.encode("unicode_escape").decode("ascii"),
            ]
        )
    for text in samples:
        expected = text
        for form in forms:
            expected = expected.replace(form, REDACTED)
        assert prepared.mask(text) == expected
    if count:
        assert sanitize_text("ABCD-extra", secrets=iter(values)) == REDACTED
        assert sanitize([values[0], values[-1]], secrets=iter(values)) == [REDACTED, REDACTED]


def test_override_even_for_ledger_keys_and_structured_content():
    policy = RedactionPolicy.from_config({"keys": ["intent", "nodeid", "project_id"]})
    data = {"intent": "one", "project_id": "two", "nodeid": "three", "status": "ok"}
    assert sanitize(data, policy=policy) == {
        **dict.fromkeys(("intent", "project_id", "nodeid"), REDACTED),
        "status": "ok",
    }
    assert sanitize_text("intent=one", policy=policy) == "intent=" + REDACTED
    assert sanitize_text("intent: two", policy=policy) == "intent: " + REDACTED


def test_callbacks_cannot_lose_new_values(tmp_path):
    writer = EvidenceWriter(tmp_path, run_id="threaded")
    values = [f"runtime-{i:04d}" for i in range(75)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(writer.remember_secret, values))
    assert set(writer.redact_values) == set(values)
    assert writer.sanitized(values) == [REDACTED] * len(values)
    writer.close()


@pytest.mark.parametrize("hide_claims", [False, True])
def test_bound_fields_match_whole_event_redaction(tmp_path, hide_claims):
    policy = RedactionPolicy.from_config(
        {"keys": ["plan_digest", *(["claims"] if hide_claims else [])], "pii": ["email"]}
    )
    writer = EvidenceWriter(tmp_path, run_id="proof", redaction_policy=policy, deferred=True)
    test = "test_save"
    alias = test + "@gw0"
    secret = "sample &value"
    params = {"nested": ["initial"]}
    claims = ["saved", quote(secret), "x@example.org", '{"password":"sample"}']
    writer.bind_test(
        test,
        identity={"case_id": "save", "variant_id": secret, "parameters": params, "value": "v"},
        claims=claims,
        plan_digest="digest",
        pytest_nodeid=alias,
    )
    emitted: list[dict[str, Any]] = []
    writer.add_listener(emitted.append)

    def check(**payload):
        expected = sanitize(
            {**writer.context_for(test), **payload}, secrets=writer.redact_values, policy=policy
        )
        event = writer.emit("note", test=alias, **payload)
        assert list(event.payload.items()) == list(expected.items())
        return event.payload

    first = check()
    if not hide_claims:
        first["claims"].clear()
    params["nested"].append("new")
    check(field="authToken")
    check(claims=["explicit"], variant_id="other", case_id="other")
    writer.remember_secret(secret)
    masked = check()
    assert masked["variant_id"] == masked["plan_digest"] == REDACTED
    assert masked["claims"] == (
        REDACTED if hide_claims else ["saved", REDACTED, REDACTED, '{"password":"<redacted>"}']
    )
    writer.bind_test(test, identity={"case_id": "new", "name": "password"}, claims=["after"])
    assert check(value="private")["value"] == REDACTED
    writer.unbind_test(alias)
    assert writer.emit("note", test=test).payload["case_id"] != "new"
    writer.activate()
    writer.close()
    assert [json.loads(line) for line in writer.path.read_text("utf-8").splitlines()] == emitted


def test_new_secret_invalidates_all_active_bindings(tmp_path):
    writer = EvidenceWriter(tmp_path, run_id="parallel")
    secret = "sample-runtime-secret"
    for test in ("first", "second"):
        writer.bind_test(test, identity={"case_id": test}, claims=[secret], test_digest=secret)
        assert writer.emit("note", test=test).payload["claims"] == [secret]
    writer.remember_secret(secret)
    for test in ("second", "first"):
        event = writer.emit("note", test=test)
        assert event.payload["claims"] == [REDACTED]
        assert event.payload["test_digest"] == REDACTED
        assert secret not in event.to_json()
    writer.close()


def test_bound_claims_are_masked_once_per_secret_snapshot(tmp_path, monkeypatch):
    import importlib

    module = importlib.import_module("testence.evidence.sanitize")
    original = module.sanitize_text
    calls = []

    def observe(text, **kwargs):
        if text == "saved-result":
            calls.append(text)
        return original(text, **kwargs)

    monkeypatch.setattr(module, "sanitize_text", observe)
    writer = EvidenceWriter(tmp_path, run_id="binding")
    test = "test_save"
    writer.bind_test(test, identity={"case_id": "save"}, claims=["saved-result"])
    for _ in range(10):
        assert writer.emit("note", test=test).payload["claims"] == ["saved-result"]
    assert len(calls) == 1
    writer.remember_secret("saved-result")
    assert writer.emit("note", test=test).payload["claims"] == [REDACTED]
    assert len(calls) == 2
    writer.close()


@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.parametrize("hidden", [[], ["plan"], ["path", "nodeid"]])
def test_bound_label_and_plan_match_fresh_masking(tmp_path, deferred, hidden):
    policy = RedactionPolicy.from_config({"keys": hidden, "pii": ["email"]})
    secret = "runtime &пример"
    test = f"test_order.py::test_menu[{quote(secret)}][user@example.org][{'x' * 520}]"
    alias = test + "@shared"
    original = {"id": "menu", "path": f"specs/{secret}.md", "title": "user@example.org"}
    emitted: list[dict[str, Any]] = []
    with EvidenceWriter(
        tmp_path, worker="gw1", redaction_policy=policy, deferred=deferred
    ) as writer:
        writer.add_listener(emitted.append)
        writer.bind_test(test, pytest_nodeid=alias, identity={"case_id": "save"}, plan=original)
        original["id"] = "changed"
        assert writer.context_for(alias)["plan"]["id"] == "menu"

        def check(**payload):
            context = writer.context_for(test)
            expected = sanitize({**context, **payload}, secrets=writer.redact_values, policy=policy)
            label = sanitize_text(test, secrets=writer.redact_values, policy=policy, limit=500)
            event = writer.emit("note", test=alias, **payload)
            assert event.test == label and "<truncated:" in label
            assert list(event.payload.items()) == list(expected.items())
            assert emitted[-1] == json.loads(event.to_json())
            return event

        first = check(nodeid=test)
        assert quote(secret) in first.test
        if "plan" not in hidden:
            first.payload["plan"].clear()
        writer.context_for(alias)["plan"].clear()
        check(plan={"id": "override", "name": "password", "value": "synthetic"})
        check(plan=None)
        check()
        writer.remember_secret(secret)
        after = check(nodeid=test)
        assert secret not in after.to_json() and quote(secret) not in after.to_json()
        writer.bind_test(
            test, pytest_nodeid=alias, identity={"case_id": "other"}, plan={"id": "new"}
        )
        assert check().payload["plan"] == (REDACTED if "plan" in hidden else {"id": "new"})
        writer.unbind_test(alias)
        assert "plan" not in writer.emit("note", test=test).payload
        writer.activate()
    assert emitted == [
        json.loads(row) for row in writer.path.read_text(encoding="utf-8").splitlines()
    ]


def test_live_and_nested_plan_values_are_read_again(tmp_path):
    inner = {"items": ["one"]}
    live = {"id": "before"}
    with EvidenceWriter(tmp_path) as writer:
        writer.bind_test("one", identity={"case_id": "one"}, plan=inner)
        writer.bind_test("two", identity={"case_id": "two", "plan": live})
        first = writer.emit("note", test="one")
        second = writer.emit("note", test="two")
        inner["items"].append("two")
        live["id"] = "after"
        assert writer.emit("note", test="one").payload["plan"] == inner
        assert writer.emit("note", test="two").payload["plan"] == live
        assert first.payload["plan"] == {"items": ["one"]}
        assert second.payload["plan"] == {"id": "before"}


def test_active_test_names_and_plans_are_masked_once_per_secret_snapshot(tmp_path, monkeypatch):
    from testence.evidence import writer as module

    text, sanitize_value = module.sanitize_text, module.sanitize
    labels, plans = [], []

    def count_label(value, **kwargs):
        labels.append(value)
        return text(value, **kwargs)

    def count_plan(value, **kwargs):
        if isinstance(value, dict) and "plan" in value:
            plans.append(value["plan"]["id"])
        return sanitize_value(value, **kwargs)

    monkeypatch.setattr(module, "sanitize_text", count_label)
    monkeypatch.setattr(module, "sanitize", count_plan)
    secret = "synthetic-runtime"
    names = [f"test.py::test_menu[{i}-{secret}]" for i in range(2)]
    with EvidenceWriter(tmp_path, worker="gw0") as writer:
        for test in names:
            writer.bind_test(test, identity={"case_id": "menu"}, plan={"id": secret})
        for _ in range(12):
            for test in names:
                event = writer.emit("note", test=test)
                assert event.test == test and event.payload["plan"]["id"] == secret
        assert labels == names and plans == [secret, secret]
        writer.remember_secret(secret)
        for test in names:
            for _ in range(3):
                event = writer.emit("note", test=test)
                assert event.test == test.replace(secret, REDACTED)
                assert event.payload["plan"]["id"] == REDACTED
        assert labels == names * 2 and plans == [secret] * 4


@pytest.mark.parametrize("suffix", ["@second", ""])
def test_rebinding_cannot_import_the_previous_variant_oracle(tmp_path, suffix):
    test = "test.py::test_save"
    previous, current = test + "@first", test + suffix
    with EvidenceWriter(tmp_path, worker="gw1") as writer:
        writer.bind_test(
            test, identity={"case_id": "save", "variant_id": "one"}, pytest_nodeid=previous
        )
        diff = [{"field": "order", "ui": {"items": [1]}, "api": {"items": [2]}}]
        event = writer.emit("oracle", test=previous, ok=False, diff=diff)
        event.payload["diff"][0]["ui"]["items"].clear()
        observed = writer.last_oracle_diff(previous)
        assert observed == diff
        observed[0]["api"]["items"].clear()
        assert writer.last_oracle_diff(test) == diff
        writer.bind_test(
            test, identity={"case_id": "save", "variant_id": "two"}, pytest_nodeid=current
        )
        assert writer.last_oracle_diff(current) is None
        assert not writer.context_for(previous)
        assert writer.emit("note", test=previous).test == previous
        assert writer.emit("note", test=current).payload["variant_id"] == "two"
        writer.emit("oracle", test=previous, ok=False, diff=diff)
        assert writer.last_oracle_diff(test) is None
        writer.emit("oracle", test=current, ok=False, diff=[{"field": "new"}])
        assert writer.last_oracle_diff(test) == [{"field": "new"}]
        writer.unbind_test(current)
        assert writer.last_oracle_diff(test) is None
