"""Cache only the required timer names, never an attempt's observed work."""

from unittest.mock import patch

import pytest

from testence import metrics
from testence import timing_workload as workload
from testence.evidence.reconcile import reconcile_events
from tests.test_engine_timing_gaps import ENGINE, aligned, build, expect_gap, timers
from tests.test_timing_selection import compare
from tests.test_timing_workload import write_run


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    root = tmp_path_factory.mktemp("timer-signatures")
    raw = metrics.read_raw_run(write_run(root, "base", waits=[{"click": 2}] * 2))
    return raw, reconcile_events(raw)


@pytest.mark.parametrize("method", ["click", "fill", "expect_enabled", "expect_disabled"])
def test_one_lookup_per_signature_still_counts_every_call_in_every_attempt(saved, method):
    names = (method,) if method in ("click", "fill") else ("expect_visible", method, "is_visible")
    with patch.object(workload, "_timer_names", wraps=workload._timer_names) as lookup:
        valid = build(saved, method, [timers(*(names * 2))] * 2, repeats=True)
        assert lookup.call_count == 1
        aligned(valid)
        short = build(saved, method, [timers(*(names * 3)), timers(*names)], repeats=True)
        assert lookup.call_count == 2
        expect_gap(short, dict.fromkeys(names, 1))
        aligned(valid)


def mixed(saved, first, second, *, weak=None, failed=None, summaries=None):
    raw, events = saved
    rows = []
    for event in events:
        kind = event["kind"]
        if kind in ("step.start", "step.end"):
            i = int(event["step"])
            meta = (first, second)[i]
            method = meta.get("method", "click")
            op = {
                "method": method,
                "producer": f"testence.dsl.steps.Actions.{method}",
                "engine_type": ENGINE,
                **meta,
            }
            op["dispatch"] = "not_called" if kind == "step.start" else "returned"
            event = dict(event, operation=op)
            if weak == i and kind == "step.start":
                event["weakenings"] = ["fast-actionability"]
            if failed == i and kind == "step.end":
                event["status"] = "fail"
        elif kind == "test.waits":
            if summaries is None:
                continue
            event = dict(event, **summaries[int(event["variant_id"])])
        rows.append(event)
    return workload.describe(raw, rows)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    "different",
    [
        {"producer": "private-adapter"},
        {"engine_type": "private-browser"},
        {"method": "private-untracked"},
    ],
)
def test_first_occurrence_does_not_decide_another_producer_or_engine(saved, reverse, different):
    ops = (different, {}) if reverse else ({}, different)
    expect_gap(mixed(saved, *ops), {"click": 2})
    aligned(mixed(saved, *ops, summaries=[timers("click")] * 2))


@pytest.mark.parametrize("index", [0, 1])
def test_weakened_action_cannot_supply_or_suppress_the_strict_requirement(saved, index):
    work = mixed(saved, {}, {}, weak=index)
    assert "non_strict_step" in work["issues"]
    expect_gap(work, {"click": 2})
    fast = mixed(saved, {}, {}, weak=index, summaries=[timers("click(fast)")] * 2)
    expect_gap(fast, {"click": 2})


@pytest.mark.parametrize("index", [0, 1])
def test_failed_step_with_returned_dispatch_is_separate(saved, index):
    expect_gap(mixed(saved, {}, {}, failed=index), {"click": 2})


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("missing", ["select", "select_label"])
def test_mixed_selection_requires_both_timers_and_retains_order(saved, reverse, missing):
    value = dict(method="select", by="value")
    label = dict(method="select", by="label")
    ops = (value, label) if reverse else (label, value)
    other = "select_label" if missing == "select" else "select"
    expect_gap(mixed(saved, *ops, summaries=[timers(other, other)] * 2), {missing: 2})
    full = [timers("select", "select_label")] * 2
    before = mixed(saved, *ops, summaries=full)
    after = mixed(saved, *reversed(ops), summaries=full)
    aligned(before)
    aligned(after)
    assert compare(before, after)["differences"] == ["operations"]


@pytest.mark.parametrize("same", [True, False])
def test_context_reuse_changes_digest_but_never_timer_requirements(saved, same):
    a = {"browser_context": "private-first"}
    b = a if same else {"browser_context": "private-second"}
    with patch.object(workload, "_timer_names", wraps=workload._timer_names) as lookup:
        candidate = mixed(saved, a, b)
        assert lookup.call_count == 1
    expect_gap(candidate, {"click": 4})
    baseline = mixed(saved, a, a)
    assert (baseline["operations"] == candidate["operations"]) is same
