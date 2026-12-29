"""An on-time capture can outlive a driver round trip. A late capture cannot win."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from testence.engine import playwright_cdp as cdp
from testence.engine.ws_match import WsMatch
from testence.timing_waits import summarize_operations

URL = "ws://example.test/events"
PAYLOAD = '{"private":17}'
FILTERS = ("private", WsMatch(path="/events", fields={"private": 17}))


@pytest.fixture
def tap(monkeypatch):
    eng = cdp.PlaywrightCdpEngine(headed=False, debug_port=0)
    page = Mock()
    clock = SimpleNamespace(ms=0)
    monkeypatch.setattr(cdp, "time", SimpleNamespace(monotonic=lambda: clock.ms / 1000))
    monkeypatch.setattr(eng, "_require_page", lambda: page)
    return eng, page, clock


def check_wait(eng, ok, ms):
    ledger = eng.wait_ledger()
    assert ledger == [{"op": "wait_for_ws", "detail": "incoming frame", "ok": ok, "ms": ms}]
    outcome = "ok" if ok else "failed"
    assert summarize_operations(ledger)["wait_for_ws"]["outcomes"] == {outcome: {"n": 1, "ms": ms}}


@pytest.mark.parametrize("matcher", FILTERS)
@pytest.mark.parametrize("at", [4, 5, 6])
def test_capture_time_decides_at_the_boundary(tap, matcher, at):
    eng, page, clock = tap
    eng._record_ws_frame(URL, PAYLOAD)
    mark = eng.ws_mark()

    def dispatch(ms):
        assert ms == 5
        clock.ms += at
        eng._record_ws_frame(URL, PAYLOAD)
        clock.ms = 12

    page.wait_for_timeout.side_effect = dispatch
    match = eng.wait_for_ws(matcher, since=mark, timeout_ms=5)
    if at <= 5:
        assert match == eng.ws_log()[mark]
    else:
        assert match is None
        assert len(eng.ws_log()) == 2
    page.wait_for_timeout.assert_called_once()
    check_wait(eng, at <= 5, 12.0)


@pytest.mark.parametrize("matcher", FILTERS)
def test_incomplete_frames_do_not_satisfy_either_filter(tap, matcher):
    eng, page, clock = tap
    eng._record_ws_frame(URL, PAYLOAD + " " * cdp._WS_FRAME_CAP_BYTES)
    eng._record_ws_frame(URL, b"private")
    assert eng.ws_log()[0]["truncated"] and eng.ws_log()[1]["binary"]
    page.wait_for_timeout.side_effect = lambda ms: setattr(clock, "ms", clock.ms + ms)
    assert eng.wait_for_ws(matcher, timeout_ms=12) is None
    assert [args.args[0] for args in page.wait_for_timeout.call_args_list] == [10, 2]
    check_wait(eng, False, 12.0)


def test_literal_binary_placeholder_is_not_a_text_frame(tap):
    eng, page, clock = tap
    eng._record_ws_frame(URL, b"x")
    page.wait_for_timeout.side_effect = lambda ms: setattr(clock, "ms", clock.ms + ms)
    assert eng.wait_for_ws("<binary frame>", timeout_ms=5) is None
    check_wait(eng, False, 5.0)


@pytest.mark.parametrize("matcher", FILTERS)
def test_captured_result_and_snapshots_cannot_modify_the_tap(tap, matcher):
    eng, page, clock = tap
    eng._record_ws_frame(URL, PAYLOAD)
    clock.ms += 100
    match = eng.wait_for_ws(matcher, timeout_ms=5)
    assert match is not None
    match.clear()
    eng.ws_log()[0].update(payload="wrong", truncated=True, at_ms=9000)
    assert eng.wait_for_ws(matcher, timeout_ms=5)["payload"] == PAYLOAD
    page.wait_for_timeout.assert_not_called()


@pytest.mark.parametrize("matcher", FILTERS)
@pytest.mark.parametrize("cap", ["_TAP_RECORD_CAP", "_TAP_BYTE_CAP"])
def test_lost_frame_never_turns_into_a_normal_timeout(tap, monkeypatch, matcher, cap):
    eng, page, _ = tap
    monkeypatch.setattr(cdp, cap, 0)
    eng._record_ws_frame(URL, PAYLOAD)
    with pytest.raises(RuntimeError, match="capture limit"):
        eng.wait_for_ws(matcher, timeout_ms=1)
    page.wait_for_timeout.assert_not_called()
    check_wait(eng, False, 0.0)


@pytest.mark.parametrize(
    "tail", ["x", "xy", "ж", "🍴", "x" * 100000], ids=["exact", "over", "two", "four", "large"]
)
def test_utf8_prefix_respects_both_capture_limits(tap, monkeypatch, tail):
    eng, _, _ = tap
    text = "a" * (cdp._WS_FRAME_CAP_BYTES - 1) + tail
    raw = text.encode("utf-8")
    expected = raw[: cdp._WS_FRAME_CAP_BYTES].decode("utf-8", errors="ignore")
    size = len(URL.encode()) + len(expected.encode())
    monkeypatch.setattr(cdp, "_TAP_BYTE_CAP", size)
    eng._record_ws_frame(URL, text)
    eng._record_ws_frame(URL, "x")
    (frame,) = eng.ws_log()
    assert frame["payload"] == expected
    assert frame.get("truncated", False) is (text != expected)
    assert eng._capture_bytes == size
    assert eng._capture_omissions == {"websocket_byte_cap": 1}


@pytest.mark.parametrize("timeout", [True, -1, 0, 0.5])
def test_invalid_timeout_cannot_select_the_default(tap, timeout):
    eng, page, _ = tap
    with pytest.raises(ValueError, match="positive integer"):
        eng.wait_for_ws("private", timeout_ms=timeout)
    page.wait_for_timeout.assert_not_called()


@pytest.mark.parametrize("fragment", ["", "  "])
def test_empty_fragment_cannot_claim_any_delivered_frame(tap, fragment):
    eng, page, _ = tap
    eng._record_ws_frame(URL, PAYLOAD)
    with pytest.raises(ValueError, match="payload_contains"):
        eng.wait_for_ws(fragment, timeout_ms=5)
    page.wait_for_timeout.assert_not_called()


@pytest.mark.parametrize("matcher", FILTERS)
def test_known_match_survives_later_overflow_and_reset_is_clean(tap, monkeypatch, matcher):
    eng, page, _ = tap
    monkeypatch.setattr(cdp, "_TAP_RECORD_CAP", 1)
    eng._record_ws_frame(URL, PAYLOAD)
    eng._record_ws_frame(URL, "other")
    assert eng.wait_for_ws(matcher)["payload"] == PAYLOAD
    assert eng._capture_omissions == {"websocket_record_cap": 1}
    eng.reset_taps()
    assert eng.ws_log() == [] and not eng._capture_omissions
    eng._record_ws_frame(URL, PAYLOAD)
    assert eng.wait_for_ws(matcher)["payload"] == PAYLOAD
    page.wait_for_timeout.assert_not_called()
    check_wait(eng, True, 0.0)


@pytest.mark.parametrize("bad", ['{"private":17,"private":17}', '{"private":17,"x":NaN}', "{"])
def test_bad_event_does_not_poison_next_message(tap, bad):
    eng, page, _ = tap
    eng._record_ws_frame(URL, bad)
    eng._record_ws_frame(URL, PAYLOAD)
    assert eng.wait_for_ws(FILTERS[1], timeout_ms=5)["payload"] == PAYLOAD
    page.wait_for_timeout.assert_not_called()
    check_wait(eng, True, 0.0)
