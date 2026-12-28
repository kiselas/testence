"""Network identity is based on complete, unambiguous JSON in the declared field."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from testence import oracle
from testence.api import Response, http_json
from testence.dsl.steps import Actions
from testence.engine import NetRecord
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.engine.ws_match import WsMatch
from testence.oracle import ExpectedState, OracleInconclusive, RequestExpectation

URL = "https://app.test/graphql"
VALID = '{"operationName":"Save","variables":{"id":"run-7"}}'
AMBIGUOUS = [
    '{"id":"old","id":"run-7"}',
    r'{"id":"old","\u0069d":"run-7"}',
    '{"id":"run-7","data":[{"x":0,"x":1}]}',
    '{"id":"run-7","x":NaN}',
    '{"id":"run-7","x":Infinity}',
    '{"id":"run-7","x":-Infinity}',
    '{"id":"run-7","x":1e999}',
    '{"id":"run-7"} trailing',
]


def post(body=VALID, reply='{"id":"run-7"}'):
    return NetRecord("POST", URL, 201, 0, 1, request_body=body, response_body=reply)


def wanted(path="variables.id", predicate=None):
    return RequestExpectation(
        "/graphql",
        "POST",
        origin="https://app.test",
        graphql_operation="Save",
        correlation_id="run-7",
        correlation_path=path,
        predicate=predicate,
    )


@pytest.mark.parametrize("body", AMBIGUOUS)
def test_ambiguous_network_data_cannot_supply_an_identity(body):
    record = post(body, body)
    assert record.json_body() is None
    assert Response(200, [], body).json is None
    matcher = RequestExpectation("/graphql", "POST", correlation_id="run-7")
    assert not matcher.matches(record)
    assert not matcher.matches(post(None, body))
    assert not matcher.matches(post(body))
    assert not WsMatch(fields={"id": "run-7"}).matches({"url": URL, "payload": body})


@pytest.mark.parametrize("body", AMBIGUOUS)
@pytest.mark.parametrize("absent", [False, True])
def test_bad_fresh_json_never_passes_a_positive_or_absence_claim(body, absent):
    state = (
        ExpectedState.absent("gone") if absent else ExpectedState.fields("stored", {"id": "run-7"})
    )
    observation = oracle.observe_expected_state(
        lambda: Response(200, [], body), state, deadline_ms=0
    )
    assert observation.outcome == "inconclusive"
    assert "run-7" not in observation.reason


@pytest.mark.parametrize(
    "body",
    [
        '{"operationName":"Other","operationName":"Save","variables":{"id":"run-7"}}',
        '{"operationName":"Save","variables":{"id":"other","id":"run-7"}}',
        '{"operationName":"Save","variables":{"id":"other","note":"run-7"}}',
        '{"operationName":"Save","variables":{"ID":"run-7"}}',
        '{"operationName":"Other","variables":{"id":"run-7"}}',
        '{"operationName":"Save","variables":[{"id":"run-7"}]}',
        '{"operationName":"Save","variables":{"id":["run-7"]}}',
        '{"operationName":"Save","variables":{"id":null}}',
        None,
    ],
)
def test_graphql_query_response_or_nearby_field_cannot_replace_the_declared_value(body):
    check = Mock(return_value=True)
    spec = wanted(predicate=check)
    record = replace(post(body), url=URL + "?trace=run-7")
    assert not spec.matches(record)
    assert not spec._for_wait()(record)
    check.assert_not_called()


@pytest.mark.parametrize("path", ["variables.id", "/variables/id"])
def test_only_the_requested_graphql_operation_and_origin_match(path):
    check = Mock(return_value=True)
    spec = wanted(path, check)
    good = post()
    assert spec.matches(good)
    for row in [
        replace(good, method="PATCH"),
        replace(good, url=URL + "/more"),
        replace(good, url="https://app.test:0/graphql"),
        replace(good, url="https://other.test/graphql"),
    ]:
        assert not spec.matches(row)
    check.assert_called_once_with(good)


def test_pointer_selects_the_exact_array_item_and_escaped_key():
    spec = wanted("/variables/a~1b~0c/1/id")
    body = '{"operationName":"Save","variables":{"a/b~c":[{"id":"other"},{"id":"run-7"}]}}'
    assert spec.matches(post(body))
    assert not wanted("/variables/a~1b~0c/0/id").matches(post(body))
    assert not wanted("/variables/a~1b~0c/01/id").matches(post(body))


@pytest.mark.parametrize(
    "value,marker",
    [("true", "True"), ("false", "False"), ("null", "None"), ("7", "7"), ("1.5", "1.5")],
)
def test_implicit_correlation_is_string_typed(value, marker):
    check = RequestExpectation("/graphql", "POST", correlation_id=marker)
    assert not check.matches(post('{"tag":' + value + "}", None))
    assert check.matches(post('{"tag":"' + marker + '"}', None))


@pytest.mark.parametrize("query", ["?tag=old&tag=run-7", "?tag=&tag=run-7", "?tag=run-7&tag=run-7"])
def test_repeated_query_key_cannot_supply_correlation(query):
    check = RequestExpectation("/graphql", "POST", correlation_id="run-7")
    assert not check.matches(replace(post(None, None), url=URL + query))
    assert check.matches(replace(post(None, None), url=URL + "?tag=run-7"))


@pytest.mark.parametrize(
    "patch",
    [
        {"correlation_id": 7},
        {"correlation_id": " "},
        {"graphql_operation": True},
        {"graphql_operation": " "},
        {"correlation_path": "id"},
        {"correlation_path": "", "correlation_id": "x"},
        {"correlation_path": "/variables/bad~2escape", "correlation_id": "x"},
        {"correlation_path": "/variables/~~01", "correlation_id": "x"},
    ],
)
def test_invalid_filters_fail_before_the_action(patch):
    with pytest.raises(ValueError):
        RequestExpectation("/graphql", "POST", **patch)


def test_one_wait_reuses_only_an_unchanged_request_parse(monkeypatch):
    decode = Mock(wraps=oracle._request_json)
    monkeypatch.setattr(oracle, "_request_json", decode)
    check = Mock(side_effect=[False, True, True, True])
    spec = wanted(predicate=check)
    same_wait = spec._for_wait()
    record = post()
    assert not same_wait(record)
    assert same_wait(record)
    assert decode.call_args_list == [call(VALID)]
    record.request_body = VALID.replace("run-7", "other")
    assert not same_wait(record)
    record.request_body = VALID
    assert same_wait(record)
    assert spec._for_wait()(record)
    assert decode.call_count == 4 and check.call_count == 4


def test_response_fallback_is_live_and_public_reads_are_independent():
    check = RequestExpectation("/graphql", "POST", correlation_id="run-7")._for_wait()
    entry = post("{}", None)
    assert not check(entry)
    entry.response_body = '{"id":"run-7"}'
    assert check(entry)
    entry.json_body().clear()
    assert check(entry)
    entry.response_body = '{"id":"other"}'
    assert not check(entry)
    fresh = Response(200, [], VALID)
    fresh.json["variables"].clear()
    assert fresh.json["variables"]["id"] == "run-7"


def test_invalid_utf8_cannot_turn_into_a_matching_replacement_character():
    pool = Mock()
    pool.send.return_value = (200, [], b'{"value":"\xff"}')
    response = http_json("GET", URL, pool=pool)
    assert "\ufffd" in response.body
    assert response.json is None
    assert Response(200, [], '{"value":"\ufffd"}').json == {"value": "\ufffd"}
    pool.send.assert_called_once()


def test_action_block_skips_foreign_operation_and_matches_the_right_record(monkeypatch):
    engine = PlaywrightCdpEngine(capture_network_bodies=True)
    page = Mock()
    monkeypatch.setattr(engine, "_page", page)
    correct = post()
    wrong = post(VALID.replace("run-7", "other"))
    with Actions(engine, Mock(), "case").expect_request(wanted()) as sent:
        engine._net.extend([wrong, correct])
    assert sent.response is correct
    page.wait_for_timeout.assert_not_called()


@pytest.mark.parametrize("reply", AMBIGUOUS)
def test_ambiguous_mutation_response_cannot_choose_the_fresh_read(monkeypatch, reply):
    engine = PlaywrightCdpEngine(capture_network_bodies=True)
    monkeypatch.setattr(engine, "_page", Mock())
    owner = SimpleNamespace(
        engine=engine,
        test_id="case",
        writer=Mock(),
        click=Mock(side_effect=lambda *args, **kwargs: engine._net.append(post(VALID, reply))),
    )
    read = Mock(side_effect=AssertionError)
    with pytest.raises(OracleInconclusive, match="non-JSON"):
        oracle.save_and_verify_state(
            owner,
            object(),
            name="widget",
            request=wanted(),
            expected=ExpectedState.fields("stored", {"id": "run-7"}),
            read=read,
            deadline_ms=0,
        )
    owner.click.assert_called_once()
    read.assert_not_called()
    assert (
        owner.writer.emit.call_args_list[0].kwargs["operation"]["correlation_source"]
        == "request_field"
    )


def test_request_field_cannot_replace_the_fresh_read(monkeypatch):
    engine = PlaywrightCdpEngine(capture_network_bodies=True)
    monkeypatch.setattr(engine, "_page", Mock())
    owner = SimpleNamespace(
        engine=engine,
        test_id="case",
        writer=Mock(),
        click=Mock(side_effect=lambda *args, **kwargs: engine._net.append(post())),
    )
    read = Mock(return_value=Response(200, [], '{"id":"other","id":"run-7"}'))
    with pytest.raises(OracleInconclusive, match="non-JSON"):
        oracle.save_and_verify_state(
            owner,
            object(),
            name="widget",
            request=wanted(),
            expected=ExpectedState.fields("stored", {"id": "run-7"}),
            read=read,
            deadline_ms=0,
            assertion_id="a.saved",
            claim_id="c.saved",
        )
    owner.click.assert_called_once()
    read.assert_called_once()
    event = owner.writer.emit.call_args_list[-1]
    assert event.kwargs["outcome"] == "inconclusive"
    assert (event.kwargs["assertion_id"], event.kwargs["claim_id"]) == ("a.saved", "c.saved")
