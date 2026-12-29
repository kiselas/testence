"""An upload can clear the picker. Compare only the recorded mode and wait."""

import pytest

from tests import test_engine_timing_gaps as timer_checks
from tests.test_engine_timing_gaps import aligned, build, expect_gap, timers
from tests.test_timing_changes import result
from tests.test_timing_dispatch import edges, sample, summary
from tests.test_timing_dispatch import saved as saved
from tests.test_timing_selection import compare

timer_run = timer_checks.saved


def test_picker_clear_and_selection_are_not_interchangeable(saved):
    select = edges("upload", has_paths=True)
    clear = edges("upload", has_paths=False)
    before = summary(saved, select, clear)
    after = summary(saved, clear, select)
    assert not before["issues"] and not after["issues"]
    assert compare(before, before)["wall_change_pct"] == -50
    assert compare(before, after)["wall_change_pct"] is None
    assert result(sample(select), sample(select))["matched"] == 1
    assert result(sample(select), sample(clear))["matched"] == 0


@pytest.mark.parametrize("side", [0, 1, 2])
@pytest.mark.parametrize("value", [False, True])
@pytest.mark.parametrize("fault", ["absent", "int", "null", "other"])
def test_mode_must_be_boolean_on_both_edges_even_after_a_valid_upload(saved, side, value, fault):
    valid = edges("upload", has_paths=value)
    bad = edges("upload", has_paths=value)
    for i, op in enumerate(bad):
        if i != side and side != 2:
            continue
        if fault == "absent":
            del op["has_paths"]
        else:
            op["has_paths"] = {"int": int(value), "null": None, "other": not value}[fault]
    if fault == "other" and side == 2:
        assert (
            compare(summary(saved, valid, valid), summary(saved, valid, bad))["wall_change_pct"]
            is None
        )
    else:
        work = summary(saved, valid, bad)
        assert "invalid_operations" in work["issues"]
        assert compare(work, work)["wall_change_pct"] is None
        assert result(sample(bad), sample(bad))["matched"] == 0


@pytest.mark.parametrize("selected", [False, True])
def test_one_missing_picker_timer_blocks_the_comparison(timer_run, selected):
    good = timers("upload")
    aligned(build(timer_run, "upload", [good, good], has_paths=selected))
    expect_gap(build(timer_run, "upload", [None, good], has_paths=selected), {"upload": 1})
