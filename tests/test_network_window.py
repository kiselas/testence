"""Keep a single truthful wait and refuse absence or uniqueness after record loss."""

from collections.abc import Callable
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from testence import oracle, pytest_plugin
from testence.api import Response
from testence.dsl.steps import Actions
from testence.engine import NetRecord, NetworkCaptureError, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.oracle import (
    ExpectedState,
    OracleFailed,
    OracleInconclusive,
    RequestExpectation,
    save_and_verify,
    save_and_verify_state,
)
from testence.oracle_suggest import suggest
from testence.persistence import PersistenceTracker, Rule
from testence.timing_browser import BrowserReads
from testence.timing_waits import summarize_operations

PATH = "/api/widgets"
BASE = "https://app.test"
URL = BASE + PATH


class Request:
    method = "POST"
    url = URL
    headers = {"content-type": "application/json", "content-length": "2"}
    post_data = "{}"


def tapped(**options):
    handlers: dict[str, Callable[..., None]] = {}
    engine = PlaywrightCdpEngine(**options)
    page = Mock(
        spec_set=["on", "wait_for_timeout"],
        on=handlers.__setitem__,
        wait_for_timeout=Mock(side_effect=AssertionError),
    )
    engine._page = page
    engine._attach_taps(page)
    return engine, handlers


def post(**overrides):
    data = dict(
        method="POST",
        url=URL,
        status=201,
        started_ms=1,
        duration_ms=2,
        request_body='{"tag":"local"}',
        response_body='{"id":7}',
    )
    return NetRecord(**{**data, **overrides})


def actions(engine, click):
    return SimpleNamespace(
        engine=engine, test_id="case", writer=Mock(), click=Mock(side_effect=click)
    )


def save(owner, read):
    return save_and_verify_state(
        owner,
        object(),
        name="widget",
        request=RequestExpectation(PATH, "POST"),
        expected=ExpectedState.fields("stored", {"saved": True}, entity_id=7),
        read=read,
        deadline_ms=0,
        assertion_id="a.saved",
        claim_id="c.saved",
    )


def test_aborted_response_records_one_failure_with_real_time(monkeypatch):
    engine, _ = tapped()
    record = post(status=None, failure="aborted")
    engine._net.append(record)
    now = [1.0]
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: now[0]))

    def matches(_):
        now[0] += 0.025
        return True

    assert engine.wait_for_response(PATH, predicate=matches) is None
    (wait,) = engine.wait_ledger()
    assert wait["ok"] is False and wait["ms"] == 25 and "aborted" in wait["detail"]
    assert summarize_operations([wait])["wait_for_response"]["outcomes"] == {
        "failed": {"n": 1, "ms": 25}
    }


def test_expired_response_budget_is_a_single_unsuccessful_wait(monkeypatch):
    engine, _ = tapped()
    now = [1.0]
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: now[0]))

    def expire(delay):
        assert 0 < delay <= 10
        now[0] += 0.012

    engine._page.wait_for_timeout = expire
    assert engine.wait_for_response(PATH, timeout_ms=10) is None
    (wait,) = engine.wait_ledger()
    assert wait["ms"] == 12 and wait["ok"] is False


def test_revisit_pending_body_but_skip_irrelevant_prefix():
    engine, _ = tapped()
    visits = []

    class PathProbe(str):
        def __contains__(self, value):
            visits.append(value)
            return super().__contains__(value)

    engine._net.extend(post(url=PathProbe(BASE + "/other")) for _ in range(100))
    pending = post(status=None, response_body=None)
    engine._net.append(pending)
    polls = []

    def arrive(delay):
        polls.append(delay)
        if len(polls) == 1:
            engine._net.append(post(method="GET"))
        else:
            pending.response_body = '{"token":"ready"}'
            pending.status = 201

    engine._page.wait_for_timeout = arrive
    expectation = RequestExpectation(PATH, "POST", correlation_id="ready")
    assert engine.wait_for_response(PATH, method="POST", predicate=expectation.matches) is pending
    assert len(visits) == 100 and polls == [10, 10]


def test_empty_suffix_still_observes_new_arrivals_and_honors_the_mark():
    engine, _ = tapped()
    engine._net.append(post())
    mark = engine.net_mark()
    target = post()
    engine._page.wait_for_timeout = lambda _: engine._net.append(target)
    assert engine.wait_for_response(PATH, since=mark) is target


@pytest.mark.parametrize("cap", ["record", "bytes"])
@pytest.mark.parametrize("method", ["wait_for_request", "wait_for_response"])
def test_a_dropped_request_cannot_prove_absence(monkeypatch, cap, method):
    engine, handlers = tapped()
    monkeypatch.setattr(
        playwright_cdp, "_TAP_RECORD_CAP" if cap == "record" else "_TAP_BYTE_CAP", 0
    )
    handlers["request"](Request())
    assert not engine.network_log() and engine.network_incomplete_since(0)
    with pytest.raises(NetworkCaptureError, match="lost requests"):
        getattr(engine, method)(PATH, since=0)
    engine._page.wait_for_timeout.assert_not_called()
    assert engine.wait_ledger()[-1]["ok"] is False
    engine.reset_taps()
    assert not engine.network_incomplete_since(0)


def test_losing_only_body_bytes_does_not_hide_the_request(monkeypatch):
    engine, handlers = tapped(capture_network_bodies=True)
    monkeypatch.setattr(playwright_cdp, "_TAP_BYTE_CAP", len(URL) + 4)
    handlers["request"](Request())
    assert engine.network_limit_hits() == 1 and not engine.network_incomplete_since(0)
    assert engine.wait_for_request(PATH, method="POST")
    assert engine.network_log()[0].request_body is None


def test_later_window_excludes_a_drop_only_after_the_position_advances(monkeypatch):
    engine, handlers = tapped()
    monkeypatch.setattr(playwright_cdp, "_TAP_BYTE_CAP", len(URL) + 4)
    large = Request()
    large.url = URL + "/large"
    handlers["request"](large)
    assert engine.network_incomplete_since(engine.net_mark())
    handlers["request"](Request())
    assert engine.network_incomplete_since(0)
    assert not engine.network_incomplete_since(engine.net_mark())


@pytest.mark.parametrize("kept", [0, 1])
def test_save_cannot_claim_no_mutation_or_unique_mutation_after_a_drop(monkeypatch, kept):
    engine, handlers = tapped(capture_network_bodies=True)
    monkeypatch.setattr(playwright_cdp, "_TAP_RECORD_CAP", kept)

    def click(*args, **kwargs):
        if kept:
            engine._net.append(post())
        handlers["request"](Request())

    owner = actions(engine, click)
    read = Mock(side_effect=AssertionError)
    with pytest.raises(OracleInconclusive, match="incomplete network capture"):
        save(owner, read)
    owner.click.assert_called_once()
    read.assert_not_called()
    oracle, assertion = owner.writer.emit.call_args_list
    assert oracle.kwargs["operation"]["capture_incomplete"] is True
    assert oracle.kwargs["observation"]["outcome"] == "inconclusive"
    assert assertion.kwargs["outcome"] == "inconclusive"
    assert (
        assertion.kwargs["assertion_id"] == "a.saved" and assertion.kwargs["claim_id"] == "c.saved"
    )


@pytest.mark.parametrize("when", ["before", "during", "raised"])
def test_reviewed_persistence_does_not_issue_a_write_link_after_loss(when):
    engine, _ = tapped()
    record = post(status=None)
    engine._net.append(record)
    tracker = PersistenceTracker(
        {"save": Rule("visible", "button", "POST", PATH, PATH + "/7", "digest")}, BASE
    )
    tracker.clicked("s1", "button", 0, 1, engine=engine)
    writer = Mock()

    def finish(*args, **kwargs):
        if when == "raised":
            raise NetworkCaptureError("lost")
        record.status = 201
        engine._last_network_drop = 1
        return record

    if when == "before":
        engine._last_network_drop = 1
    engine.wait_for_response = finish
    guard = tracker.begin("save", engine, writer, "case", pending_ms=100)
    assert guard is not None
    assert "incomplete network capture" in guard.error
    writer.emit.assert_not_called()


@pytest.mark.parametrize("case", ["missing", "other", "contradiction", "mocked"])
def test_an_adapter_cannot_substitute_a_different_response(case):
    actual = post()
    returned = post(url=BASE + "/wrong") if case == "other" else post()
    if case == "contradiction":
        returned.failure = "aborted"
    if case == "mocked":
        returned.mocked = True
    engine = SimpleNamespace(
        net_mark=lambda: 0,
        network_log=lambda: [] if case == "missing" else [actual],
        wait_for_response=lambda *args, **kwargs: returned,
    )
    owner = actions(engine, lambda *args, **kwargs: None)
    read = Mock(side_effect=AssertionError)
    with pytest.raises(OracleFailed if case == "mocked" else OracleInconclusive):
        save(owner, read)
    owner.click.assert_called_once()
    read.assert_not_called()


def test_save_parses_response_once_and_still_reads_fresh_state(monkeypatch):
    engine, _ = tapped(capture_network_bodies=True)
    record = post()
    decode = Mock(wraps=oracle.decode_evidence)
    monkeypatch.setattr(oracle, "decode_evidence", decode)
    record.json_body = Mock(side_effect=AssertionError)
    owner = actions(engine, lambda *args, **kwargs: engine._net.append(record))
    read = Mock(
        return_value=Response(200, [("content-type", "application/json")], '{"id":7,"saved":true}')
    )
    assert save(owner, read).outcome == "passed"
    owner.click.assert_called_once()
    decode.assert_called_once_with(record.response_body)
    record.json_body.assert_not_called()
    read.assert_called_once()


@pytest.mark.parametrize(
    "options", [{}, {"correlation_id": "local"}, {"graphql_operation": "Save"}]
)
def test_skip_response_json_when_the_request_already_matches(options):
    record = post(request_body='{"operationName":"Save","tag":"local"}')
    record.json_body = Mock(side_effect=AssertionError)
    assert RequestExpectation(PATH, "POST", **options).matches(record)
    record.json_body.assert_not_called()


@pytest.mark.parametrize("status", [None, 500])
def test_same_old_views_cannot_rescue_an_unfinished_or_rejected_legacy_save(status):
    engine, _ = tapped()
    response = post(status=status, failure="aborted" if status is None else None)
    owner = actions(engine, lambda *args, **kwargs: engine._net.append(response))
    view = Mock(return_value={"name": "same"})
    with pytest.raises(
        OracleInconclusive if status is None else AssertionError,
        match="no completed response|HTTP 500",
    ):
        save_and_verify(
            owner, object(), name="widget", ui_view=view, api_view=view, expect_request=PATH
        )
    owner.click.assert_called_once()
    view.assert_not_called()


def test_timeout_diagnosis_keeps_the_graphql_operation_and_never_repolls():
    engine, _ = tapped(capture_network_bodies=True)
    engine.wait_for_response = Mock(return_value=None)
    engine.wait_for_request = Mock(side_effect=AssertionError)
    owner = Actions(engine, Mock(), "case")
    expectation = RequestExpectation(PATH, "POST", graphql_operation="Save")
    with pytest.raises(AssertionError, match="no request matching"):
        with owner.expect_request(expectation):
            engine._net.append(post(request_body='{"operationName":"Preview"}'))
    engine.wait_for_request.assert_not_called()


@pytest.mark.parametrize("kept", [0, 1])
def test_incomplete_capture_reaches_the_digest_but_never_yields_an_oracle(monkeypatch, kept):
    engine, _ = tapped()
    if kept:
        engine._net.append(post())
    engine._last_network_drop = kept
    writer = Mock()
    item = Mock(spec_set=["stash"], stash={pytest_plugin._ENGINE_KEY: engine})
    monkeypatch.setattr(pytest_plugin, "_test_id", lambda _: "case")
    pytest_plugin._record_net(item, Mock(spec_set=["writer"], writer=writer))
    writer.emit.assert_called_once()
    event = {"kind": "net", **writer.emit.call_args.kwargs}
    assert event["capture_incomplete"] is True and len(event["mutations"]) == kept
    result = suggest([event])
    assert not result["candidates"] and "incomplete request capture" in result["warnings"][0]
    counts = BrowserReads()
    counts.observe(event)
    assert counts.invalid == counts.digests == 1
