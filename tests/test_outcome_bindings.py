"""Do not combine a positive from one declaration with exclusions from another."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.engine import Target
from tests.test_outcome_budget import OUTCOMES, check_ledger, setup_wait

CHANGED = "outcome scope or declaration changed during observation"
CHANGES = ["scope", "replace", "order", "remove"]


def change(engine, states, kind):
    if kind == "scope":
        engine._scope = object()
    elif kind == "replace":
        states["error"] = Target("css", "#unrelated")
    elif kind == "remove":
        del states["error"]
    else:
        states["saved"] = states.pop("saved")


@pytest.mark.parametrize("kind", CHANGES)
@pytest.mark.parametrize("when", ["lookup", "positive", "last"])
@pytest.mark.parametrize("path", ["before", "signal", "poll"])
def test_separate_readings_use_the_original_targets(monkeypatch, kind, when, path):
    engine, _ = setup_wait(monkeypatch, path == "poll")
    states = dict(OUTCOMES)
    reads: list[Target] = []

    def locate(target):
        if when == "lookup" and target == OUTCOMES["saved"]:
            change(engine, states, kind)

        def visible():
            reads.append(target)
            if (when == "positive" and len(reads) == 1) or (when == "last" and len(reads) == 3):
                change(engine, states, kind)
            return path != "before" and target == OUTCOMES["saved"]

        return SimpleNamespace(is_visible=visible)

    monkeypatch.setattr(engine, "_locate", locate)
    with pytest.raises(AssertionError, match=CHANGED):
        if path == "before":
            engine.preexisting_outcomes(states)
        else:
            engine.wait_for_outcome(states, 100)
    limit = {"lookup": 0, "positive": 1, "last": 3}[when] if kind == "scope" else 3
    assert reads == list(OUTCOMES.values())[:limit]
    if path != "before":
        check_ledger(engine)


@pytest.mark.parametrize("kind", CHANGES)
@pytest.mark.parametrize("when", ["prepare", "wake", "late", "timeout"])
def test_fallback_signal_cannot_rebind_the_confirmation(monkeypatch, kind, when):
    engine, clock = setup_wait(monkeypatch, False)
    states = dict(OUTCOMES)

    def prepare(outcomes):
        if when == "prepare":
            change(engine, states, kind)
        return object()

    def wake(*args, **kwargs):
        change(engine, states, kind)
        if when in ("late", "timeout"):
            clock.now = 101
        if when == "timeout":
            raise PlaywrightTimeout("expired")

    wait = Mock(side_effect=wake)
    scan = Mock(return_value=["saved"])
    monkeypatch.setattr(engine, "_outcome_probe", prepare)
    monkeypatch.setattr(engine, "_wait_for_visibility", wait)
    monkeypatch.setattr(engine, "visible_outcomes", scan)
    with pytest.raises(AssertionError, match=CHANGED):
        engine.wait_for_outcome(states, 100)
    assert wait.call_count == int(when != "prepare")
    scan.assert_not_called()
    check_ledger(engine)


@pytest.mark.parametrize("kind", CHANGES)
@pytest.mark.parametrize("when", ["prepare", "absent", "present"])
def test_bulk_precheck_cannot_clear_the_way_for_a_click(monkeypatch, kind, when):
    engine, _ = setup_wait(monkeypatch, False)
    engine._scope = engine._page = object()
    states = {name: Target("testid", name) for name in ("saved", "error", "a", "b", "c", "d")}

    def count():
        change(engine, states, kind)
        return int(when == "present")

    probe = Mock()
    probe.count.side_effect = count

    def prepare(outcomes):
        if when == "prepare":
            change(engine, states, kind)
        return probe

    scan = Mock(return_value=["saved"])
    monkeypatch.setattr(engine, "_outcome_probe", prepare)
    monkeypatch.setattr(engine, "visible_outcomes", scan)
    with pytest.raises(AssertionError, match=CHANGED):
        engine.preexisting_outcomes(states)
    assert probe.count.call_count == int(when != "prepare")
    scan.assert_not_called()


@pytest.mark.parametrize("kind", CHANGES)
@pytest.mark.parametrize("at", [50, 100])
def test_trace_timer_cannot_switch_context_between_scans(monkeypatch, kind, at):
    engine, clock = setup_wait(monkeypatch, True)
    states = dict(OUTCOMES)

    def wait(ms):
        assert ms == 50
        change(engine, states, kind)
        clock.now = at

    scan = Mock(side_effect=[[], ["saved"]])
    monkeypatch.setattr(engine, "visible_outcomes", scan)
    monkeypatch.setattr(engine, "_require_page", lambda: SimpleNamespace(wait_for_timeout=wait))
    with pytest.raises(AssertionError, match=CHANGED):
        engine.wait_for_outcome(states, 100)
    scan.assert_called_once()
    check_ledger(engine, False)


@pytest.mark.parametrize("poll", [True, False])
def test_a_fresh_result_in_the_same_scope_still_wins(monkeypatch, poll):
    engine, clock = setup_wait(monkeypatch, poll)
    engine._scope = object()
    states = dict(OUTCOMES)
    reads: list[Target] = []

    def locate(target):
        def read():
            reads.append(target)
            return len(reads) > 3 and target == OUTCOMES["error"]

        return SimpleNamespace(is_visible=read)

    def pause(ms):
        clock.now += ms

    monkeypatch.setattr(engine, "_locate", locate)
    monkeypatch.setattr(engine, "_require_page", lambda: SimpleNamespace(wait_for_timeout=pause))
    assert engine.wait_for_outcome(states, 100) == "error"
    assert reads == 2 * list(OUTCOMES.values())
    check_ledger(engine, True)
