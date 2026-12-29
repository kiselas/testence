from __future__ import annotations

import json
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any
from unittest.mock import create_autospec

import pytest

import testence.oracle as oracle_module
from testence.api import ApiClient, Response
from testence.engine import NetRecord
from testence.evidence import EvidenceWriter
from testence.oracle import (
    ExpectedState,
    OracleFailed,
    OracleInconclusive,
    RequestExpectation,
    observe_expected_state,
    save_and_verify_state,
    verify_expected_state,
)


def _response(body, status=200, content_type="application/json") -> Response:
    text = body if isinstance(body, str) else json.dumps(body)
    return Response(status, [("content-type", content_type)], text)


def _state(**overrides):
    document = {
        "id": "widget-42",
        "role": "editor",
        "correlation_id": "run-7",
        "revision": 2,
        "state": "saved",
    }
    document.update(overrides)
    return document


def _expected(*, stability_ms=0):
    return ExpectedState(
        "widget 42 is durably saved",
        lambda body: body["state"] == "saved",
        entity_id="widget-42",
        actor_role="editor",
        correlation_id="run-7",
        minimum_revision=2,
        stability_ms=stability_ms,
    )


def test_expected_state_polls_past_optimistic_stale_read():
    responses = iter([_response(_state(revision=1)), _response(_state())])

    observed = observe_expected_state(
        lambda: next(responses), _expected(), deadline_ms=50, poll_ms=1
    )

    assert observed.outcome == "passed"
    assert observed.attempts == 2


@pytest.mark.parametrize(
    "response,reason",
    [
        (_response(""), "empty or non-JSON"),
        (_response("<html>login</html>", content_type="text/html"), "HTML"),
        (_response({"detail": "unauthorized"}, status=401), "HTTP 401"),
        (_response({"detail": "forbidden"}, status=403), "HTTP 403"),
        (_response({"detail": "missing"}, status=404), "HTTP 404"),
        (_response({"detail": "error"}, status=500), "HTTP 500"),
    ],
)
def test_unusable_authoritative_read_is_inconclusive(response, reason):
    observed = observe_expected_state(lambda: response, _expected(), deadline_ms=0)

    assert observed.outcome == "inconclusive"
    assert reason in observed.reason


@pytest.mark.parametrize(
    "actual,reason",
    [
        (_state(id="widget-other"), "wrong entity"),
        (_state(role="viewer"), "wrong role"),
        (_state(correlation_id="old-run"), "wrong correlation"),
        (_state(revision=1), "stale revision"),
    ],
)
def test_wrong_binding_is_a_decisive_failed_oracle(actual, reason):
    observed = observe_expected_state(lambda: _response(actual), _expected(), deadline_ms=0)

    assert observed.outcome == "failed"
    assert reason in observed.reason


@pytest.mark.parametrize(
    "binding,path", [("entity_id", "id"), ("correlation_id", "correlation_id")]
)
def test_boolean_cannot_impersonate_a_numeric_binding(binding, path):
    bindings: dict[str, Any] = {binding: 1}
    expected = ExpectedState("bound entity", lambda body: True, **bindings)
    observed = observe_expected_state(lambda: _response({path: True}), expected, deadline_ms=0)
    assert observed.outcome == "failed"
    assert "binding" in observed.reason


@pytest.mark.parametrize(
    "body",
    [
        '{"state":"draft","state":"saved"}',
        '{"state":"saved","state":"draft"}',
        r'{"state":"draft","st\u0061te":"saved"}',
        '{"state":"saved","audit":[{"private":1,"private":2}]}',
        '{"state":"saved","private":NaN}',
        '{"state":"saved","private":-Infinity}',
        '{"state":"saved","private":1e999}',
    ],
)
def test_ambiguous_evidence_is_inconclusive_before_evaluation(body):
    calls = []
    observed = observe_expected_state(
        lambda: _response(body),
        ExpectedState("saved", lambda value: calls.append(value) is None),
        deadline_ms=0,
    )
    assert observed.outcome == "inconclusive"
    assert observed.actual is None
    assert "JSON" in observed.reason and "private" not in observed.reason
    assert not calls


def test_overflow_cannot_prove_minimum_revision():
    observed = observe_expected_state(
        lambda: _response('{"state":"saved","revision":1e999}'),
        ExpectedState.fields("saved", {"state": "saved"}, minimum_revision=2),
        deadline_ms=0,
    )
    assert observed.outcome == "inconclusive"


def test_ambiguous_read_breaks_a_stability_window(clock):
    clock()
    valid = _response('{"value":2.5,"items":[{"id":1},{"id":2}]}')
    responses = iter([valid, _response('{"value":0,"value":2.5}')])
    observed = observe_expected_state(
        lambda: next(responses, valid),
        ExpectedState.fields("saved", {"value": 2.5}, stability_ms=10),
        deadline_ms=25,
        poll_ms=5,
    )
    assert observed.outcome == "passed"
    assert observed.attempts == 5


def test_boolean_revision_cannot_prove_numeric_freshness():
    expected = ExpectedState("fresh entity", lambda body: True, minimum_revision=1)
    observed = observe_expected_state(
        lambda: _response({"revision": True}), expected, deadline_ms=0
    )
    assert observed.outcome == "failed"
    assert "revision" in observed.reason


def test_binding_strings_remain_exact():
    expected = ExpectedState("bound entity", lambda body: True, entity_id="w1")
    observed = observe_expected_state(lambda: _response({"id": " w1 "}), expected, deadline_ms=0)
    assert observed.outcome == "failed"


class _Clock:
    """Virtual monotonic time for the oracle; a sleep may overshoot like a busy host.

    Stability windows are milliseconds long, and real sleeps overshoot them on hosted
    runners (5 ms took over 20 ms on macOS, 1 ms takes ~15 ms on Windows Python 3.10).
    Virtual time makes each scheduling case explicit instead of host-dependent.
    """

    def __init__(self, overshoot_ms: float = 0) -> None:
        self.now = 0.0
        self.overshoot = overshoot_ms / 1_000

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds + self.overshoot


@pytest.fixture
def clock(monkeypatch):
    def install(overshoot_ms: float = 0) -> _Clock:
        virtual = _Clock(overshoot_ms)
        monkeypatch.setattr(oracle_module, "time", virtual)
        return virtual

    return install


@pytest.mark.parametrize("stability_ms", [0, 10])
def test_success_timing_includes_final_predicate_without_moving_sample(clock, stability_ms):
    virtual = clock()
    sampled = []

    def matches(body):
        sampled.append(virtual.now)
        virtual.now += 0.003
        return body["state"] == "saved"

    observed = observe_expected_state(
        lambda: _response({"state": "saved"}),
        ExpectedState("saved", matches, stability_ms=stability_ms),
        deadline_ms=20,
        poll_ms=5,
    )

    assert observed.outcome == "passed"
    assert observed.attempts == (3 if stability_ms else 1)
    assert observed.elapsed_ms == pytest.approx((sampled[-1] + 0.003) * 1000)
    if stability_ms:
        assert observed.stable_ms == pytest.approx((sampled[-1] - sampled[0]) * 1000)
        assert observed.stable_reads == 3
    else:
        assert observed.stable_reads == observed.stable_ms == 0


@pytest.mark.parametrize("stop", ["rollback", "transport", "broken-predicate"])
def test_stability_metrics_restart_after_a_gap(clock, stop):
    clock()
    reads = 0

    def read():
        nonlocal reads
        reads += 1
        if reads == 2:
            if stop == "transport":
                raise TimeoutError
            if stop == "broken-predicate":
                return _response({"other": True})
            return _response({"saved": False})
        return _response({"saved": True})

    writer = create_autospec(EvidenceWriter, instance=True)
    result = verify_expected_state(
        writer,
        "case",
        "saved",
        read,
        ExpectedState("saved", lambda body: body["saved"], stability_ms=10),
        deadline_ms=30,
        poll_ms=5,
    )
    assert result.attempts == 5
    assert result.stable_reads == 3
    assert result.stable_ms == pytest.approx(10)
    detail = next(
        call.kwargs["observation"]
        for call in writer.emit.call_args_list
        if call.args == ("oracle",)
    )
    assert detail["elapsed_ms"] == 20
    assert detail["stable_reads"] == 3
    assert detail["stable_ms"] == pytest.approx(10)


@pytest.mark.parametrize(("overshoot_ms", "attempts"), [(0, 5), (20, 2)])
def test_state_must_remain_true_through_the_observation_window(clock, overshoot_ms, attempts):
    clock(overshoot_ms)
    responses = iter([_response(_state()), _response(_state(state="rolled-back"))])

    observed = observe_expected_state(
        lambda: next(responses, _response(_state(state="rolled-back"))),
        _expected(stability_ms=15),
        deadline_ms=20,
        poll_ms=5,
    )

    assert observed.outcome == "failed"
    assert observed.attempts == attempts
    assert "predicate" in observed.reason


def test_negative_predicate_is_observed_for_the_whole_window(clock):
    clock()
    expected = ExpectedState(
        "deleted widget stays absent",
        lambda body: all(item["id"] != "widget-42" for item in body),
        stability_ms=10,
    )

    observed = observe_expected_state(
        lambda: _response([{"id": "widget-other"}]),
        expected,
        deadline_ms=20,
        poll_ms=5,
    )

    assert observed.outcome == "passed"
    assert observed.attempts == 3


@pytest.mark.parametrize(("stability_ms", "deadline_ms"), [(30, 5), (20, 20)])
def test_window_the_deadline_cannot_hold_is_refused(stability_ms, deadline_ms):
    with pytest.raises(ValueError, match="must be shorter than deadline_ms"):
        observe_expected_state(
            lambda: _response(_state()),
            _expected(stability_ms=stability_ms),
            deadline_ms=deadline_ms,
        )


@pytest.mark.parametrize(("overshoot_ms", "outcome"), [(0, "passed"), (40, "inconclusive")])
def test_read_delayed_past_the_deadline_cannot_complete_a_window(clock, overshoot_ms, outcome):
    # With a 40 ms overshoot the second read lands 41 ms after the first, past the
    # 35 ms deadline, and must not complete the 30 ms window from there.
    clock(overshoot_ms)
    observed = observe_expected_state(
        lambda: _response(_state()),
        _expected(stability_ms=30),
        deadline_ms=35,
        poll_ms=1,
    )

    assert observed.outcome == outcome
    if outcome == "inconclusive":
        assert "remain stable" in observed.reason


def test_window_needs_a_read_between_its_first_and_last(clock):
    # Reads land at 0, 25 and 50 ms. The 25 ms read alone spans the 10 ms window, but
    # nothing observed the state inside it; the 50 ms read closes it with one that did.
    clock(20)
    observed = observe_expected_state(
        lambda: _response(_state()),
        _expected(stability_ms=10),
        deadline_ms=100,
        poll_ms=5,
    )

    assert observed.outcome == "passed"
    assert observed.attempts == 3


@pytest.mark.parametrize("origin", [0.0, 0.125, 1234567.89, 100000000.0])
def test_last_pause_ends_at_the_window_after_a_middle_sample(clock, origin):
    virtual = clock()
    virtual.now = origin
    reads = []

    def read():
        reads.append((virtual.now - origin) * 1000)
        return _response(_state())

    result = observe_expected_state(read, _expected(stability_ms=180), deadline_ms=300, poll_ms=40)
    assert result.outcome == "passed"
    assert result.attempts == result.stable_reads == 6
    assert reads == pytest.approx([0, 40, 80, 120, 160, 180], abs=0.001)
    assert result.stable_ms >= 180


def test_window_counts_read_time_without_dropping_the_last_read(clock):
    virtual = clock()
    reads = []

    def read():
        reads.append(virtual.now * 1000)
        virtual.now += 0.010
        return _response(_state())

    result = observe_expected_state(read, _expected(stability_ms=75), deadline_ms=120, poll_ms=40)
    assert reads == pytest.approx([0, 50, 85])
    assert result.outcome == "passed"
    assert result.stable_ms == pytest.approx(85)
    assert result.elapsed_ms == pytest.approx(95)


@pytest.mark.parametrize("last", ["rollback", "unavailable", "late"])
def test_closing_read_must_still_match_inside_the_deadline(clock, last):
    virtual = clock()
    reads = []

    def read():
        reads.append(virtual.now * 1000)
        if len(reads) >= 3:
            if last == "rollback":
                return _response(_state(state="rolled-back"))
            if last == "unavailable":
                raise TimeoutError
            virtual.now += 0.025
        return _response(_state())

    result = observe_expected_state(read, _expected(stability_ms=75), deadline_ms=90, poll_ms=40)
    assert reads[:3] == pytest.approx([0, 40, 75])
    assert result.outcome == ("failed" if last == "rollback" else "inconclusive")
    assert result.stable_reads == result.stable_ms == 0


def test_a_mismatch_moves_the_entire_window_to_the_next_match(clock):
    virtual = clock()
    reads = []

    def read():
        reads.append(virtual.now * 1000)
        return _response(_state(revision=1 if len(reads) == 3 else 2))

    result = observe_expected_state(read, _expected(stability_ms=75), deadline_ms=225, poll_ms=40)
    assert reads == pytest.approx([0, 40, 75, 115, 155, 190])
    assert result.outcome == "passed"
    assert result.attempts == 6 and result.stable_reads == 3
    assert result.stable_ms >= 75


def test_point_in_time_state_read_after_the_deadline_still_passes(clock):
    clock(40)
    responses = iter([_response(_state(revision=1)), _response(_state())])

    observed = observe_expected_state(
        lambda: next(responses), _expected(), deadline_ms=5, poll_ms=1
    )

    assert observed.outcome == "passed"
    assert observed.attempts == 2


def test_oracle_loss_during_stability_window_is_inconclusive(clock):
    clock()
    responses = iter(
        [_response(_state()), _response("<html>lost</html>", content_type="text/html")]
    )

    observed = observe_expected_state(
        lambda: next(responses, _response("<html>lost</html>", content_type="text/html")),
        _expected(stability_ms=20),
        deadline_ms=50,
        poll_ms=1,
    )

    assert observed.outcome == "inconclusive"
    assert "HTML" in observed.reason


def test_request_expectation_binds_origin_path_method_correlation_and_graphql_operation():
    expectation = RequestExpectation(
        "/graphql",
        "POST",
        origin="https://app.example",
        correlation_id="run-7",
        graphql_operation="SaveWidget",
    )
    matching = NetRecord(
        "POST",
        "https://app.example/graphql",
        200,
        0.0,
        1.0,
        request_body=json.dumps(
            {
                "operationName": "SaveWidget",
                "variables": {"correlation_id": "run-7"},
            }
        ),
        response_body='{"data":{"saveWidget":{"id":"widget-42"}}}',
    )

    assert expectation.matches(matching)
    assert not expectation.matches(
        NetRecord(
            "POST",
            "https://other.example/graphql",
            200,
            0.0,
            1.0,
            request_body=matching.request_body,
        )
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"path": "api/widgets", "method": "POST"},
        {"path": "/api/widgets?all=1", "method": "POST"},
        {"path": "/api/widgets", "method": "GET"},
        {"path": "/api/widgets", "method": "POST", "origin": "app.example"},
        {"path": "/api/widgets", "method": "POST", "correlation_id": ""},
    ],
)
def test_request_expectation_rejects_ambiguous_identity(kwargs):
    with pytest.raises(ValueError):
        RequestExpectation(**kwargs)


def test_verify_expected_state_emits_typed_inconclusive_assertion():
    writer = create_autospec(EvidenceWriter, instance=True)

    with pytest.raises(OracleInconclusive, match="inconclusive"):
        verify_expected_state(
            writer,
            "case",
            "persisted widget",
            lambda: _response("<html>login</html>", content_type="text/html"),
            _expected(),
            deadline_ms=0,
            assertion_id="assert.widget.persisted",
            claim_id="widget.persisted",
        )

    assertion = next(
        call.kwargs for call in writer.emit.call_args_list if call.args == ("assertion",)
    )
    assert assertion["outcome"] == "inconclusive"
    assert assertion["assertion_id"] == "assert.widget.persisted"


def test_broken_expected_predicate_is_inconclusive_not_a_product_violation():
    expected = ExpectedState("broken predicate", lambda _body: bool(1 / 0))

    observed = observe_expected_state(
        lambda: _response({"state": "saved"}), expected, deadline_ms=0
    )

    assert observed.outcome == "inconclusive"
    assert "ZeroDivisionError" in observed.reason


@dataclass
class EngineProbe:
    records: list[NetRecord]

    def net_mark(self):
        return 0

    def wait_for_response(self, _path, *, method, since, timeout_ms, predicate):
        return next(
            (record for record in self.records[since:] if record.status and predicate(record)),
            None,
        )

    def network_log(self):
        return self.records


class ActionsProbe:
    def __init__(self, records):
        self.engine = EngineProbe(records)
        self.writer = create_autospec(EvidenceWriter, instance=True)
        self.test_id = "case"
        self.clicks = 0

    def click(self, _target, *, intent):
        assert intent == "save widget"
        self.clicks += 1


def _mutation(correlation="run-7"):
    return NetRecord(
        "POST",
        "https://app.example/api/widgets",
        201,
        0.0,
        1.0,
        request_body=json.dumps({"correlation_id": correlation}),
        response_body='{"id":"widget-42"}',
    )


@pytest.mark.parametrize(
    "binding,valid,ambiguous",
    [
        (
            {"graphql_operation": "Save"},
            '{"operationName":"Save"}',
            r'{"operationName":"Preview","operation\u004eame":"Save"}',
        ),
        (
            {"graphql_operation": "Save"},
            '{"operationName":"Save"}',
            '{"operationName":"Save","operationName":"Preview"}',
        ),
        (
            {"correlation_id": "run-7"},
            '{"id":"run-7"}',
            '{"data":[{"id":"run-7","id":"other"}]}',
        ),
        (
            {"correlation_id": "run-7"},
            '{"id":"run-7"}',
            '{"id":"run-7","revision":Infinity}',
        ),
    ],
)
@pytest.mark.parametrize("with_valid", [False, True])
def test_ambiguous_candidate_cannot_prove_or_hide_a_save(binding, valid, ambiguous, with_valid):
    request = RequestExpectation("/api/widgets", "POST", **binding)
    good, bad = _mutation(), _mutation()
    good.request_body, bad.request_body = valid, ambiguous
    actions = ActionsProbe([good, bad] if with_valid else [bad])
    reads = []

    def read():
        reads.append(True)
        return _response(_state())

    with pytest.raises(OracleInconclusive, match="ambiguous"):
        save_and_verify_state(
            actions,
            SimpleNamespace(),
            name="widget",
            request=request,
            read=read,
            expected=_expected(),
            deadline_ms=0,
            claim_id="widget",
            assertion_id="persisted",
        )

    assert not request.matches(bad)
    assert actions.clicks == 1 and not reads
    oracle, assertion = [call.kwargs for call in actions.writer.emit.call_args_list]
    assert oracle["operation"]["matching_requests"] == int(with_valid)
    assert oracle["operation"]["ambiguous_requests"] == 1
    assert oracle["observation"]["attempts"] == 0
    assert assertion["outcome"] == "inconclusive" and assertion["assertion_id"] == "persisted"


@pytest.mark.parametrize("logged", [False, True])
def test_completed_response_must_agree_with_the_post_click_log(logged):
    actions = ActionsProbe([_mutation()])
    different = _mutation()
    different.response_body = '{"id":"other"}'
    actions.engine.network_log = lambda: [different] if logged else []

    with pytest.raises(OracleInconclusive, match="capture log"):
        save_and_verify_state(
            actions,
            SimpleNamespace(),
            name="widget",
            request=RequestExpectation("/api/widgets", "POST"),
            read=lambda: pytest.fail("unbound mutation must not read state"),
            expected=_expected(),
            deadline_ms=0,
        )
    assert actions.clicks == 1


def test_binding_checks_respect_route_and_graphql_scope_before_correlation():
    request = RequestExpectation(
        "/graphql", "POST", graphql_operation="Save", correlation_id="run-7"
    )
    record = _mutation()
    record.url = "https://app.example/graphql?cid=run-7"
    record.request_body = '{"operationName":"Preview"}'
    assert not request.matches(record)
    record.request_body = '{"operationName":"Save"}'
    assert request.matches(record)
    record.url = "https://app.example/graphql"
    assert not request.matches(record)


def test_save_respects_an_overridden_request_filter():
    class OnlyDeletes(RequestExpectation):
        def matches(self, record):
            return record.request_body == "delete"

    actions = ActionsProbe([_mutation()])
    with pytest.raises(OracleFailed, match="expected_state"):
        save_and_verify_state(
            actions,
            SimpleNamespace(),
            name="widget",
            request=OnlyDeletes("/api/widgets", "POST"),
            read=lambda: pytest.fail("unrelated operation must not read state"),
            expected=_expected(),
            deadline_ms=0,
        )
    assert actions.clicks == 1


def test_correlation_from_response_must_be_unambiguous():
    request = RequestExpectation("/api/widgets", "POST", correlation_id="run-7")
    record = _mutation("other")
    record.response_body = '{"id":"other","id":"run-7"}'
    assert not request.matches(record)
    record.response_body = '{"id":"run-7"}'
    assert request.matches(record)
    record.response_body = None
    record.request_body = "run-7"
    assert request.matches(record)


def test_matching_route_only_needs_no_json_and_still_runs_custom_predicate(monkeypatch):
    record = _mutation()
    calls = []

    def predicate(actual):
        calls.append(actual)
        return False

    def unexpected(*args, **kwargs):
        pytest.fail("matching a route must not parse a body")

    request = RequestExpectation("/api/widgets", "POST", predicate=predicate)
    monkeypatch.setattr(oracle_module, "decode_evidence", unexpected)
    monkeypatch.setattr(json, "loads", unexpected)
    assert not request.matches(record)
    assert calls == [record]


@pytest.mark.parametrize(
    "body",
    [
        '{"id":"other","id":"widget-42"}',
        '{"id":"widget-42","meta":{"revision":1e999}}',
    ],
)
def test_ambiguous_creation_cannot_choose_its_own_oracle_target(body):
    mutation = _mutation()
    mutation.response_body = body
    actions = ActionsProbe([mutation])
    reads = []
    bindings = []

    def read(created):
        reads.append(created["id"])
        return _response(_state())

    def expected(created):
        bindings.append(created["id"])
        return ExpectedState.fields("widget saved", {"state": "saved"}, entity_id=created["id"])

    with pytest.raises(OracleInconclusive, match="JSON"):
        save_and_verify_state(
            actions,
            SimpleNamespace(),
            name="widget",
            request=RequestExpectation("/api/widgets", "POST"),
            read=read,
            expected=expected,
            deadline_ms=0,
            claim_id="widget",
            assertion_id="persisted",
        )

    assert actions.clicks == 1
    assert not bindings and not reads
    assert [call.args[0] for call in actions.writer.emit.call_args_list] == ["oracle", "assertion"]
    oracle, assertion = [call.kwargs for call in actions.writer.emit.call_args_list]
    assert not oracle["ok"] and oracle["observation"]["attempts"] == 0
    assert assertion["claim_id"] == "widget" and assertion["assertion_id"] == "persisted"
    assert assertion["oracle_kind"] == "api" and assertion["outcome"] == "inconclusive"


def test_save_and_verify_state_executes_mutation_once_then_polls_read():
    actions = ActionsProbe([_mutation()])

    observed = save_and_verify_state(
        actions,
        SimpleNamespace(),
        name="widget",
        request=RequestExpectation(
            "/api/widgets", "POST", origin="https://app.example", correlation_id="run-7"
        ),
        read=lambda: _response(_state()),
        expected=_expected(),
        deadline_ms=0,
    )

    assert actions.clicks == 1
    assert observed.outcome == "passed"


@pytest.mark.parametrize(
    ("stability_ms", "deadline_ms", "poll_ms", "message"),
    [
        (500, 500, 100, "must be shorter than deadline_ms"),
        (True, 500, 100, "stability_ms must be a finite number"),
        (float("nan"), 500, 100, "stability_ms must be a finite number"),
        (float("inf"), 500, 100, "stability_ms must be a finite number"),
        (0, -1, 100, "deadline_ms must be non-negative"),
        (0, 100, 0, "poll_ms must be positive"),
    ],
)
def test_save_and_verify_refuses_an_unprovable_window_before_the_mutation(
    stability_ms, deadline_ms, poll_ms, message
):
    actions = ActionsProbe([_mutation()])

    with pytest.raises(ValueError, match=message):
        save_and_verify_state(
            actions,
            SimpleNamespace(),
            name="widget",
            request=RequestExpectation("/api/widgets", "POST", origin="https://app.example"),
            read=lambda: _response(_state()),
            expected=_expected(stability_ms=stability_ms),
            deadline_ms=deadline_ms,
            poll_ms=poll_ms,
        )

    assert actions.clicks == 0


def test_duplicate_mutation_is_a_failed_oracle_and_is_not_retried():
    actions = ActionsProbe([_mutation(), _mutation()])
    reads = 0

    def read():
        nonlocal reads
        reads += 1
        return _response(_state())

    with pytest.raises(OracleFailed, match="expected_state"):
        save_and_verify_state(
            actions,
            SimpleNamespace(),
            name="widget",
            request=RequestExpectation("/api/widgets", "POST", correlation_id="run-7"),
            read=read,
            expected=_expected(),
            deadline_ms=0,
        )

    assert actions.clicks == 1
    assert reads == 0


def test_aborted_mutation_is_inconclusive_and_does_not_poll_state():
    mutation = _mutation()
    mutation.status = None
    mutation.response_body = None
    mutation.failure = "net::ERR_ABORTED"
    actions = ActionsProbe([mutation])
    reads = 0

    def read():
        nonlocal reads
        reads += 1
        return _response(_state())

    with pytest.raises(OracleInconclusive, match="no completed response"):
        save_and_verify_state(
            actions,
            SimpleNamespace(),
            name="widget",
            request=RequestExpectation("/api/widgets", "POST", correlation_id="run-7"),
            read=read,
            expected=_expected(),
            deadline_ms=0,
        )

    assert actions.clicks == 1
    assert reads == 0


def test_missing_mutation_is_a_failed_oracle_and_does_not_poll_state():
    actions = ActionsProbe([])
    reads = 0

    def read():
        nonlocal reads
        reads += 1
        return _response(_state())

    with pytest.raises(OracleFailed, match="expected_state"):
        save_and_verify_state(
            actions,
            SimpleNamespace(),
            name="widget",
            request=RequestExpectation("/api/widgets", "POST", correlation_id="run-7"),
            read=read,
            expected=_expected(),
            deadline_ms=0,
        )

    assert actions.clicks == 1
    assert reads == 0


def test_api_fresh_read_sets_cache_bypass_headers(monkeypatch):
    captured: dict[str, Any] = {}

    def fake_http(method, url, **kwargs):
        captured.update(method=method, url=url, **kwargs)
        return _response({"id": "widget-42"})

    monkeypatch.setattr("testence.api.http_json", fake_http)

    ApiClient("https://app.example").get_fresh(
        "/api/widgets/widget-42", headers={"Cache-Control": "max-age=3600"}
    )

    assert captured["headers"]["Cache-Control"] == "no-cache"
    assert captured["headers"]["Pragma"] == "no-cache"
