"""Compatibility boundary for the handle-free Playwright text candidate."""

from types import SimpleNamespace

import pytest
from playwright.sync_api import Error

from testence.engine import playwright_cdp, playwright_wait


class Candidate:
    def __init__(self):
        self.public = []
        self.requests = []
        self.frame = SimpleNamespace(_channel=SimpleNamespace(send=self.send), _timeout=lambda x: x)
        self._impl_obj = SimpleNamespace(_selector='text="literal >> value"', _frame=self.frame)

    def send(self, command, timeout, params):
        self.requests.append((command, timeout, params))
        return object()

    def _sync(self, request):
        assert request is not None

    def wait_for(self, **kwargs):
        self.public.append(kwargs)


@pytest.fixture
def candidate(monkeypatch):
    monkeypatch.setattr(playwright_wait, "Locator", Candidate)
    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    return Candidate()


def test_candidate_wait_preserves_exact_protocol_selector_and_frame_timeout(candidate):
    playwright_wait.wait_text_candidate(candidate, 15)
    assert candidate.requests == [
        (
            "waitForSelector",
            candidate.frame._timeout,
            {
                "selector": 'text="literal >> value"',
                "timeout": 15,
                "state": "visible",
                "strict": True,
                "omitReturnValue": True,
            },
        ),
    ]
    assert candidate.public == []


@pytest.mark.parametrize("reason", ["version", "channel", "wrapper", "selector"])
def test_incompatible_bindings_keep_the_public_wait_before_dispatch(candidate, monkeypatch, reason):
    if reason == "version":
        monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.1")
    elif reason == "channel":
        del candidate.frame._channel
    elif reason == "wrapper":

        class Wrapped(Candidate):
            pass

        candidate = Wrapped()
    else:
        candidate._impl_obj._selector = None
    playwright_wait.wait_text_candidate(candidate, 250)
    assert candidate.public == [{"state": "visible", "timeout": 250}]
    assert not candidate.requests


def test_rejected_command_never_replays_via_public_wait(candidate, monkeypatch):
    def fail(_):
        raise Error("strict mode violation")

    monkeypatch.setattr(candidate, "_sync", fail)
    with pytest.raises(Error, match="strict mode violation"):
        playwright_wait.wait_text_candidate(candidate, 15)
    assert len(candidate.requests) == 1
    assert not candidate.public


@pytest.mark.parametrize(
    "trace,budget,text", [(True, 1000, True), (False, 350, True), (False, 1000, False)]
)
def test_trace_short_wait_and_plain_visibility_stay_public(candidate, trace, budget, text):
    engine = playwright_cdp.PlaywrightCdpEngine()
    engine._tracing = trace
    engine._wait_for_visibility(candidate, budget, text=text)
    assert not candidate.requests
    assert candidate.public == [{"state": "visible", "timeout": budget if text else 100}]


@pytest.mark.parametrize("outcome,window", [(False, 250), (True, 245)])
def test_outcome_signal_only_changes_late_polls_within_one_deadline(monkeypatch, outcome, window):
    engine = playwright_cdp.PlaywrightCdpEngine()
    elapsed = 0
    waits = []

    def probe(locator, state, ms, *, text):
        nonlocal elapsed
        assert state == "attached" and not text
        waits.append(ms)
        elapsed += ms
        raise playwright_cdp.PlaywrightTimeoutError("absent")

    clock = SimpleNamespace(monotonic=lambda: elapsed / 1000)
    monkeypatch.setattr(playwright_cdp, "time", clock)
    monkeypatch.setattr(engine, "_wait_for_node", probe)
    with pytest.raises(playwright_cdp.PlaywrightTimeoutError, match="absent"):
        engine._wait_for_visibility(object(), 2000, "attached", outcome=outcome)
    assert waits[:-1] == [100] * 3 + [window] + [250] * 5
    assert 2000 <= elapsed <= 2001  # ceil of the remaining fractional millisecond


def test_fingerprint_optimization_requires_the_audited_default_selector(candidate, monkeypatch):
    candidate._impl_obj._selector = 'internal:testid=[data-testid="save"s]'
    assert playwright_wait.is_default_test_id(candidate, "save")
    assert not playwright_wait.is_default_test_id(candidate, "Save")
    candidate._impl_obj._selector = 'internal:testid=[data-app="save"s]'
    assert not playwright_wait.is_default_test_id(candidate, "save")
    candidate._impl_obj._selector = 'internal:testid=[data-testid="save"s]'
    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.1")
    assert not playwright_wait.is_default_test_id(candidate, "save")


@pytest.mark.parametrize("kind", ["direct", "older", "wrapper", "error"])
def test_visibility_filter_preserves_scope_and_never_replays_errors(monkeypatch, kind):
    calls = []

    class Binding:
        def filter(self, *, visible):
            calls.append(visible)
            if kind == "error":
                raise Error("selector failed")
            return self

        def locator(self, selector):
            calls.append(selector)
            return self

    class Wrapper(Binding):
        pass

    monkeypatch.setattr(playwright_wait, "Locator", Binding)
    monkeypatch.setattr(playwright_wait, "_VISIBLE_FILTER", kind != "older")
    target = Wrapper() if kind == "wrapper" else Binding()
    if kind == "error":
        with pytest.raises(Error, match="selector failed"):
            playwright_wait.visible_only(target)
    else:
        assert playwright_wait.visible_only(target) is target
    assert calls == ([":scope:visible"] if kind in {"older", "wrapper"} else [True])


@pytest.mark.parametrize("text", [False, True])
@pytest.mark.parametrize("budget", [2100, 4750, 7250, 10000, 30000])
def test_fixed_backoff_limits_late_gaps_and_keeps_a_total_budget(monkeypatch, text, budget):
    engine = playwright_cdp.PlaywrightCdpEngine()
    monkeypatch.setattr(playwright_wait, "_driver_version", "1.49.0")
    monkeypatch.setattr(playwright_wait, "Locator", Candidate)
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now / 1000))
    calls = []

    def miss(locator, state, timeout_ms, **kwargs):
        assert state == "visible" and kwargs["text"] is text
        assert timeout_ms > 0
        calls.append(timeout_ms)
        clock.now += timeout_ms
        raise playwright_cdp.PlaywrightTimeoutError("absent")

    monkeypatch.setattr(engine, "_wait_for_node", miss)
    with pytest.raises(playwright_cdp.PlaywrightTimeoutError):
        engine._wait_for_visibility(Candidate(), budget, text=text)
    early = ([15, 85] if text else [100]) + [100, 100] + [250] * 6
    assert calls[: len(early)] == early
    late = calls[len(early) :]
    assert len(late) <= 22 and late[:-1] == [375] * (len(late) - 1)
    if budget <= 10000:
        assert late[-1] <= 375
    else:
        assert len(late) == 22
    assert budget <= clock.now <= budget + 1


def test_live_visibility_filter_matches_scope_in_shadow_and_excludes_hidden_ancestor():
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        page = engine._require_page()
        page.set_content("""<div hidden><span data-testid="item">Decoy</span></div>
            <main></main><script>
            const root = document.querySelector("main").attachShadow({mode:"open"});
            root.innerHTML = '<div style="display:contents" data-testid="item"><b>Saved</b></div>';
            </script>""")
        loc = page.get_by_test_id("item")
        assert loc.count() == 2
        filtered = playwright_wait.visible_only(loc)
        assert (
            filtered.all_text_contents()
            == loc.locator(":scope:visible").all_text_contents()
            == ["Saved"]
        )
        page.evaluate("document.querySelector('main').hidden = true")
        assert filtered.count() == 0
    finally:
        engine.stop()


@pytest.mark.parametrize(
    ("selector", "scope", "allowed"),
    [
        ("input.qty", None, True),
        ("#qty", "section.panel", True),
        (".n.amount", "form#order.ready", True),
        ("input[type=text]", None, False),
        ('input[type="text"]', None, False),
        ("input:visible", None, False),
        ("input", ":scope", False),
        ("input", ".row .cell", False),
        ("input", "", False),
        ("input,textarea", None, False),
        ("input", "a >> b", False),
        ("input >> nth=1", None, False),
        ("#row input", None, False),
        ("css=input", None, False),
    ],
)
def test_atomic_field_needs_the_exact_native_compound(
    candidate, monkeypatch, selector, scope, allowed
):
    path = selector if scope is None else f"{scope} >> {selector}"
    candidate._impl_obj._selector = path
    assert playwright_wait.is_field_css(candidate, selector, scope) is allowed
    candidate._impl_obj._selector = path + " >> nth=0"
    assert not playwright_wait.is_field_css(candidate, selector, scope)
    candidate._impl_obj._selector = path
    monkeypatch.setattr(playwright_wait, "_driver_version", "other")
    assert not playwright_wait.is_field_css(candidate, selector, scope)
