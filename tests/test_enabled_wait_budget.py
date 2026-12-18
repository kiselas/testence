"""One bounded state observation with no interaction or locator fallback."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.dsl.steps import Actions, StepFailed
from testence.engine import Target, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine

BUTTON = Target("testid", "state")


class ClockProbe:
    def __init__(self, monkeypatch, *, ready=None, overhead=0, failure=None):
        self.now = 0
        self.ready = ready
        self.overhead = overhead
        self.failure = failure
        self.native = []
        self.reads = []
        self.pauses = []
        self.engine = PlaywrightCdpEngine()
        self.locate = Mock(return_value=self)
        monkeypatch.setattr(self.engine, "_locate", self.locate)
        monkeypatch.setattr(self.engine, "_require_page", lambda: self)
        monkeypatch.setattr(
            playwright_cdp, "time", SimpleNamespace(monotonic=lambda: self.now / 1000)
        )
        monkeypatch.setattr(playwright_cdp, "pw_expect", lambda locator: locator)

    def is_enabled(self, *, timeout):
        return self.read(True, timeout)

    def is_disabled(self, *, timeout):
        return self.read(False, timeout)

    def read(self, enabled, timeout):
        self.reads.append((enabled, timeout))
        self.now += self.overhead
        if self.failure:
            self.now += timeout
            raise self.failure
        return self.ready is not None and self.now >= self.ready

    def wait_for_timeout(self, ms):
        assert ms > 0
        self.pauses.append(ms)
        self.now += ms

    def to_be_enabled(self, *, enabled, timeout):
        assert timeout > 0
        self.native.append((enabled, timeout))
        if self.ready is not None and self.ready <= self.now + timeout:
            self.now = max(self.now, self.ready)
            return
        self.now += timeout
        raise AssertionError("state never reached")


@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("ready", [0, 68, 390, 1050, 2050])
def test_one_lookup_and_one_observation(monkeypatch, enabled, ready):
    probe = ClockProbe(monkeypatch, ready=ready)
    probe.engine.expect_enabled(BUTTON, enabled, timeout_ms=3000)
    probe.locate.assert_called_once_with(BUTTON)
    assert 1 <= len(probe.reads) <= 21
    assert set(probe.reads) == {(enabled, 100)}
    assert ready <= probe.now <= ready + 100
    assert len(probe.engine._waits) == 1
    assert probe.engine._waits[0]["ok"]
    if ready == 0:
        assert not probe.pauses and not probe.native
    if ready == 2050:
        assert probe.native == [(enabled, 1500)]


@pytest.mark.parametrize("overhead", [0, 15, 75])
def test_probe_time_and_driver_cost_share_state_deadline(monkeypatch, overhead):
    probe = ClockProbe(monkeypatch, ready=1100, overhead=overhead)
    with pytest.raises(AssertionError, match="expect_disabled.*state never reached"):
        probe.engine.expect_enabled(BUTTON, False, timeout_ms=1000)
    assert len(probe.native) == 1 and probe.native[0][0] is False
    assert 1000 <= probe.now <= 1001
    assert len(probe.engine._waits) == 1 and not probe.engine._waits[0]["ok"]


@pytest.mark.parametrize("overhead", [0, 15, 75])
def test_unresponsive_page_never_gets_a_new_native_budget(monkeypatch, overhead):
    probe = ClockProbe(monkeypatch, overhead=overhead, failure=PlaywrightTimeout("missing"))
    with pytest.raises(AssertionError, match="expect_disabled.*within 1000 ms"):
        probe.engine.expect_enabled(BUTTON, False, timeout_ms=1000)
    assert not probe.native and not probe.pauses
    spent = 0
    for wanted, timeout in probe.reads:
        assert not wanted and spent < 1000
        assert min(100, 1000 - spent) <= timeout <= min(100, 1001 - spent)
        spent += timeout + overhead
    # A full 100 ms probe may straddle the deadline during driver overhead.
    # No extra read is allowed once the clock reaches the deadline.
    assert 1000 <= spent <= 1001 + overhead
    assert probe.now == spent
    assert len(probe.engine._waits) == 1 and not probe.engine._waits[0]["ok"]


@pytest.mark.parametrize("trace,budget", [(True, 3000), (False, 499), (False, 550)])
def test_native_success_arriving_after_the_deadline_is_rejected(monkeypatch, trace, budget):
    probe = ClockProbe(monkeypatch)
    probe.engine._tracing = trace

    def delayed_reply(*, enabled, timeout):
        assert enabled and 0 < timeout <= budget
        probe.now += timeout + 1

    monkeypatch.setattr(probe, "to_be_enabled", delayed_reply)
    with pytest.raises(AssertionError, match="target did not become enabled"):
        probe.engine.expect_enabled(BUTTON, timeout_ms=budget)
    assert len(probe.engine._waits) == 1 and not probe.engine._waits[0]["ok"]


@pytest.mark.parametrize("trace,budget", [(True, 3000), (False, 499)])
def test_tracing_and_short_budgets_keep_one_native_assertion(monkeypatch, trace, budget):
    probe = ClockProbe(monkeypatch)
    probe.engine._tracing = trace
    with pytest.raises(AssertionError, match="state never reached"):
        probe.engine.expect_enabled(BUTTON, timeout_ms=budget)
    assert probe.native == [(True, budget)] and not probe.reads and not probe.pauses


@pytest.mark.parametrize(
    "failure", [Error("strict mode violation"), Error("page closed"), AssertionError("unexpected")]
)
def test_dispatch_failure_cannot_be_turned_into_a_success(monkeypatch, failure):
    probe = ClockProbe(monkeypatch, ready=0, failure=failure)
    with pytest.raises(type(failure), match=str(failure)):
        probe.engine.expect_enabled(BUTTON, timeout_ms=1000)
    assert len(probe.reads) == 1 and not probe.native and not probe.pauses


def test_overrun_never_becomes_an_unbounded_wait_or_a_late_success(monkeypatch):
    probe = ClockProbe(monkeypatch, ready=600, overhead=700)
    with pytest.raises(AssertionError, match="within 500 ms"):
        probe.engine.expect_enabled(BUTTON, timeout_ms=500)
    assert len(probe.reads) == 1 and not probe.pauses and not probe.native


def test_live_frame_ambiguity_absence_and_native_disabled_semantics():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        engine.eval_js("""() => {
            document.body.innerHTML='<button data-testid="state"></button><iframe></iframe>'
        }""")
        with engine.frame(Target("css", "iframe")):
            engine.eval_js("""() => {
                document.body.innerHTML='<fieldset disabled><button data-testid="state"></button></fieldset>'
            }""")
            engine.expect_enabled(BUTTON, False, timeout_ms=800)
            with pytest.raises(AssertionError, match="expect_enabled"):
                engine.expect_enabled(BUTTON, True, timeout_ms=550)
            engine.eval_js("""() => {
                document.body.innerHTML='<div role="button" aria-disabled="true" data-testid="state">Test</div>'
            }""")
            engine.expect_enabled(BUTTON, False, timeout_ms=1000)
            engine.eval_js("""() => {
                setTimeout(()=>document.querySelector("div").setAttribute("aria-disabled","false"), 250)
            }""")
            engine.expect_enabled(BUTTON, True, timeout_ms=3000)
            engine.eval_js("""() => {
                document.body.append(document.querySelector("div").cloneNode(true))
            }""")
            with pytest.raises(Error, match="strict mode violation"):
                engine.expect_enabled(BUTTON, timeout_ms=1000)
            engine.eval_js("""() => { document.body.replaceChildren() }""")
            for enabled in (False, True):
                with pytest.raises(AssertionError, match="expect_"):
                    engine.expect_enabled(BUTTON, enabled, timeout_ms=550)
        engine.expect_enabled(BUTTON, timeout_ms=1000)
    finally:
        engine.stop()


def test_occupied_renderer_cannot_submit_a_late_success():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        engine.eval_js("""() => {
            document.body.innerHTML='<button data-testid="state" disabled>Save</button>'
            setTimeout(() => {
                const stop = performance.now() + 1400
                while (performance.now() < stop) {}
                document.querySelector("button").disabled = false
            }, 50)
        }""")
        with pytest.raises(AssertionError, match="expect_enabled"):
            engine.expect_enabled(BUTTON, timeout_ms=550)
        engine.expect_enabled(BUTTON, timeout_ms=4000)
    finally:
        engine.stop()


@pytest.mark.parametrize("enabled", [True, False])
def test_bound_result_cannot_be_observed_on_a_hidden_button(enabled, monkeypatch):
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    events = []
    actions = Actions(
        engine,
        SimpleNamespace(emit=lambda kind, **data: events.append({"kind": kind, **data})),
        "test",
    )
    engine.start()
    try:
        engine.eval_js("""() => {
            document.body.innerHTML='<button data-testid="state">Save</button>'
        }""")
        original = engine.expect_enabled

        def hide_after_visible(target, wanted):
            engine.eval_js("""() => {document.querySelector("button").hidden=true}""")
            if not wanted:
                engine.eval_js("""() => {document.querySelector("button").disabled=true}""")
            original(target, wanted, timeout_ms=1000)

        monkeypatch.setattr(engine, "expect_enabled", hide_after_visible)
        observe = actions.expect_enabled if enabled else actions.expect_disabled
        with pytest.raises(StepFailed, match="target no longer visible"):
            observe(BUTTON, assertion_id="a.state", claim_id="state")
        assert [e["outcome"] for e in events if e["kind"] == "assertion"] == ["failed"]
    finally:
        engine.stop()
