"""Network metadata must survive body errors without paying for disabled capture."""

from collections import Counter
from collections.abc import Callable
from typing import Any
from unittest.mock import Mock

import pytest

from testence.engine import playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine


class Message:
    """Track expensive Playwright properties, even if a callback catches an exception."""

    url = "https://app.test/api/items"
    failure = "aborted"

    def __init__(self, *, method="POST", request=None, status=201, body=b'{"id":7}'):
        self.method = method
        self._request = request
        self.status = status
        self.body = body
        self.fields = {"content-type": "application/problem+json; charset=UTF-8"}
        if request is not None:
            self.fields["content-length"] = str(len(body))
        self.reads: Counter[str] = Counter()
        self.pending = None
        self.observed_status = []

    @property
    def headers(self):
        self.reads["headers"] += 1
        return dict(self.fields)

    @property
    def request(self):
        self.reads["request"] += 1
        return self._request

    @property
    def post_data_buffer(self):
        self.reads["buffer"] += 1
        return self.body

    @property
    def post_data(self):
        self.reads["post"] += 1
        return self.body.decode()

    def text(self):
        self.reads["text"] += 1
        if self.pending is not None:
            self.observed_status.append(self.pending.status)
        return self.body.decode()


def taps(**options):
    engine = PlaywrightCdpEngine(**options)
    callbacks: dict[str, Callable[[Any], None]] = {}
    engine._attach_taps(Mock(on=callbacks.__setitem__))
    return engine, callbacks


@pytest.mark.parametrize(
    ("method", "status", "skipped"),
    [
        ("GET", 200, {}),
        ("GET", 404, {"response_body_policy": 1}),
        ("HEAD", 204, {"response_body_policy": 1}),
        ("POST", 201, {"request_body_policy": 1, "response_body_policy": 1}),
        ("PATCH", 422, {"request_body_policy": 1, "response_body_policy": 1}),
    ],
)
def test_metadata_only_never_materializes_headers(method, status, skipped):
    engine, callbacks = taps()
    req = Message(method=method)
    res = Message(request=req, status=status)
    callbacks["request"](req)
    engine._mocked.add(req)
    callbacks["response"](res)

    (record,) = engine.network_log()
    assert (record.method, record.url, record.status) == (method, req.url, status)
    assert record.duration_ms is not None and record.mocked
    assert record.request_body is record.response_body is None
    assert not engine._pending and not engine._mocked
    assert not req.reads and res.reads == {"request": 1}
    capture = engine.browser_manifest()["capture"]
    assert capture["omissions"] == skipped
    assert capture["retained_bytes"] == len((method + req.url).encode())


@pytest.mark.parametrize(("method", "status"), [("POST", 201), ("GET", 400), ("GET", 399)])
def test_capture_once_and_publish_status_only_after_the_body(method, status):
    engine, callbacks = taps(capture_network_bodies=True)
    req = Message(method=method, body=b"" if method == "GET" else b'{"a":1}')
    res = Message(request=req, status=status)
    callbacks["request"](req)
    (record,) = engine.network_log()
    res.pending = record
    assert record.status is None
    callbacks["response"](res)

    assert record.status == status
    assert req.reads == {"headers": 1, "buffer": 1, "post": 1}
    assert record.request_body == ('{"a":1}' if method == "POST" else None)
    if status == 399:
        assert res.reads == {"request": 1} and record.response_body is None
    else:
        assert res.reads == {"request": 1, "headers": 1, "text": 1}
        assert res.observed_status == [None]
        assert record.json_body() == {"id": 7}
    assert not engine._capture_omissions


@pytest.mark.parametrize(("status", "body"), [(204, b""), (204, b"{}"), (200, b"")])
def test_delete_without_a_body_handle_keeps_the_real_status(status, body):
    engine, callbacks = taps(capture_network_bodies=True)
    req = Message(method="DELETE", body=b"")
    res = Message(request=req, status=status, body=body)
    callbacks["request"](req)
    callbacks["response"](res)
    (record,) = engine.network_log()
    assert record.method == "DELETE" and record.status == status
    if status == 204 and not body:
        assert res.reads["text"] == 0 and record.response_body is None
    else:
        assert res.reads["text"] == 1 and record.response_body == body.decode()
    assert "response_body_error" not in engine._capture_omissions


@pytest.mark.parametrize("bad", ["request", "response", "both"])
def test_invalid_utf8_never_loses_the_exchange_or_exposes_error_text(bad):
    engine, callbacks = taps(capture_network_bodies=True)
    secret = b"PRIVATE\xff"
    req = Message(body=b"{}" if bad == "response" else secret)
    res = Message(request=req, status=422, body=b"{}" if bad == "request" else secret)
    callbacks["request"](req)
    callbacks["response"](res)
    (record,) = engine.network_log()
    assert record.status == 422 and record.failure is None
    assert record.request_body == ("{}" if bad == "response" else None)
    assert record.response_body == ("{}" if bad == "request" else "<body unavailable>")
    assert engine._capture_omissions == {
        f"{side}_body_error": 1 for side in ("request", "response") if bad in (side, "both")
    }
    assert not engine._pending


@pytest.mark.parametrize("reason", ["type", "oversize", "unknown", "negative", "malformed"])
def test_rejected_bodies_are_never_read_as_text(reason):
    engine, callbacks = taps(capture_network_bodies=True, body_cap_bytes=4)
    req = Message()
    res = Message(request=req)
    for msg in (req, res):
        if reason == "type":
            msg.fields["content-type"] = "application/octet-stream"
        elif reason == "unknown":
            msg.fields.pop("content-length", None)
        else:
            msg.fields["content-length"] = {"oversize": "8", "negative": "-1", "malformed": "?"}[
                reason
            ]
    callbacks["request"](req)
    callbacks["response"](res)
    (record,) = engine.network_log()
    assert record.status == 201 and record.request_body is record.response_body is None
    assert req.reads["headers"] == res.reads["headers"] == 1
    assert req.reads["buffer"] == int(reason in {"unknown", "negative", "malformed"})
    assert not req.reads["post"] and not res.reads["text"]
    assert engine._capture_omissions == {"request_body_policy": 1, "response_body_policy": 1}


def test_disabled_and_enabled_capture_can_share_a_listener():
    engine, callbacks = taps()
    req = Message()
    req.fields["content-length"] = str(len(req.body))
    callbacks["request"](req)
    engine.capture_network_bodies = True
    second = Message()
    second.fields.update(req.fields)
    callbacks["request"](second)
    callbacks["response"](Message(request=second))
    engine.capture_network_bodies = False
    callbacks["response"](Message(request=req))
    first, last = engine.network_log()
    assert first.request_body is first.response_body is None
    assert not req.reads and second.reads == {"headers": 1, "post": 1}
    assert last.request_body == last.response_body == '{"id":7}'
    assert engine._capture_omissions == {"request_body_policy": 1, "response_body_policy": 1}


def test_record_limit_and_failed_request_preserve_origin(monkeypatch):
    engine, callbacks = taps(capture_network_bodies=True)
    monkeypatch.setattr(playwright_cdp, "_TAP_RECORD_CAP", 1)
    first, second = Message(), Message()
    callbacks["request"](first)
    callbacks["request"](second)
    engine._mocked.update((first, second))
    callbacks["requestfailed"](first)
    res = Message(request=second)
    callbacks["response"](res)
    (record,) = engine.network_log()
    assert record.failure == "aborted" and record.mocked and record.status is None
    assert not engine._pending and not engine._mocked
    assert not second.reads and res.reads == {"request": 1}
    assert engine.network_limit_hits() == 1


def test_byte_limit_retains_only_metadata(monkeypatch):
    engine, callbacks = taps(capture_network_bodies=True)
    req = Message()
    limit = len((req.method + req.url).encode())
    monkeypatch.setattr(playwright_cdp, "_TAP_BYTE_CAP", limit)
    callbacks["request"](req)
    callbacks["response"](Message(request=req))
    (record,) = engine.network_log()
    assert record.status == 201 and record.request_body is record.response_body is None
    assert engine._capture_bytes == limit
    assert engine._capture_omissions == {"network_byte_cap": 2}


@pytest.mark.parametrize("suffix", [b"", b" ", "ж".encode(), b'{"id":8}'])
def test_size_after_decoding_never_turns_a_prefix_into_json(suffix):
    complete = b'{"id":7}'
    engine, callbacks = taps(capture_network_bodies=True, body_cap_bytes=len(complete))
    req = Message(body=complete + suffix)
    res = Message(request=req, body=complete + suffix)
    for msg in (req, res):
        msg.fields["content-length"] = str(len(complete))
    callbacks["request"](req)
    callbacks["response"](res)
    (record,) = engine.network_log()
    assert record.status == 201
    expected = None if suffix else complete.decode()
    assert record.request_body == record.response_body == expected
    retained = len((req.method + req.url).encode()) + (0 if suffix else 2 * len(complete))
    assert engine._capture_bytes == retained
    if suffix:
        assert record.json_body() is None
        assert engine._capture_omissions == {"request_body_policy": 1, "response_body_policy": 1}
    else:
        assert record.json_body() == {"id": 7}
        assert not engine._capture_omissions
