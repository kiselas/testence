"""Projection must keep validated wait ledgers independent, including optional diagnostics."""

from collections.abc import Iterator
from copy import deepcopy
from typing import Any
from unittest.mock import patch

import pytest

from testence import timing_waits
from testence.timing_waits import WaitOutcomes, summarize_operations, wait_row


def _event() -> dict[str, Any]:
    entries: list[dict[str, Any]] = [
        {
            "op": "observe_together",
            "ms": 10,
            "ok": True,
            "condition": "mismatch",
            "row_samples": (4, 1, 1),
            "row_cost": (4, 1, 0, 2500, 7000),
        },
        {
            "op": "expect_value",
            "ms": 5,
            "ok": True,
            "field_probes": (1, 0, 1, 1000, 0),
            "confirmation": (5, 200),
        },
        {"op": "expect_visible", "ms": 2, "ok": True, "visibility_probes": (0, 0, 0)},
        {"op": "expect_text", "ms": 4, "ok": True, "text_probes": (0, 0, 0)},
        {"op": "expect_text", "ms": 3, "ok": False},
        {"op": "private label", "ms": 2},
    ]
    return {"by_op": summarize_operations(entries), "waited_ms": 26, "ops": 6}


def _sample() -> WaitOutcomes:
    sample = WaitOutcomes()
    sample.observe(_event())
    assert not sample.invalid
    return sample


@pytest.mark.parametrize("container", [list, tuple])
def test_one_accumulator_needs_no_counter_copies(container):
    sample = _sample()
    original = deepcopy(vars(sample))
    expected = wait_row(iter([sample]), complete=True)
    with patch.object(timing_waits, "Counter", side_effect=AssertionError("counter copy")):
        row = wait_row(container([sample]), complete=True)
    assert row is not None and row == expected
    assert row["ok"] == {"n": 4, "ms": 21}
    assert row["failed"] == {"n": 1, "ms": 3}
    assert row["by_op"]["other"]["unknown"] == {"n": 1, "ms": 2}
    assert "private label" not in repr(row)
    assert row["row_cost"]["reads"] == 5
    assert row["deadlines"]["expect_value"]["remaining_ms"] == 0.2
    assert row["together_conditions"]["mismatch"] == {"n": 1, "ms": 10}
    row["row_samples"].clear()
    row["state_probes"]["expect_value"].clear()
    row["deadlines"]["expect_value"].clear()
    row["by_op"]["expect_text"].clear()
    assert vars(sample) == original
    assert wait_row([sample], complete=True) == expected


@pytest.mark.parametrize(
    "op,field,hidden",
    [
        ("observe_together", "row_samples", {"row_samples", "row_cost"}),
        ("observe_together", "row_cost", {"row_cost"}),
        ("expect_value", "field_probes", {"state_probes"}),
        ("expect_value", "deadlines", {"deadlines"}),
        ("expect_visible", "visibility_probes", {"visibility_probes"}),
        ("expect_text", "text_probes", {"text_probes"}),
    ],
)
def test_invalid_optional_group_cannot_be_restored_by_merging(op, field, hidden):
    event = _event()
    event["by_op"][op][field] = {}
    damaged = WaitOutcomes()
    damaged.observe(event)
    good = _sample()
    for parts in ([damaged], [damaged, good], [good, damaged]):
        reference = wait_row([good] * len(parts), complete=True)
        assert reference is not None
        for key in hidden:
            del reference[key]
        assert wait_row(parts, complete=True) == reference
        assert wait_row(iter(parts), complete=True) == reference


@pytest.mark.parametrize("container", [list, tuple, iter])
def test_no_partial_or_invalid_partition(container):
    good = _sample()
    damaged = WaitOutcomes()
    damaged.observe({**_event(), "waited_ms": 25.9})
    assert damaged.invalid
    assert wait_row(container([good]), complete=False) is None
    for parts in ([], [WaitOutcomes()], [damaged], [damaged, good], [good, damaged]):
        assert wait_row(container(parts), complete=True) is None


def test_consume_changing_accumulator_before_requesting_next():
    sample = _sample()

    def stream() -> Iterator[WaitOutcomes]:
        yield sample
        sample.observe(_event())
        yield sample

    expected = wait_row([_sample()] * 3, complete=True)
    row = wait_row(stream(), complete=True)
    assert row is not None and row == expected
    assert row["ok"] == {"n": 12, "ms": 63}
    assert row["state_probes"]["expect_value"]["measured"] == 3
    assert row["deadlines"]["expect_value"]["near"] == 3
