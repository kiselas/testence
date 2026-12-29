"""State checks spend one host budget, including lookups and delivery of a result."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.engine import Target, playwright_cdp, secondary_waits
from tests.test_wait_deadlines import summarize

FIELD = Target("css", "#field")


def setup_clock(monkeypatch, lookup=0, limit=250):
    engine = playwright_cdp.PlaywrightCdpEngine(timeout_ms=limit)
    clock = SimpleNamespace(now=0)
    locator, page, native = Mock(), Mock(), Mock()
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now / 1000))
    monkeypatch.setattr(playwright_cdp, "pw_expect", native)

    def locate(target):
        clock.now += lookup
        return locator

    def current():
        clock.now += lookup
        return page

    monkeypatch.setattr(engine, "_locate", locate)
    monkeypatch.setattr(engine, "_require_page", current)
    return engine, clock, locator, page, native


@pytest.mark.parametrize(
    ("op", "args", "kwargs", "method"),
    [
        ("hidden", (FIELD,), {}, "to_be_hidden"),
        ("value", (FIELD, "saved"), {}, "to_have_value"),
        ("enabled", (FIELD, True), {}, "to_be_enabled"),
        ("enabled", (FIELD, False), {}, "to_be_enabled"),
        ("checked", (FIELD, True), {}, "to_be_checked"),
        ("checked", (FIELD, False), {}, "to_be_checked"),
        ("attribute", (FIELD, "data-state", "ok"), {}, "to_have_attribute"),
        ("count", (FIELD, 0), {}, "to_have_count"),
        ("url", (), {"equals": "https://app.test"}, "to_have_url"),
    ],
)
@pytest.mark.parametrize("lookup", [125, 249.75, 250, 300])
def test_native_call_receives_only_unspent_time(monkeypatch, op, args, kwargs, method, lookup):
    engine, _, locator, page, native = setup_clock(monkeypatch, lookup)
    check = getattr(engine, "expect_" + op)
    call = getattr(native.return_value, method)
    if lookup >= 250:
        with pytest.raises(AssertionError, match="within 250 ms"):
            check(*args, **kwargs)
        native.assert_not_called()
        assert not locator.mock_calls and not page.mock_calls
    else:
        check(*args, **kwargs)
        call.assert_called_once()
        assert call.call_args.kwargs["timeout"] == (125 if lookup == 125 else 1)
    (entry,) = engine.wait_ledger()
    assert entry["ok"] is (lookup < 250)
    assert ("confirmation" in entry) == (lookup < 250)


@pytest.mark.parametrize("delay", [999.5, 1000, 1001])
def test_last_short_read_never_yields_after_expiry(monkeypatch, delay):
    engine, clock, locator, page, native = setup_clock(monkeypatch, 875, 1000)

    def pending(*, timeout):
        if clock.now == 875:
            assert timeout == 100
            clock.now = delay
        else:
            assert clock.now == 999.5 and timeout == 1
            clock.now = 1001
        raise PlaywrightTimeout("not attached")

    locator.is_enabled.side_effect = pending
    with pytest.raises(AssertionError, match="within 1000 ms"):
        engine.expect_enabled(FIELD)
    assert locator.is_enabled.call_count == 1 + int(delay < 1000)
    page.wait_for_timeout.assert_not_called()
    native.assert_not_called()


@pytest.mark.parametrize("count", [0, 2])
def test_scoped_count_stays_strict_when_lookup_leaves_a_short_wait(monkeypatch, count):
    engine, _, locator, _, native = setup_clock(monkeypatch, 875, 1000)
    engine._scope = object()
    engine.expect_count(FIELD, count)
    last = locator.nth.return_value.and_.return_value if count else locator.first
    last.wait_for.assert_called_once_with(state="attached" if count else "detached", timeout=125)
    native.assert_not_called()


@pytest.mark.parametrize("lookup", [500, 875, 1000])
def test_navigation_does_not_spend_the_reserved_confirmation_budget(monkeypatch, lookup):
    engine, _, _, page, native = setup_clock(monkeypatch, lookup, 1000)
    page.url = "https://app.test/pending"
    if lookup == 1000:
        with pytest.raises(AssertionError, match="within 1000 ms"):
            engine.expect_url(equals="https://app.test/done")
        native.assert_not_called()
        page.wait_for_event.assert_not_called()
        return
    engine.expect_url(equals="https://app.test/done")
    if lookup == 500:
        assert page.wait_for_event.call_args.kwargs["timeout"] == 350
    else:
        page.wait_for_event.assert_not_called()
    assert native.return_value.to_have_url.call_args.kwargs["timeout"] == 1000 - lookup


@pytest.mark.parametrize("phase", ["lookup", "pause", "late-match", "transport"])
def test_visible_field_does_not_start_another_evaluation_after_expiry(monkeypatch, phase):
    engine, clock, locator, page, _ = setup_clock(monkeypatch, 250 if phase == "lookup" else 0)

    def read(*_):
        if phase == "transport":
            raise Error("Page closed")
        if phase == "late-match":
            clock.now = 251
            return "matched"
        return "missing"

    locator.evaluate_all.side_effect = read
    page.wait_for_timeout.side_effect = lambda _: setattr(clock, "now", 250)
    with pytest.raises(Error if phase == "transport" else AssertionError):
        engine.expect_visible_value(FIELD, "ready")
    assert locator.evaluate_all.call_count == int(phase != "lookup")
    assert page.wait_for_timeout.call_count == int(phase == "pause")
    assert not engine.wait_ledger()[-1]["ok"]


@pytest.mark.parametrize(
    "phase", ["on-time", "late", "lookup", "visibility", "handle", "error", "outside", "cleanup"]
)
def test_frame_observation_uses_remaining_budget_and_releases_handle(monkeypatch, phase):
    engine, clock, locator, _, _ = setup_clock(
        monkeypatch, 1000 if phase == "lookup" else 125, 1000
    )
    element = Mock()

    def visible(*, state, timeout):
        assert (state, timeout) == ("visible", 875)
        clock.now = 1000 if phase == "visibility" else 250

    def resolve(*, timeout):
        assert timeout == 750
        clock.now = 1000 if phase == "handle" else 500
        return element

    def frames(expression, ms):
        assert expression == playwright_cdp._SETTLED_JS and ms == 500
        clock.now = 1001 if phase == "late" else 1000
        if phase == "error":
            raise Error("context destroyed")
        return {
            "ok": phase != "outside",
            "frames": 2,
            "reason": "outside",
            "rect": {"x": -50, "y": 2, "width": 20, "height": 20},
            "viewport": {"width": 600, "height": 400},
        }

    locator.wait_for.side_effect = visible
    locator.element_handle.side_effect = resolve
    element.evaluate.side_effect = frames
    element.dispose.side_effect = lambda: setattr(clock, "now", 1025)
    if phase == "on-time":
        engine.expect_settled(FIELD)
    elif phase == "cleanup":
        element.dispose.side_effect = PlaywrightTimeout("cleanup timeout")
        with pytest.raises(PlaywrightTimeout, match="cleanup timeout"):
            engine.expect_settled(FIELD)
    elif phase == "error":
        with pytest.raises(Error, match="context destroyed"):
            engine.expect_settled(FIELD)
    else:
        with pytest.raises(AssertionError) as caught:
            engine.expect_settled(FIELD)
        if phase == "outside":
            assert "not wholly inside" in str(caught.value)
        else:
            assert isinstance(caught.value.__cause__, PlaywrightTimeout)
    assert locator.wait_for.call_count == int(phase != "lookup")
    assert (
        locator.element_handle.call_count
        == element.dispose.call_count
        == int(phase not in ("lookup", "visibility"))
    )
    assert element.evaluate.call_count == int(phase not in ("lookup", "visibility", "handle"))
    (row,) = engine.wait_ledger()
    assert row["ok"] is (phase == "on-time")
    if phase == "on-time":
        assert row["confirmation"] == (1000, 0) and row["ms"] == 1025
        assert summarize([secondary_waits.summary(row)])["deadlines"]["expect_settled"]["near"] == 1
    else:
        assert "confirmation" not in row


@pytest.mark.parametrize("prefix", [(15, 85), (100,)])
@pytest.mark.parametrize("fixed", [False, True])
def test_text_schedule_keeps_override_independent_of_visible_experiment(monkeypatch, prefix, fixed):
    engine, clock, locator, _, _ = setup_clock(monkeypatch, limit=10000)
    monkeypatch.setattr(playwright_cdp, "has_fixed_visibility_backoff", lambda _: fixed)
    monkeypatch.setattr(playwright_cdp, "_VISIBILITY_WINDOWS", (100, 200, 250))
    if prefix == (100,):
        monkeypatch.setattr(playwright_cdp, "_EARLY_TEXT_WINDOWS", prefix)
    calls = []

    def miss(_, state, ms, *, text):
        assert text and state == "visible"
        calls.append(ms)
        clock.now += ms
        raise PlaywrightTimeout("pending")

    monkeypatch.setattr(engine, "_wait_for_node", miss)
    with pytest.raises(PlaywrightTimeout):
        engine._wait_for_visibility(locator, 10000, text=True)
    early = [*prefix, 100, 100] + [250] * 6
    assert calls[: len(early)] == early
    assert calls[len(early) : -1] == ([375] * 21 if fixed else [2450] * 3)
    assert 10000 <= clock.now <= 10001


def test_settled_cancels_the_page_timer_on_success():
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        page = engine.native_page()
        page.set_content('<button id="field">Stable</button>')
        page.evaluate("""() => {
            const start=window.setTimeout, cancel=window.clearTimeout;
            const pending=new Set();
            let armed=0, cleared=0;
            window.setTimeout=(fn,ms,...args)=>{
                const id=start(fn,ms,...args);
                if (ms>1000) { pending.add(id); armed++; }
                return id;
            };
            window.clearTimeout=id=>{
                if (pending.delete(id)) cleared++;
                cancel(id);
            };
            window.timerCounts=()=>[armed,cleared,pending.size];
        }""")
        engine.expect_settled(FIELD, timeout_ms=5000)
        assert page.evaluate("window.timerCounts()") == [1, 1, 0]
    finally:
        engine.stop()
