"""Only correlated, complete frames may satisfy a structured wait."""

import pytest

from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.engine.ws_match import WsMatch


def frame(payload, **extra):
    return {"url": "wss://example.test/stream?transport=websocket", "payload": payload, **extra}


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"path": "/stream"},
        {"fields": {}},
        {"fields": {"id": float("inf")}},
        {"fields": {"nested": {}}},
        {"fields": {"key": object()}},
        {"event": " "},
        {"event": "saved", "namespace": "chat"},
        {"fields": {"id": 1}, "namespace": "/chat"},
        {"payload_contains": ""},
        {"event": "saved", "path": "/stream?key=1"},
    ],
)
def test_bad_filters_fail_closed(kwargs):
    with pytest.raises(ValueError):
        WsMatch(**kwargs)


@pytest.mark.parametrize(
    "payload",
    [
        '{"id":10}',
        '{"id":true}',
        '{"id":"1"}',
        '{"id":1.0}',
        '{"id":0,"id":1}',
        '{"id":1,"extra":1e999}',
        '{"id":1,"extra":NaN}',
        '{"id":1} trailing',
        '[{"id":1}]',
        '42["saved",{"id":1}]',
    ],
)
def test_id_is_typed_and_unambiguous(payload):
    assert not WsMatch(fields={"id": 1}).matches(frame(payload))


def test_nested_json_and_path():
    fields = {"data": {"items": [2, None], "flag": True}}
    matcher = WsMatch(path="/stream", fields=fields, payload_contains="items")
    fields.clear()
    payload = '{"data":{"items":[2,null], "flag":true, "more":1}}'
    assert matcher.matches(frame(payload))
    assert not WsMatch(path="/str", fields={"data": {"flag": True}}).matches(frame(payload))
    assert not matcher.matches(frame(payload.replace("null", "null,3")))
    assert not matcher.matches(frame(payload.replace("null", "0")))
    assert not WsMatch(fields={"missing": None}).matches(frame(payload))
    assert not WsMatch(payload_contains="other", fields={"data": {"flag": True}}).matches(
        frame(payload)
    )
    assert not matcher.matches(frame(payload, truncated=True))
    assert not matcher.matches(frame(payload, binary=True))


def test_socket_io_namespaces_and_ack_ids():
    matcher = WsMatch(event="saved", namespace="/chat", fields={"id": 1})
    assert matcher.matches(frame('42/chat,17["saved",{"id":1}]'))
    assert WsMatch(event="saved").matches(frame('42["saved"]'))
    assert not WsMatch(event="saved").matches(frame('42/chat,["saved"]'))
    for payload in (
        '43/chat,17["saved",{"id":1}]',
        '42["saved",{"id":1}]',
        '42/chat,["savedLater",{"id":1}]',
        '42/chat,["saved",{},{"id":1}]',
    ):
        assert not matcher.matches(frame(payload))


def test_tap_incomplete_frames_and_capture_exhaustion(monkeypatch):
    eng = PlaywrightCdpEngine(headed=False, debug_port=0)
    monkeypatch.setattr(eng, "_require_page", lambda: object())
    eng._record_ws_frame("ws://local/", b"x")
    eng._record_ws_frame("ws://local/", "hello" * 10000)
    assert eng.ws_log()[0]["binary"]
    assert eng.ws_log()[1]["truncated"]
    eng._capture_omissions["websocket_record_cap"] = 1
    with pytest.raises(RuntimeError, match="capture limit"):
        eng.wait_for_ws(WsMatch(payload_contains="hello"))
    with pytest.raises(ValueError, match="position"):
        eng.wait_for_ws("hello", since=-1)
