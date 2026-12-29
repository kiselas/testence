"""An outcome needs a complete confirmation. A wake or partial read cannot win."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error

from testence.engine import Target, outcome_snapshot, playwright_cdp

UNKNOWN = "outcome unobserved within 100 ms; no silent rejection established"
OUTCOMES = {key: Target("css", f"#{key}", nth=0) for key in ("saved", "error", "pending")}


def setup_wait(monkeypatch, traced):
    engine = playwright_cdp.PlaywrightCdpEngine()
    engine._tracing = traced
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: clock.now / 1000))
    monkeypatch.setattr(engine, "_outcome_probe", Mock(return_value=object()))
    monkeypatch.setattr(engine, "_wait_for_visibility", Mock())
    monkeypatch.setattr(
        engine, "_require_page", Mock(side_effect=AssertionError("unexpected pause"))
    )
    return engine, clock


def check_ledger(engine, ok=False):
    (wait,) = engine.wait_ledger()
    assert wait["op"] == "wait_for_outcome" and wait["ok"] is ok


@pytest.mark.parametrize("traced", [False, True])
@pytest.mark.parametrize("at", [100, 101])
@pytest.mark.parametrize("after", [0, 1, 2])
@pytest.mark.parametrize("when", ["lookup", "read"])
@pytest.mark.parametrize("visible", [False, True])
def test_incomplete_scan_cannot_start_another_call_or_choose_a_winner(
    monkeypatch, traced, at, after, when, visible
):
    engine, clock = setup_wait(monkeypatch, traced)
    lookups: list[Target] = []
    reads: list[Target] = []

    def locate(target):
        index = len(lookups)
        lookups.append(target)
        if index == after and when == "lookup":
            clock.now = at

        def read():
            reads.append(target)
            if index == after and when == "read":
                clock.now = at
            return visible and index == 0

        return SimpleNamespace(is_visible=read)

    monkeypatch.setattr(engine, "_locate", locate)
    complete = after == 2 and when == "read"
    if complete and at == 100 and visible:
        assert engine.wait_for_outcome(OUTCOMES, 100) == "saved"
        check_ledger(engine, True)
    else:
        with pytest.raises(AssertionError, match=UNKNOWN):
            engine.wait_for_outcome(OUTCOMES, 100)
        check_ledger(engine)
    assert lookups == list(OUTCOMES.values())[: after + 1]
    assert reads == lookups[: after + int(when == "read")]


@pytest.mark.parametrize("traced", [False, True])
@pytest.mark.parametrize("when", ["read", "lookup"])
@pytest.mark.parametrize("at", [100, 101])
def test_a_known_conflict_survives_an_interrupted_scan(monkeypatch, traced, when, at):
    engine, clock = setup_wait(monkeypatch, traced)
    reads = []

    def locate(target):
        if target == OUTCOMES["pending"] and when == "lookup":
            clock.now = at

        def read():
            reads.append(target)
            if target == OUTCOMES["error"] and when == "read":
                clock.now = at
            return True

        return SimpleNamespace(is_visible=read)

    monkeypatch.setattr(engine, "_locate", locate)
    with pytest.raises(AssertionError, match="conflicting outcomes visible") as error:
        engine.wait_for_outcome(OUTCOMES, 100)
    assert str(error.value).endswith("['saved', 'error']")
    assert reads == list(OUTCOMES.values())[:2]
    check_ledger(engine)


@pytest.mark.parametrize("traced", [False, True])
@pytest.mark.parametrize("strict", [False, True])
def test_already_dispatched_read_preserves_the_error(monkeypatch, traced, strict):
    engine, clock = setup_wait(monkeypatch, traced)

    def read():
        clock.now = 101
        raise Error("strict mode violation" if strict else "Page closed")

    monkeypatch.setattr(engine, "_locate", lambda _: SimpleNamespace(is_visible=read))
    monkeypatch.setattr(engine, "describe_matches", lambda _: "two controls")
    with pytest.raises(
        AssertionError if strict else Error,
        match="outcome 'saved' is ambiguous" if strict else "Page closed",
    ):
        engine.wait_for_outcome(OUTCOMES, 100)
    check_ledger(engine)


@pytest.mark.parametrize("at", [100, 101])
@pytest.mark.parametrize(
    "flags,reason",
    [(None, UNKNOWN), ("v0", UNKNOWN), ("v0,v1", "conflicting outcomes"), ("d1", "ambiguous")],
)
def test_wake_at_cutoff_cannot_launch_confirmation(monkeypatch, at, flags, reason):
    engine, clock = setup_wait(monkeypatch, False)
    if flags:
        scope = Mock()
        monkeypatch.setattr(engine, "_scope", scope)
        monkeypatch.setattr(engine, "_outcome_scope", lambda _: scope)
        query = outcome_snapshot.Query(scope, tuple(OUTCOMES.items()), Mock(), Mock())
        monkeypatch.setattr(outcome_snapshot, "prepare", lambda *a, **k: query)

    def wake(signal, ms, state, *, outcome):
        assert outcome and ms == 100 and state == "attached"
        if flags:
            signal.flags = flags
        clock.now = at

    monkeypatch.setattr(engine, "_wait_for_visibility", wake)
    scan = Mock()
    monkeypatch.setattr(engine, "visible_outcomes", scan)
    with pytest.raises(AssertionError, match=reason):
        engine.wait_for_outcome(OUTCOMES, 100)
    scan.assert_not_called()
    check_ledger(engine)


@pytest.mark.parametrize("spent", [0, 60])
@pytest.mark.parametrize("lookup", [0, 3, 39, 40, 45, 50, 75, 100, 101])
def test_trace_poll_uses_only_the_unspent_interval(monkeypatch, spent, lookup):
    engine, clock = setup_wait(monkeypatch, True)
    scans, pauses = [], []

    def scan(outcomes, *, deadline):
        assert deadline == 0.1
        scans.append(clock.now)
        if len(scans) == 1:
            clock.now = spent
            return []
        return ["error"]

    def wait(ms):
        pauses.append(ms)
        clock.now = round(clock.now + ms, 6)

    def page():
        clock.now += lookup
        return SimpleNamespace(wait_for_timeout=wait)

    monkeypatch.setattr(engine, "visible_outcomes", scan)
    monkeypatch.setattr(engine, "_require_page", page)
    next_scan = max(spent + lookup, min(spent + 50, 100))
    if next_scan < 100:
        assert engine.wait_for_outcome(OUTCOMES, 100) == "error"
        assert scans == [0, next_scan]
        check_ledger(engine, True)
    else:
        with pytest.raises(AssertionError, match=UNKNOWN):
            engine.wait_for_outcome(OUTCOMES, 100)
        assert scans == [0]
        check_ledger(engine)
    delay = next_scan - spent - lookup
    assert pauses == pytest.approx([delay] if delay else [])


def test_precondition_without_a_deadline_still_checks_every_name(monkeypatch):
    engine, clock = setup_wait(monkeypatch, False)
    reads = []

    def locate(target):
        def read():
            reads.append(target)
            clock.now += 4000
            return target != OUTCOMES["error"]

        return SimpleNamespace(is_visible=read)

    monkeypatch.setattr(engine, "_locate", locate)
    assert engine.visible_outcomes(OUTCOMES) == ["saved", "pending"]
    assert reads == list(OUTCOMES.values())
