"""Visible field reads, pauses and replies share the same deadline."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error

from testence.assurance import ui_steps
from testence.engine import secondary_waits
from tests.test_field_sample import BIND, FIELD, FP, PRIVATE, actions
from tests.test_state_budget import setup_clock
from tests.test_visibility_probes import complete_wait_row, observed, payload


@pytest.mark.parametrize(
    ("costs", "pauses"),
    [
        ([], []),
        ([0], [15]),
        ([3], [12]),
        ([15], []),
        ([25, 4], [11]),
        ([14, 15, 16], [1]),
        ([20] * 6 + [5], [25]),
        ([5] * 22, [10] * 6 + [25] * 3 + [55] * 2 + [115] * 11),
    ],
)
def test_overlap_only_the_current_read_and_never_replay_input(monkeypatch, costs, pauses):
    engine, clock, locator, page, _ = setup_clock(monkeypatch, limit=5000)
    replies = iter(costs)

    def read(script, value):
        assert script == engine._VISIBLE_VALUE_SAMPLE and value == PRIVATE
        elapsed = next(replies, None)
        if elapsed is None:
            clock.now += 2
            return ["matched", FP]
        clock.now += elapsed
        return "different"

    def wait(ms):
        clock.now += ms + 3

    locator.evaluate_all.side_effect = read
    page.wait_for_timeout.side_effect = wait
    ex, events = actions(engine)
    ex.expect_value(FIELD, PRIVATE, **BIND)
    assert ui_steps(events)["days"] is events[0]
    assert events[-1]["fingerprint"] == FP and events[1]["outcome"] == "passed"
    assert locator.evaluate_all.call_count == len(costs) + 1
    assert [c.args[0] for c in page.wait_for_timeout.call_args_list] == pytest.approx(pauses)
    (entry,) = engine.wait_ledger()
    paused = sum(pauses) + 3 * len(pauses)
    assert entry["ms"] == sum(costs) + paused + 2
    assert entry["field_probes"] == (len(costs), 0, len(pauses), paused * 1000, 0)
    assert "state_probes" not in entry
    assert PRIVATE not in json.dumps([events, entry])
    report = complete_wait_row([observed(payload(entry))])
    state = report["state_probes"]["expect_value"]
    assert state["repeated"] == int(bool(costs)) and state["visible_fields"] == 1
    assert state["mismatches"] == len(costs) and state["pause_ms"] == paused


@pytest.mark.parametrize(
    "reason", ["late", "pause", "ambiguous", "unsupported", "transport", "rewrite"]
)
def test_failed_field_wait_cannot_publish_probe_counters(monkeypatch, reason):
    engine, clock, locator, page, _ = setup_clock(monkeypatch, limit=50)

    def read(*args):
        if locator.evaluate_all.call_count == 1:
            clock.now = 45 if reason == "late" else 3
            return "hidden"
        if reason == "late":
            clock.now = 51
        if reason == "transport":
            raise Error("closed")
        return reason if reason in ("ambiguous", "unsupported") else "matched"

    def wait(ms):
        assert ms == pytest.approx(12)
        clock.now = 51 if reason == "pause" else clock.now + ms

    if reason == "rewrite":
        monkeypatch.setattr(
            engine, "_response_rewrites", SimpleNamespace(check=Mock(side_effect=Error("rewrite")))
        )
    locator.evaluate_all.side_effect = read
    page.wait_for_timeout.side_effect = wait
    with pytest.raises(Error if reason in ("transport", "rewrite") else AssertionError):
        engine.expect_visible_value(FIELD, PRIVATE)
    assert locator.evaluate_all.call_count == (1 if reason == "pause" else 2)
    assert page.wait_for_timeout.call_count == int(reason != "late")
    (entry,) = engine.wait_ledger()
    assert not entry["ok"] and "field_probes" not in entry and "confirmation" not in entry


def test_last_pause_only_gets_the_remaining_budget(monkeypatch):
    engine, clock, locator, page, _ = setup_clock(monkeypatch, lookup=0, limit=10)

    def read(*_):
        clock.now = 6
        return "missing"

    locator.evaluate_all.side_effect = read
    page.wait_for_timeout.side_effect = lambda ms: setattr(clock, "now", clock.now + ms)
    with pytest.raises(AssertionError, match="missing"):
        engine.expect_visible_value(FIELD, PRIVATE)
    assert page.wait_for_timeout.call_args.args[0] == pytest.approx(4)
    locator.evaluate_all.assert_called_once()


def mixed():
    legacy = dict(op="expect_value", detail=PRIVATE, ok=True, ms=20.0)
    field = dict(legacy, field_probes=(1, 0, 1, 16000, 0))
    plain = dict(legacy, state_probes=(0, 1, 1, 13000, 1))
    return legacy, field, plain


def test_distinct_paths_use_one_success_budget_across_secondary_sessions():
    legacy, field, plain = mixed()
    other = secondary_waits.summary(field)
    assert other["field_probes"] == field["field_probes"] and PRIVATE not in json.dumps(other)
    a = complete_wait_row([observed(payload(legacy, field, plain, other))])
    b = complete_wait_row([observed(payload(plain, other)), observed(payload(legacy, field))])
    assert a == b
    assert a["state_probes"]["expect_value"] == dict(
        measured=3,
        unmeasured=1,
        visible_fields=2,
        repeated=3,
        mismatches=2,
        timeouts=1,
        pauses=3,
        pause_ms=45,
        native=1,
    )


@pytest.mark.parametrize(
    "reason", ["count", "duration", "wrong_op", "native", "timeout", "repeat", "unknown"]
)
def test_corrupt_field_partition_cannot_borrow_ordinary_totals(reason):
    _, field, plain = mixed()
    raw = payload(field, plain)
    group = raw["by_op"]["expect_value"]
    stats = group["field_probes"]
    if reason == "count":
        stats["measured"] = 2
    elif reason == "duration":
        stats["pause_us"] = 28000
    elif reason == "wrong_op":
        raw["by_op"]["expect_enabled"] = raw["by_op"].pop("expect_value")
    else:
        stats[{"timeout": "timeouts", "repeat": "repeated"}.get(reason, reason)] = (
            0 if reason == "repeat" else 1
        )
    report = complete_wait_row([observed(raw)])
    assert report["ok"]["n"] == 2 and "state_probes" not in report


@pytest.mark.parametrize(
    "change",
    [
        dict(state_probes=(0, 0, 0, 0, 1)),
        dict(op="expect_checked"),
        dict(field_probes=(1, 0, 1, 5000, 1)),
        dict(field_probes=(0, 1, 1, 5000, 0)),
        dict(field_probes=(0, 0, 0, True, 0)),
    ],
)
def test_ambiguous_or_malformed_field_metadata_does_not_cross_sessions(change):
    _, field, _ = mixed()
    entry = {**field, **change}
    other = secondary_waits.summary(entry)
    assert "state_probes" not in other and "field_probes" not in other
    assert "state_probes" not in complete_wait_row([observed(payload(entry))])
