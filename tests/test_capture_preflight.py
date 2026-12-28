"""An impossible proof must fail before the action or any response wait."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from testence.dsl.steps import Actions
from testence.engine import NetRecord
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.oracle import ExpectedState, RequestExpectation, save_and_verify_state

PATH = "/api/widgets"
URL = "https://app.test" + PATH
BLOCKED = [
    ({}, "network_bodies"),
    ({"capture_network_bodies": True, "body_cap_bytes": 0}, "body_cap_bytes"),
    ({"capture_network_bodies": True, "admitted_body_content_types": ()}, "body_content_types"),
    ({"capture_network_bodies": True, "admitted_body_content_types": (" ",)}, "body_content_types"),
]
STRICT = [
    RequestExpectation(PATH, "POST", graphql_operation="SensitiveOperation"),
    RequestExpectation(PATH, "POST", correlation_id="private", correlation_path="secret.marker"),
]


@pytest.mark.parametrize("options,setting", BLOCKED)
@pytest.mark.parametrize("request_filter", STRICT)
def test_no_entry_to_action_block_when_request_json_is_unavailable(
    monkeypatch, options, setting, request_filter
):
    engine = PlaywrightCdpEngine(**options)
    mark, wait, action, writer = Mock(), Mock(), Mock(), Mock()
    monkeypatch.setattr(engine, "net_mark", mark)
    monkeypatch.setattr(engine, "wait_for_response", wait)
    with pytest.raises(ValueError) as failure:
        with Actions(engine, writer, "case").expect_request(request_filter):
            action()
    assert (
        str(failure.value) == f"capture_policy.{setting} prevents capture of required request JSON"
    )
    mark.assert_not_called()
    action.assert_not_called()
    wait.assert_not_called()
    writer.emit.assert_not_called()
    assert engine.network_body_blocker == setting


@pytest.mark.parametrize("options,setting", BLOCKED)
@pytest.mark.parametrize("factory", [False, True])
def test_save_requires_response_json_even_with_a_plain_request(
    monkeypatch, options, setting, factory
):
    engine = PlaywrightCdpEngine(**options)
    mark, wait, read = Mock(), Mock(), Mock()
    monkeypatch.setattr(engine, "net_mark", mark)
    monkeypatch.setattr(engine, "wait_for_response", wait)
    owner = SimpleNamespace(engine=engine, writer=Mock(), test_id="case", click=Mock())
    state = ExpectedState.fields("stored", {"saved": True}, entity_id=7)
    build = Mock(return_value=state)
    with pytest.raises(ValueError) as failure:
        save_and_verify_state(
            owner,
            object(),
            name="widget",
            request=RequestExpectation(PATH, "POST"),
            read=read,
            expected=build if factory else state,
            deadline_ms=0,
        )
    assert (
        str(failure.value) == f"capture_policy.{setting} prevents capture of required response JSON"
    )
    mark.assert_not_called()
    owner.click.assert_not_called()
    wait.assert_not_called()
    build.assert_not_called()
    read.assert_not_called()
    owner.writer.emit.assert_not_called()
    assert engine.network_body_blocker == setting


@pytest.mark.parametrize("options,setting", BLOCKED)
@pytest.mark.parametrize(
    "request_filter",
    [
        PATH,
        RequestExpectation(PATH, "POST"),
        RequestExpectation(PATH, "POST", correlation_id="run-7"),
        RequestExpectation(PATH, "POST", predicate=lambda row: row.status == 201),
    ],
)
def test_metadata_only_blocks_still_observe_the_real_record(
    monkeypatch, options, setting, request_filter
):
    engine = PlaywrightCdpEngine(**options)
    page = Mock()
    monkeypatch.setattr(engine, "_page", page)
    entry = NetRecord("POST", URL + "?tag=run-7", 201, 0, 1)
    with Actions(engine, Mock(), "case").expect_request(request_filter) as sent:
        engine._net.append(entry)
    assert sent.response is entry
    assert engine.network_body_blocker == setting
    page.wait_for_timeout.assert_not_called()


@pytest.mark.parametrize("content", ["application/json", "text/plain"])
def test_nonempty_allowlist_does_not_predict_the_media_type(monkeypatch, content):
    engine = PlaywrightCdpEngine(
        capture_network_bodies=True, admitted_body_content_types=(content,)
    )
    monkeypatch.setattr(engine, "_page", Mock())
    entry = NetRecord("POST", URL, 201, 0, 1, request_body='{"operationName":"Save"}')
    request_filter = RequestExpectation(PATH, "POST", graphql_operation="Save")
    with Actions(engine, Mock(), "case").expect_request(request_filter) as sent:
        engine._net.append(entry)
    assert sent.response is entry


def test_no_guess_for_an_adapter_without_the_policy():
    record = NetRecord(
        "POST", URL, 201, 0, 1, request_body='{"operationName":"SensitiveOperation"}'
    )
    adapter = SimpleNamespace()
    STRICT[0]._check_capture(adapter)
    assert STRICT[0].matches(record)


def test_invalid_timeout_is_still_reported_first():
    engine = PlaywrightCdpEngine()
    with pytest.raises(ValueError, match="timeout_ms"):
        with Actions(engine, Mock(), "case").expect_request(STRICT[0], timeout_ms=0):
            pytest.fail("the action must not start")
