"""One text or visibility assertion, one deadline, no replay of product interactions."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from playwright.sync_api import Error
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.engine import Target, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine


class Probe:
    def __init__(self, monkeypatch, *, ready=None, overhead=0, failure=None):
        self.now = 0
        self.ready = ready
        self.overhead = overhead
        self.failure = failure
        self.budgets = []
        self.filters = []
        self.confirmations = []
        monkeypatch.setattr(
            playwright_cdp, "time", SimpleNamespace(monotonic=lambda: self.now / 1000)
        )
        self.engine = PlaywrightCdpEngine()
        self.target = Target("testid", "state")
        monkeypatch.setattr(self.engine, "_locate", lambda target: self)

    def filter(self, *, has_text):
        self.filters.append(has_text)
        return self

    def wait_for(self, *, state, timeout):
        assert state == "visible"
        self.budgets.append(timeout)
        if self.failure:
            raise self.failure
        if self.ready is not None and self.now <= self.ready <= self.now + timeout:
            self.now = self.ready
            return
        self.now += timeout + self.overhead
        raise PlaywrightTimeout("text still absent")

    def locator(self, selector):
        return self

    def get_attribute(self, name, *, timeout):
        assert name == ""
        self.confirmations.append(timeout)

    def check(self, timeout=1000):
        self.engine.expect_text(self.target, "4", timeout_ms=timeout)


@pytest.mark.parametrize("ready", [0, 110, 382, 610, 997])
def test_one_exact_filter_and_one_observation(monkeypatch, ready):
    p = Probe(monkeypatch, ready=ready)
    p.check()
    assert p.now == ready
    assert len(p.confirmations) == 1 and 0 < p.confirmations[0] <= 1001 - ready
    assert len(p.filters) == 1
    assert p.filters[0].fullmatch("  4 ") and not p.filters[0].fullmatch("48")
    assert len(p.engine._waits) == 1
    assert p.engine._waits[0]["ok"] and p.engine._waits[0]["ms"] == ready
    assert p.engine._waits[0]["confirmation"] == (1000, (1000 - ready) * 1000)


@pytest.mark.parametrize("kind", ["text", "visible"])
def test_overhead_consumes_deadline(monkeypatch, kind):
    p = Probe(monkeypatch, overhead=18, ready=1020)
    message = "expected text" if kind == "text" else "target did not become visible"
    with pytest.raises(AssertionError, match=message) as exc:
        if kind == "text":
            p.check()
        else:
            p.engine.expect_visible(p.target, timeout_ms=1000)
    assert isinstance(exc.value.__cause__, PlaywrightTimeout)
    if kind == "text":
        assert p.budgets[:-1] == [15, 85, 100, 100, 250, 250] and p.budgets[-1] in (92, 93)
    else:
        assert p.budgets[:-1] == [100, 100, 100, 250, 250] and p.budgets[-1] in (110, 111)
    assert not p.confirmations
    assert len(p.engine._waits) == 1 and not p.engine._waits[0]["ok"]


@pytest.mark.parametrize("trace,budget", [(True, 1200), (False, 320)])
def test_rendered_confirmation_keeps_single_read_in_trace_or_short_budget(
    monkeypatch, trace, budget
):
    p = Probe(monkeypatch, ready=10)
    p.engine._tracing = trace
    p.check(budget)
    assert len(p.confirmations) == 1
    assert budget - 10 <= p.confirmations[0] <= budget - 9


def test_hidden_text_rechecks_only_rendering_under_the_original_deadline(monkeypatch):
    p = Probe(monkeypatch, ready=80)

    def delayed(name, *, timeout):
        assert name == ""
        p.confirmations.append(timeout)
        if p.now + timeout >= 475:
            p.now = 475
            return
        p.now += timeout
        raise PlaywrightTimeout("layout pending")

    monkeypatch.setattr(p, "get_attribute", delayed)
    p.check()
    assert p.budgets == [15, 85]
    assert p.confirmations == [100, 100, 100, 250]
    assert len(p.filters) == len(p.engine._waits) == 1
    assert p.engine._waits[0]["ms"] == 475


@pytest.mark.parametrize("result", ["timeout", "late", "ambiguous"])
def test_render_confirmation_rejects_late_or_ambiguous_result(monkeypatch, result):
    p = Probe(monkeypatch, ready=220)

    def pending(name, *, timeout):
        p.confirmations.append(timeout)
        if result == "ambiguous":
            raise Error("strict mode violation")
        p.now += timeout + 8
        if result == "late" and p.now > 1000:
            return
        raise PlaywrightTimeout("layout pending")

    monkeypatch.setattr(p, "get_attribute", pending)
    if result == "ambiguous":
        with pytest.raises(Error, match="strict mode violation"):
            p.check()
        assert p.confirmations == [100]
    else:
        with pytest.raises(AssertionError, match="expected text"):
            p.check()
        assert p.confirmations[:-1] == [100, 100, 100, 250]
        assert p.confirmations[-1] in (198, 199)
        assert 1000 < p.now <= 1010
    assert len(p.filters) == len(p.engine._waits) == 1
    assert not p.engine._waits[0]["ok"]


@pytest.mark.parametrize("trace", [True, False])
@pytest.mark.parametrize("spent", [125, 250, 251])
def test_text_filter_time_counts_against_the_deadline(monkeypatch, trace, spent):
    p = Probe(monkeypatch, ready=spent)
    original = p.filter

    def build(*, has_text):
        p.now = spent
        return original(has_text=has_text)

    monkeypatch.setattr(p, "filter", build)
    p.engine._tracing = trace
    if spent >= 250:
        with pytest.raises(AssertionError, match="expected text") as exc:
            p.check(250)
        assert isinstance(exc.value.__cause__, PlaywrightTimeout)
        assert not p.budgets and not p.confirmations
    else:
        p.check(250)
        assert p.budgets == [125] and p.confirmations == [125]
    assert len(p.engine._waits) == 1 and p.engine._waits[0]["ok"] is (spent < 250)


@pytest.mark.parametrize("trace", [True, False])
@pytest.mark.parametrize("delay", [0, 1])
def test_text_confirmation_counts_slow_lookup_and_delivery(monkeypatch, trace, delay):
    p = Probe(monkeypatch, ready=800)
    p.engine._tracing = trace

    def locate(target):
        p.now = 200
        return p

    def confirm(name, *, timeout):
        p.confirmations.append(timeout)
        p.now = 1000 + delay

    monkeypatch.setattr(p.engine, "_locate", locate)
    monkeypatch.setattr(p, "get_attribute", confirm)
    if delay:
        with pytest.raises(AssertionError, match="expected text") as exc:
            p.check()
        assert isinstance(exc.value.__cause__, PlaywrightTimeout)
    else:
        p.check()
    assert p.budgets == ([800] if trace else [15, 85, 100, 100, 250, 250])
    assert p.confirmations == [200]
    assert len(p.engine._waits) == 1 and p.engine._waits[0]["ok"] is (not delay)


def test_overrun_never_disables_timeout(monkeypatch):
    p = Probe(monkeypatch, overhead=950)
    with pytest.raises(AssertionError, match="expected text"):
        p.check()
    assert p.budgets in ([15, 35], [15, 36])
    assert not p.confirmations
    p = Probe(monkeypatch, overhead=990)
    with pytest.raises(AssertionError, match="expected text"):
        p.check()
    assert p.budgets == [15] and not p.confirmations


@pytest.mark.parametrize("trace,timeout", [(True, 5000), (False, 200)])
@pytest.mark.parametrize("kind", ["text", "visible"])
def test_trace_or_short_budget_keeps_single_native_wait(monkeypatch, trace, timeout, kind):
    p = Probe(monkeypatch)
    p.engine._tracing = trace
    with pytest.raises(AssertionError):
        if kind == "text":
            p.check(timeout)
        else:
            p.engine.expect_visible(p.target, timeout_ms=timeout)
    assert p.budgets == [timeout]


@pytest.mark.parametrize("message", ["strict mode violation", "Target page has been closed"])
@pytest.mark.parametrize("kind", ["text", "visible"])
def test_dispatch_errors_are_terminal(monkeypatch, message, kind):
    p = Probe(monkeypatch, failure=Error(message))
    with pytest.raises(Error, match=message):
        if kind == "text":
            p.check()
        else:
            p.engine.expect_visible(p.target, timeout_ms=1000)
    assert len(p.budgets) == 1


def test_visible_keeps_a_single_observation_for_a_late_result(monkeypatch):
    p = Probe(monkeypatch, ready=1975)
    p.engine.expect_visible(p.target, timeout_ms=2000)
    assert p.now == 1975 and not p.filters
    assert p.budgets[:-1] == [100, 100, 100, 250, 250, 250, 250, 250, 250]
    assert p.budgets[-1] in (200, 201)
    assert len(p.engine._waits) == 1 and p.engine._waits[0]["ok"]


@pytest.mark.parametrize("kind", ["text", "visible"])
@pytest.mark.parametrize(
    "ready,tail", [(3100, [2450]), (8100, [2450] * 3), (9999, [2450] * 3 + [850])]
)
def test_long_match_keeps_a_single_deadline_and_observation(monkeypatch, kind, ready, tail):
    p = Probe(monkeypatch, ready=ready)
    if kind == "text":
        p.check(10000)
        assert len(p.filters) == len(p.confirmations) == 1
        assert 0 < p.confirmations[0] <= 10001 - ready
    else:
        p.engine.expect_visible(p.target, timeout_ms=10000)
        assert not p.filters and not p.confirmations
    early = [15, 85] if kind == "text" else [100]
    prefix = early + [100, 100] + [250] * 6
    assert p.budgets[: len(prefix)] == prefix
    actual = p.budgets[len(prefix) :]
    if ready == 9999:
        assert actual[:-1] == tail[:-1] and actual[-1] in (850, 851)
    else:
        assert actual == tail
    assert p.now == ready
    assert len(p.engine._waits) == 1 and p.engine._waits[0]["ok"]


@pytest.mark.parametrize("budget", [4299, 5000, 10000, 30000])
def test_long_probe_overhead_and_missing_result(monkeypatch, budget):
    p = Probe(monkeypatch, overhead=18, ready=budget + 2)
    with pytest.raises(AssertionError, match="target did not become visible") as exc:
        p.engine.expect_visible(p.target, timeout_ms=budget)
    assert isinstance(exc.value.__cause__, PlaywrightTimeout)
    assert p.budgets[:9] == [100] * 3 + [250] * 6
    splits = {4299: 0, 5000: 1, 10000: 3, 30000: 3}[budget]
    assert p.budgets[9:-1] == [2450] * splits
    remaining = budget - 1800 - 2450 * splits - 18 * (9 + splits)
    assert p.budgets[-1] in (remaining, remaining + 1)
    assert min(p.budgets) > 0 and budget + 18 <= p.now <= budget + 19
    assert len(p.engine._waits) == 1 and not p.engine._waits[0]["ok"]


def test_long_strict_error_stops_before_another_probe(monkeypatch):
    p = Probe(monkeypatch)
    original = p.wait_for

    def reply(*, state, timeout):
        if p.now >= 1800:
            p.budgets.append(timeout)
            raise Error("strict mode violation")
        original(state=state, timeout=timeout)

    monkeypatch.setattr(p, "wait_for", reply)
    with pytest.raises(Error, match="strict mode violation"):
        p.engine.expect_visible(p.target, timeout_ms=10000)
    assert p.budgets == [100] * 3 + [250] * 6 + [2450]
    assert len(p.engine._waits) == 1 and not p.engine._waits[0]["ok"]


@pytest.mark.parametrize(
    "state,outcome",
    [("visible", True), ("hidden", False), ("attached", False), ("detached", False)],
)
def test_long_schedule_excludes_other_reads(monkeypatch, state, outcome):
    p = Probe(monkeypatch)

    def pending(locator, kind, timeout_ms, *, text):
        assert kind == state and not text
        p.budgets.append(timeout_ms)
        p.now += timeout_ms
        raise PlaywrightTimeout("pending")

    monkeypatch.setattr(p.engine, "_wait_for_node", pending)
    with pytest.raises(PlaywrightTimeout):
        p.engine._wait_for_visibility(p, 10000, state, outcome=outcome)
    prefix = [100] * 3 + [245 if outcome else 250] + [250] * 5
    assert p.budgets[:-1] == prefix
    assert 10000 <= p.now <= 10001


def test_live_visibility_wait_stays_inside_frame_and_reports_ambiguity():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    output = Target("testid", "state")
    engine.start()
    try:
        engine.eval_js("""() => {
            document.body.innerHTML='<output data-testid="state">Decoy</output><iframe></iframe>'
        }""")
        with engine.frame(Target("css", "iframe")):
            engine.eval_js("""() => {
                document.body.innerHTML='<output hidden data-testid="state">Saved</output>'
            }""")
            with pytest.raises(AssertionError, match="target did not become visible"):
                engine.expect_visible(output, timeout_ms=550)
            engine.eval_js("""() => {
                setTimeout(()=>document.querySelector("output").hidden=false,350)
            }""")
            engine.expect_visible(output, timeout_ms=3000)
            engine.eval_js("""() => {
                const el = document.querySelector("output")
                document.body.append(el.cloneNode(true))
            }""")
            with pytest.raises(Error, match="strict mode violation"):
                engine.expect_visible(output, timeout_ms=1000)
        engine.expect_text(output, "Decoy")
    finally:
        engine.stop()


def test_live_text_must_be_visible_exact_and_unambiguous():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    output = Target("testid", "state")
    engine.start()
    try:
        engine.eval_js("""() => {
            document.body.innerHTML='<output data-testid="state">45</output><output hidden data-testid="state">4</output>'
        }""")
        with pytest.raises(AssertionError, match="expected text"):
            engine.expect_text(output, "4", timeout_ms=550)
        engine.eval_js("""() => {
            document.querySelectorAll("output").forEach(el=>{el.hidden=false;el.textContent="4"})
        }""")
        with pytest.raises(Error, match="strict mode violation"):
            engine.expect_text(output, "4", timeout_ms=1000)
        engine.eval_js("""() => {
            document.body.innerHTML='<output data-testid="state">45</output>';
            setTimeout(()=>document.querySelector("output").textContent="4", 350)
        }""")
        engine.expect_text(output, "4", timeout_ms=3000)
        engine.expect_text(output, "4", exact=False)
    finally:
        engine.stop()


def test_rendered_text_confirmation_has_only_the_original_budget(monkeypatch):
    p = Probe(monkeypatch, ready=985)

    def delayed(name, *, timeout):
        assert 14 <= timeout <= 16
        p.now += 20

    monkeypatch.setattr(p, "get_attribute", delayed)
    with pytest.raises(AssertionError, match="expected text"):
        p.check()
    assert len(p.engine._waits) == 1 and not p.engine._waits[0]["ok"]


def test_live_visible_container_cannot_prove_hidden_text():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    target = Target("testid", "state")
    engine.start()
    try:
        page = engine._require_page()
        page.set_content("""
            <output data-testid="state">Saved</output><iframe></iframe>
        """)
        with engine.frame(Target("css", "iframe")):
            engine.eval_js("""() => {
                document.body.innerHTML = '<div data-testid="state" style="min-height:24px">'
                    + '<span hidden>Saved</span></div>'
            }""")
            engine.expect_visible(target)
            with pytest.raises(AssertionError, match="expected text"):
                engine.expect_text(target, "Saved", timeout_ms=550)
            engine.eval_js("""() => {
                const child = document.querySelector("span");
                child.hidden = false;
                child.style.visibility = "hidden";
                child.insertAdjacentText("beforebegin", "Pending ");
            }""")
            with pytest.raises(AssertionError, match="expected text"):
                engine.expect_text(target, "Saved", exact=False, timeout_ms=300)
            engine.expect_text(target, "pending", exact=False)
            engine.eval_js("""() => {
                const child = document.querySelector("span");
                child.style.cssText = "opacity:0";
                child.parentElement.firstChild.remove();
            }""")
            with pytest.raises(AssertionError, match="expected text"):
                engine.expect_text(target, "Saved", timeout_ms=300)
            engine.eval_js("""() => {
                setTimeout(() => document.querySelector("span").style.opacity = "1", 180)
            }""")
            engine.expect_text(target, "Saved", timeout_ms=2000)
            assert engine.eval_js('()=>document.querySelector("span").style.opacity') == "1"
    finally:
        engine.stop()


def test_live_text_keeps_visible_fragments_and_treats_the_expected_value_as_data():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        page = engine._require_page()
        page.set_content("""
            <div id="state"><span>Sa</span>ved</div>
            <input id="button" type="submit" value="Saved">
            <svg><text id="svg" y="12">Saved</text></svg>
            <div id="host"></div>
        """)
        page.evaluate("""() => {
            document.querySelector("#host").attachShadow({mode:"open"}).innerHTML="<b>Saved</b>"
        }""")
        for selector in ("#state", "#button", "#svg", "#host"):
            engine.expect_text(Target("css", selector), "Saved", timeout_ms=1500)
        literal = 'OK >> "test" [1] (.*)'
        page.locator("#state").evaluate("(el,text)=>el.textContent=text", literal)
        engine.expect_text(Target("css", "#state"), literal, timeout_ms=1500)
    finally:
        engine.stop()


def test_existing_cdp_page_gets_the_rendered_text_selector_without_reloading():
    state = Target("css", "#state")

    def check_attached(endpoint):
        attached = PlaywrightCdpEngine(cdp_url=endpoint)
        attached.start()
        try:
            attached.expect_visible(state)
            with pytest.raises(AssertionError, match="expected text"):
                attached.expect_text(state, "Saved", timeout_ms=550)
            attached.eval_js("()=>document.querySelector('span').hidden=false")
            attached.expect_text(state, "Saved", timeout_ms=1500)
        finally:
            attached.stop()

    owner = PlaywrightCdpEngine(headed=False, debug_port=0)
    owner.start()
    try:
        page = owner._require_page()
        page.set_content('<div id="state" style="min-height:24px"><span hidden>Saved</span></div>')
        # Each synchronous Playwright driver needs its own event loop.
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(check_attached, owner.browser_manifest()["cdp_endpoint"]).result()
        assert page.context.pages == [page]
        owner.expect_text(state, "Saved", timeout_ms=1500)
    finally:
        owner.stop()


def test_substring_checks_rendered_fragments_and_keeps_contextual_case():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    target = Target("testid", "state")
    engine.start()
    try:
        page = engine._require_page()
        page.set_content("""
            <section data-testid="state">
                <span hidden>Order saved</span><span>Pending</span>
            </section>
        """)
        with pytest.raises(AssertionError, match="expected text"):
            engine.expect_text(target, "order saved", exact=False, timeout_ms=300)
        page.set_content("""
            <section data-testid="state">
                <b>ORDER</b>   <span>saved</span><i> today</i>
            </section>
        """)
        engine.expect_text(target, "order saved", exact=False, timeout_ms=1500)
        engine.expect_text(target, "TODAY", exact=False, timeout_ms=1500)
        with pytest.raises(AssertionError, match="expected text"):
            engine.expect_text(target, "today", timeout_ms=300)

        # Hidden punctuation makes the capital sigma word-final only in the
        # unfiltered DOM. Rendered next to another letter, it is medial.
        page.set_content('<section data-testid="state">ΟΣ<i hidden>!</i>Α</section>')
        with pytest.raises(AssertionError, match="expected text"):
            engine.expect_text(target, "ος", exact=False, timeout_ms=300)
    finally:
        engine.stop()


ROW = Target("css", 'li:has(strong:text-is("Wanted")) .status')


@pytest.mark.parametrize(
    "target,native,frame,first",
    [
        (ROW, True, False, 99),
        (ROW, False, False, 15),
        (ROW, True, True, 15),
        (Target("css", ROW.value, nth=0), True, False, 15),
        (Target("css", ROW.value, within=Target("testid", "list")), True, False, 15),
        (Target("css", 'li:has(strong:text("Wanted")) .status'), True, False, 15),
        (Target("css", "li .status"), True, False, 15),
        (Target("text", ROW.value), True, False, 15),
    ],
)
def test_only_measured_row_uses_one_initial_window(monkeypatch, target, native, frame, first):
    p = Probe(monkeypatch, ready=60)
    p.target = target
    p.engine._page = object()
    p.engine._scope = object() if frame else p.engine._page
    monkeypatch.setattr(playwright_cdp, "is_scan_css", lambda *_: native)
    monkeypatch.setattr(playwright_cdp, "text_collection", lambda *args: p)
    p.check()
    assert p.budgets == ([99] if first == 99 else [15, 85])
    assert len(p.filters) == len(p.engine._waits) == 1
    assert p.now == 60


@pytest.mark.parametrize(
    "ready,windows",
    [
        (150, [99, 240]),
        (350, [99, 240, 245]),
        (570, [99, 240, 245]),
        (600, [99, 240, 245, 250]),
    ],
)
def test_row_update_keeps_fast_polls_then_returns_to_normal(monkeypatch, ready, windows):
    p = Probe(monkeypatch, ready=ready)
    p.target = ROW
    monkeypatch.setattr(playwright_cdp, "is_scan_css", lambda *_: True)
    monkeypatch.setattr(playwright_cdp, "text_collection", lambda *args: p)
    p.check()
    assert p.budgets == windows
    assert len(p.filters) == len(p.engine._waits) == 1
    assert p.now == ready


def test_row_window_keeps_original_deadline_and_strict_errors(monkeypatch):
    p = Probe(monkeypatch, overhead=10)
    p.target = ROW
    monkeypatch.setattr(playwright_cdp, "is_scan_css", lambda *_: True)
    monkeypatch.setattr(playwright_cdp, "text_collection", lambda *args: p)
    with pytest.raises(AssertionError, match="expected text"):
        p.check(600)
    assert p.budgets[:-1] == [99, 240]
    assert p.budgets[-1] in (241, 242)
    assert 600 <= p.now <= 611
    p.budgets.clear()
    p.failure = Error("strict mode violation")
    with pytest.raises(Error, match="strict mode violation"):
        p.check()
    assert p.budgets == [99]


@pytest.mark.parametrize("trace,budget", [(True, 1200), (False, 499), (False, 1200)])
def test_row_wait_rejects_late_native_success(monkeypatch, trace, budget):
    p = Probe(monkeypatch)
    p.target = ROW
    p.engine._tracing = trace
    monkeypatch.setattr(playwright_cdp, "is_scan_css", lambda *_: True)
    monkeypatch.setattr(playwright_cdp, "text_collection", lambda *args: p)

    def complete_late(*, state, timeout):
        p.budgets.append(timeout)
        p.now = budget + 1

    monkeypatch.setattr(p, "wait_for", complete_late)
    with pytest.raises(AssertionError, match="expected text") as exc:
        p.check(budget)
    assert isinstance(exc.value.__cause__, PlaywrightTimeout)
    assert p.budgets == ([budget] if trace or budget < 500 else [99])
    assert len(p.engine._waits) == 1 and not p.engine._waits[0]["ok"]


def test_live_row_wait_rejects_neighbor_hidden_text_and_ambiguity(monkeypatch):
    from testence.engine import playwright_wait

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        page = engine.native_page()
        page.set_content("""<!doctype html><ul>
            <li><strong>Other</strong><span class=status>Ready</span></li>
            <li><strong>Wanted</strong><span class=status id=state><span hidden>Ready</span></span></li>
            </ul>""")
        probes = []
        original = engine._wait_for_node

        def observe(locator, state, timeout_ms, *, text):
            probes.append((timeout_ms, text))
            return original(locator, state, timeout_ms, text=text)

        monkeypatch.setattr(engine, "_wait_for_node", observe)
        with pytest.raises(AssertionError, match="expected text"):
            engine.expect_text(ROW, "Ready", timeout_ms=650)
        assert probes[0] == (99, True)
        page.evaluate("""() => {
            const state = document.querySelector('#state')
            state.textContent = 'Ready'
            state.after(state.cloneNode(true))
        }""")
        probes.clear()
        with pytest.raises(Error, match="strict mode violation"):
            engine.expect_text(ROW, "Ready", timeout_ms=1500)
        assert probes == [(99, True)]
        page.evaluate("""() => {
            const state = document.querySelector('#state')
            state.nextElementSibling.remove()
            state.textContent = 'Pending'
            setTimeout(() => { state.textContent = 'Ready' }, 160)
        }""")
        engine.expect_text(ROW, "Ready", timeout_ms=1500)
        assert page.locator("#state").inner_text() == "Ready"
    finally:
        engine.stop()


def _after_navigation(p, monkeypatch, *, native=True):
    page = SimpleNamespace(goto=lambda url, *, wait_until: None)
    p.engine._page = p.engine._scope = page
    p.engine.defer_render_probe = True
    p.engine.goto("http://127.0.0.1/form")
    p.engine.skip_render_probe()
    monkeypatch.setattr(playwright_cdp, "is_default_test_id", lambda *_: native)
    monkeypatch.setattr(playwright_cdp, "text_collection", lambda *args: p)


@pytest.mark.parametrize(
    "case,first",
    [
        ("direct", 99),
        ("custom", 15),
        ("frame", 15),
        ("nth", 15),
        ("within", 15),
        ("intervening", 15),
        ("reset", 15),
        ("failed", 15),
        ("css", 15),
    ],
)
def test_first_native_testid_text_after_goto_has_one_initial_window(monkeypatch, case, first):
    p = Probe(monkeypatch, ready=60)
    _after_navigation(p, monkeypatch, native=case != "custom")
    if case == "frame":
        p.engine._scope = object()
    if case == "nth":
        p.target = Target("testid", "state", nth=0)
    if case == "within":
        p.target = Target("testid", "state", within=Target("css", "section"))
    if case == "css":
        p.target = Target("css", "section")
    if case == "intervening":
        with p.engine._timed("click"):
            pass
    if case == "reset":
        p.engine.reset_taps()
    if case == "failed":
        p.engine._waits[-2]["ok"] = False
    p.check()
    assert p.budgets == ([99] if first == 99 else [15, 85])
    assert p.now == 60 and len(p.filters) == 1
    p.budgets.clear()
    p.ready = 120
    p.check()
    assert p.budgets == [15, 85] and p.now == 120 and len(p.filters) == 2


def test_first_text_window_keeps_deadline_and_strict_errors(monkeypatch):
    p = Probe(monkeypatch, overhead=10)
    _after_navigation(p, monkeypatch)
    with pytest.raises(AssertionError, match="expected text"):
        p.check(600)
    assert p.budgets[:-1] == [99, 99, 102, 250] and p.budgets[-1] in (10, 11)
    assert 600 <= p.now <= 611
    _after_navigation(p, monkeypatch)
    p.budgets.clear()
    p.failure = Error("strict mode violation")
    with pytest.raises(Error, match="strict mode violation"):
        p.check()
    assert p.budgets == [99]


@pytest.mark.parametrize("trace,budget", [(True, 1200), (False, 499), (False, 1200)])
def test_first_text_window_rejects_late_native_success(monkeypatch, trace, budget):
    p = Probe(monkeypatch)
    _after_navigation(p, monkeypatch)
    p.engine._tracing = trace

    def late(*, state, timeout):
        p.budgets.append(timeout)
        p.now = budget + 1

    monkeypatch.setattr(p, "wait_for", late)
    with pytest.raises(AssertionError, match="expected text") as exc:
        p.check(budget)
    assert isinstance(exc.value.__cause__, PlaywrightTimeout)
    assert p.budgets == ([budget] if trace or budget < 500 else [99])
    assert not p.engine._waits[-1]["ok"]


def test_first_text_polls_without_native_backoff_through_the_second_window(monkeypatch):
    p = Probe(monkeypatch, ready=145)
    _after_navigation(p, monkeypatch)
    p.check()
    # Playwright 1.62 starts inserting 20 ms pauses at 100 ms. A brief
    # state inside this window can otherwise pass between native probes.
    assert p.budgets == [99, 99]
    assert p.now == 145
    assert len(p.filters) == 1
    assert [row["op"] for row in p.engine.wait_ledger()] == [
        "goto",
        "wait_until_rendered(skipped)",
        "expect_text",
    ]
