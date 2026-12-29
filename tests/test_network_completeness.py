"""An omitted request may be the second mutation behind a single click."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from testence.api import Response
from testence.dsl import Actions
from testence.engine import NetRecord, Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.oracle import (
    ExpectedState,
    OracleFailed,
    OracleInconclusive,
    RequestExpectation,
    save_and_verify_state,
)
from testence.persistence import PersistenceTracker, Rule

BASE = "http://127.0.0.1:1234"
BUTTON = Target("css", "#save")


def mutation(status=201):
    return NetRecord("POST", BASE + "/save", status, 0, 1, response_body='{"id":"one"}')


def setup_save(monkeypatch, during, complete, initial=0):
    engine = PlaywrightCdpEngine(capture_network_bodies=True)
    engine._capture_omissions["network_record_cap"] = initial
    engine._net.append(mutation())
    events = []

    def emit(kind, **fields):
        events.append((kind, fields))
        return SimpleNamespace(worker="", seq=len(events))

    def click(*args, **kwargs):
        during(engine)

    def wait(path, *, since, **kwargs):
        assert since == 1
        complete(engine)
        return next((r for r in engine._net[since:] if r.status), None)

    monkeypatch.setattr(engine, "click", click)
    monkeypatch.setattr(engine, "wait_for_response", wait)
    rule = Rule("visible", BUTTON.describe(), "POST", "/save", "/read", "a" * 64)
    tracker = PersistenceTracker({"stored": rule}, BASE)
    return Actions(engine, SimpleNamespace(emit=emit), "case", persistence=tracker), events


def save(actions, read):
    return save_and_verify_state(
        actions,
        BUTTON,
        name="unit",
        request=RequestExpectation("/save", "POST"),
        read=read,
        expected=ExpectedState.fields("stored", {"id": "one"}),
        deadline_ms=0,
        claim_id="unit",
        assertion_id="stored",
    )


@pytest.mark.parametrize("reason", ["network_record_cap", "network_byte_cap"])
@pytest.mark.parametrize("stage", ["click", "response", "missing"])
def test_capture_loss_must_not_look_like_a_unique_or_missing_save(monkeypatch, reason, stage):
    def during(engine):
        if stage != "missing":
            engine._net.append(mutation())
        if stage == "click":
            engine._capture_omissions[reason] = 3

    def complete(engine):
        if stage != "click":
            engine._capture_omissions[reason] = 3

    actions, events = setup_save(monkeypatch, during, complete, initial=2)
    read = Mock(return_value=Response(200, [], '{"id":"one"}'))
    with pytest.raises(OracleInconclusive, match="capture"):
        save(actions, read)
    read.assert_not_called()
    assert [kind for kind, _ in events] == ["step.start", "step.end", "oracle", "assertion"]
    oracle, assertion = [event for _, event in events[-2:]]
    assert oracle["observation"]["attempts"] == 0 and not oracle["ok"]
    assert oracle["operation"]["matching_requests"] == int(stage != "missing")
    assert assertion["outcome"] == "inconclusive" and assertion["assertion_id"] == "stored"
    assert "error" in assertion["persistence"]


@pytest.mark.parametrize("stage", ["click", "pending", "after", "clean"])
def test_reviewed_click_checks_capture_until_write_is_bound(monkeypatch, stage):
    def during(engine):
        engine._net.append(mutation(None if stage == "pending" else 201))
        if stage == "click":
            engine._capture_omissions["network_byte_cap"] = 1

    def complete(engine):
        engine._net[-1].status = 201
        engine._capture_omissions["network_record_cap"] += 1

    actions, events = setup_save(monkeypatch, during, complete, initial=7)
    actions.click(BUTTON)
    if stage == "after":
        actions.engine._capture_omissions["network_record_cap"] += 1
    guard = actions._persistence.begin(
        "stored", actions.engine, actions.writer, "case", pending_ms=100
    )
    assert ("capture" in guard.error) == (stage != "clean")
    assert sum(kind == "persistence.write" for kind, _ in events) == int(stage == "clean")


def test_older_loss_and_body_policy_do_not_poison_a_new_action(monkeypatch):
    def during(engine):
        engine._net.append(mutation())
        engine._capture_omissions["request_body_policy"] = 1

    actions, events = setup_save(monkeypatch, during, lambda engine: None, initial=5)
    read = Mock(return_value=Response(200, [], '{"id":"one"}'))
    assert save(actions, read).outcome == "passed"
    read.assert_called_once()
    assert sum(kind == "persistence.write" for kind, _ in events) == 1


@pytest.mark.parametrize("mocked", [False, True])
def test_known_duplicate_or_mock_remains_a_failure_even_if_capture_is_partial(monkeypatch, mocked):
    def during(engine):
        record = mutation()
        record.mocked = mocked
        engine._net.append(record)
        if not mocked:
            engine._net.append(mutation())
        engine._capture_omissions["network_record_cap"] = 1

    actions, _ = setup_save(monkeypatch, during, lambda engine: None)
    with pytest.raises(OracleFailed, match="mocked" if mocked else "more than once"):
        save(actions, lambda: pytest.fail("must not read"))


def test_reset_during_click_cannot_reuse_positions_with_equal_counts(monkeypatch):
    def during(engine):
        engine.reset_taps()
        engine._net.extend([mutation(), mutation()])

    actions, events = setup_save(monkeypatch, during, lambda engine: None)
    with pytest.raises(OracleInconclusive, match="capture"):
        save(actions, lambda: pytest.fail("capture reset must not read"))
    assert not any(kind == "persistence.write" for kind, _ in events)


@pytest.mark.parametrize("broken", [-1, False, "PRIVATE", None])
def test_unusable_capture_counter_never_proves_a_save(monkeypatch, broken):
    actions, events = setup_save(
        monkeypatch, lambda engine: engine._net.append(mutation()), lambda engine: None
    )
    monkeypatch.setattr(actions.engine, "network_limit_hits", lambda: broken)
    with pytest.raises(OracleInconclusive, match="capture"):
        save(actions, lambda: pytest.fail("cannot verify capture"))
    assert "PRIVATE" not in repr(events)


def test_log_slice_keeps_record_identity_and_isolates_the_list():
    engine = PlaywrightCdpEngine()
    engine._net.extend([mutation(), mutation()])
    mark = engine.net_mark()
    current = mutation(None)
    engine._net.append(current)
    tail = engine.network_log_since(mark)
    assert len(tail) == 1 and tail[0] is current
    current.status = 201
    assert tail[0].status == 201
    tail.clear()
    assert engine.net_mark() == mark + 1


def test_confirmed_http_error_remains_a_failure_with_a_full_log(monkeypatch):
    def during(engine):
        engine._net.append(mutation(503))
        engine._capture_omissions["network_record_cap"] = 1

    actions, _ = setup_save(monkeypatch, during, lambda engine: None)
    with pytest.raises(OracleFailed, match="HTTP 503"):
        save(actions, lambda: pytest.fail("must not read"))


@pytest.mark.parametrize(
    "fault",
    ["copy_return", "copy_in_log", "copy_both", "timeout", "move", "renamed", "duplicate", "valid"],
)
def test_pending_click_requires_the_same_request_in_the_same_position(monkeypatch, fault):
    original = mutation(None)
    extra = mutation()
    extra.method = "GET"
    actions, events = setup_save(
        monkeypatch, lambda engine: engine._net.extend([extra, original]), None
    )
    engine = actions.engine
    actions.click(BUTTON)

    def complete(path, *, since, method, predicate, timeout_ms):
        assert (path, since, method, timeout_ms) == ("/save", 1, "POST", 100)
        assert predicate(original) and not predicate(mutation(None))
        original.status = 201
        clone = mutation()
        if fault in ("copy_in_log", "copy_both"):
            engine._net[2] = clone
        elif fault == "move":
            engine._net[1:3] = [original, extra]
        elif fault == "renamed":
            original.url += "/other"
            engine._net.append(clone)
        elif fault == "duplicate":
            engine._net.append(clone)
        else:
            engine._net.append(extra)
        if fault == "timeout":
            return None
        return clone if fault in ("copy_return", "copy_both") else original

    engine.wait_for_response = Mock(side_effect=complete)
    guard = actions._persistence.begin("stored", engine, actions.writer, "case", pending_ms=100)
    engine.wait_for_response.assert_called_once()
    assert bool(guard.error) is (fault != "valid")
    assert sum(kind == "persistence.write" for kind, _ in events) == int(fault == "valid")


@pytest.mark.parametrize(
    "fault", ["copy_return", "copy_in_log", "copy_both", "timeout", "move", "before_begin"]
)
def test_helper_cannot_use_an_equal_replacement_or_late_status(monkeypatch, fault):
    original = mutation(None)
    extra = mutation()
    extra.method = "GET"
    actions, events = setup_save(
        monkeypatch, lambda engine: engine._net.extend([extra, original]), None
    )
    engine = actions.engine

    def complete(*args, **kwargs):
        original.status = 201
        clone = mutation()
        if fault in ("copy_in_log", "copy_both"):
            engine._net[2] = clone
        if fault == "move":
            engine._net[1:3] = [original, extra]
        if fault == "timeout":
            return None
        return clone if fault in ("copy_return", "copy_both") else original

    if fault == "before_begin":
        actions.click(BUTTON)
        engine._net[2] = mutation()
        guard = actions._persistence.begin("stored", engine, actions.writer, "case")
        assert guard.error
    else:
        engine.wait_for_response = Mock(side_effect=complete)
        read = Mock(return_value=Response(200, [], '{"id":"one"}'))
        with pytest.raises(OracleInconclusive):
            save(actions, read)
        read.assert_not_called()
        engine.wait_for_response.assert_called_once()
        oracle, assertion = [event for _, event in events[-2:]]
        assert oracle["observation"]["attempts"] == 0
        assert assertion["outcome"] == "inconclusive" and "error" in assertion["persistence"]
    assert [kind for kind, _ in events].count("step.start") == 1
    assert not any(kind == "persistence.write" for kind, _ in events)


@pytest.mark.parametrize(
    ("field", "value"), [("failure", ""), ("mocked", 0), ("status", 201.0), ("status", "201")]
)
def test_malformed_success_cannot_bind_a_reviewed_save(monkeypatch, field, value):
    original = mutation()
    setattr(original, field, value)
    actions, events = setup_save(monkeypatch, lambda engine: engine._net.append(original), None)
    actions.click(BUTTON)
    guard = actions._persistence.begin("stored", actions.engine, actions.writer, "case")
    assert guard.error
    assert not any(kind == "persistence.write" for kind, _ in events)


@pytest.mark.parametrize("fault", ["copy_both", "copy_return", "appended", "valid"])
def test_helper_without_review_still_checks_response_identity(monkeypatch, fault):
    original = mutation(None)
    actions, events = setup_save(
        monkeypatch,
        lambda engine: engine._net.append(original) if fault != "appended" else None,
        None,
    )
    actions._persistence = None
    engine = actions.engine

    def complete(*args, **kwargs):
        original.status = 201
        clone = mutation()
        if fault == "appended":
            engine._net.append(original)
        if fault == "copy_both":
            engine._net[1] = clone
        return clone if fault.startswith("copy") else original

    engine.wait_for_response = Mock(side_effect=complete)
    read = Mock(return_value=Response(200, [], '{"id":"one"}'))
    if fault.startswith("copy"):
        with pytest.raises(OracleInconclusive, match="capture log"):
            save(actions, read)
        read.assert_not_called()
    else:
        assert save(actions, read).outcome == "passed"
        read.assert_called_once()
    engine.wait_for_response.assert_called_once()
    assert not any(kind == "persistence.write" for kind, _ in events)


def test_same_objects_cannot_change_which_request_belongs_to_click(monkeypatch):
    save_record, other = mutation(), mutation()
    other.method = "GET"
    actions, events = setup_save(
        monkeypatch, lambda engine: engine._net.extend([save_record, other]), None
    )
    actions.click(BUTTON)
    save_record.method, other.method = other.method, save_record.method
    guard = actions._persistence.begin("stored", actions.engine, actions.writer, "case")
    assert guard.error
    assert not any(kind == "persistence.write" for kind, _ in events)
