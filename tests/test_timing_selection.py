"""An identical caption and locator cannot turn label selection into value selection."""

import json

import pytest

from testence.evidence.reconcile import reconcile_events
from testence.metrics import read_raw_run
from testence.timing_changes import ComparedSteps
from testence.timing_workload import comparison, describe
from tests.test_timing_changes import pair, result
from tests.test_timing_workload import write_run


@pytest.fixture
def saved(tmp_path):
    raw = read_raw_run(write_run(tmp_path, "same"))
    return raw, reconcile_events(raw)


def selected(start, end):
    return [dict(start, kind="step.start"), dict(end, kind="step.end")]


def steps(opening, closing):
    start, end = pair(method="select")
    start["operation"].update(opening)
    end["operation"].update(closing)
    index = ComparedSteps()
    index.add(start, end, 2.5)
    return index, selected(start, end)


def report(saved, modes):
    raw, events = saved
    # Keep both the locator and the intent constant across all variants.
    rows = []
    for event in events:
        if event["kind"] in ("step.start", "step.end") and event["step"] == "0":
            patch = modes[int(event["variant_id"])][int(event["kind"] == "step.end")]
            event = dict(
                event,
                target="private-locator",
                intent="private-caption",
                operation=patch["operation"],
            )
        rows.append(event)
    return describe(raw, rows)


def compare(a, b):
    data = comparison({"workload": a, "wall_ms": 1000}, {"workload": b, "wall_ms": 500})
    assert "private-" not in json.dumps(data)
    return data


@pytest.mark.parametrize("by", ["label", "value"])
def test_mode_switch_between_variants_with_equal_totals(saved, by):
    other = "value" if by == "label" else "label"
    first, a = steps({"by": by}, {"by": by})
    second, b = steps({"by": other}, {"by": other})
    assert result(first, first)["matched"] == 1
    assert result(first, second)["matched"] == 0
    before, after = report(saved, [a, b]), report(saved, [b, a])
    assert not before["issues"] and not after["issues"]
    assert compare(before, before)["wall_change_pct"] == -50
    changed = compare(before, after)
    assert changed["differences"] == ["operations"]
    assert changed["wall_change_pct"] is None


@pytest.mark.parametrize("side", [0, 1, 2])
@pytest.mark.parametrize("bad", [{}, {"by": None}, {"by": []}, {"by": "private-other"}])
def test_bad_modes_withhold_the_percentage_even_on_self_comparison(saved, side, bad):
    good = {"by": "label"}
    malformed, a = steps(bad if side != 1 else good, bad if side != 0 else good)
    _, b = steps(good, good)
    assert result(malformed, malformed)["matched"] == 0
    work = report(saved, [a, b])
    assert "invalid_operations" in work["issues"]
    assert compare(work, work)["wall_change_pct"] is None


@pytest.mark.parametrize("replacement", [{"by": "value"}, {"method": "fill"}])
@pytest.mark.parametrize("reverse", [True, False])
def test_mixed_selection_boundaries_do_not_form_a_matching_step(saved, replacement, reverse):
    good = {"by": "label"}
    patches = (good, replacement) if reverse else (replacement, good)
    malformed, a = steps(*patches)
    _, b = steps(good, good)
    assert result(malformed, malformed)["matched"] == 0
    work = report(saved, [a, b])
    assert "invalid_operations" in work["issues"]
    assert compare(work, work)["wall_change_pct"] is None
