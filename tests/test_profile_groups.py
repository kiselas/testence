"""Report only the top groups while keeping every observation in the totals."""

from typing import Any
from unittest.mock import Mock

import pytest

from testence import profiling
from testence.profiling import OP_HINTS, Profiler


def waits(test, *entries):
    return {
        "test": test,
        "kind": "test.waits",
        "by_op": {op: {"ms": ms, "n": n} for op, ms, n in entries},
    }


@pytest.mark.parametrize("limit", [0, 1, 3, 15, 129, 256])
@pytest.mark.parametrize("order", ["forward", "reverse", "interleaved"])
def test_cutoff_keeps_first_at_equal_duration_and_labels_only_retained_rows(
    monkeypatch, limit, order
):
    indices = list(range(129))
    if order == "reverse":
        indices.reverse()
    if order == "interleaved":
        indices.sort(key=lambda i: i * 19 % 129)
    profiler = Profiler(limit=limit)
    label = Mock(wraps=profiling._label)
    monkeypatch.setattr(profiling, "_label", label)
    rows: list[dict[str, Any]] = []
    for i in indices:
        test = f"test_timing.py::case[{i}]"
        ms = float(i % 5)
        profiler.feed(waits(test, ("click", ms, i + 1)))
        rows.append({"test": test, "op": "click", "ms": ms, "n": i + 1, "hint": OP_HINTS["click"]})
    label.assert_not_called()
    report = profiler.result()
    expected = sorted(rows, key=lambda row: -row["ms"])[: max(1, limit)]
    assert report["operation_groups"] == len(rows)
    assert report["operations"] == expected
    assert label.call_count == len(expected)


@pytest.mark.parametrize("prefix", ["case", "x" * 240])
def test_exact_test_identity_survives_label_normalization_and_late_promotion(prefix):
    profiler = Profiler(limit=2)
    a, b = prefix + "  a", prefix + " a"
    profiler.feed(waits(a, ("goto", 3, 1), ("fill", 12, 1)))
    profiler.feed(waits(b, ("goto", 11, 80)))
    earlier = profiler.result()
    assert [r["ms"] for r in earlier["operations"]] == [12, 11]
    profiler.feed(waits(a, ("goto", 9, 3)))
    report = profiler.result()
    assert report["operation_groups"] == 3
    assert [(r["op"], r["ms"], r["n"]) for r in report["operations"]] == [
        ("goto", 12.0, 4),
        ("fill", 12.0, 1),
    ]
    assert report["operations"][0]["test"] == earlier["operations"][1]["test"]
    assert earlier["operations"][1]["n"] == 80


def test_round_each_input_before_ranking():
    profiler = Profiler(limit=1)
    profiler.feed(waits("same", ("click", 0.1, 1)))
    for _ in range(3):
        profiler.feed(waits("same", ("fill", 0.04, 2)))
    assert profiler.result()["operations"][0]["op"] == "click"
    profiler.feed(waits("same", ("fill", 0.2, 1)))
    (winner,) = profiler.result()["operations"]
    assert (winner["op"], winner["ms"], winner["n"]) == ("fill", 0.2, 7)


@pytest.mark.parametrize(
    "ms,n", [(True, 1), (float("nan"), 1), (-1, 1), (10**15, 1), (1, True), (1, 0), (1, 1.0)]
)
def test_bad_entry_cannot_hide_a_later_valid_sample(ms, n):
    profiler = Profiler()
    profiler.feed(waits("test", ("click", ms, n), ("private-op", 800, 1)))
    profiler.feed(waits("test", ("click", 0.2, 2)))
    report = profiler.result()
    assert report["operation_groups"] == 1
    (winner,) = report["operations"]
    assert (winner["ms"], winner["n"]) == (0.2, 2)
    assert "private-op" not in repr(report)


def test_published_rows_do_not_alias_live_totals_or_another_result():
    profiler = Profiler()
    for event in [
        {
            "kind": "test.start",
            "test": "x.py::test_1",
            "wait_sites": [{"line": 2, "kind": "sleep", "literal_ms": 12}],
        },
        {"kind": "step.start", "test": "x", "step": "s1"},
        {"kind": "step.end", "test": "x", "step": "s1", "status": "ok", "duration_ms": 2},
        {"kind": "note", "lifecycle_phase": "browser.launch", "duration_ms": 10},
        {"kind": "note", "lifecycle_phase": "context.create", "duration_ms": 15, "ok": False},
        waits("x", ("click", 3, 2)),
    ]:
        profiler.feed(event)
    result = profiler.result()
    for name in ("operations", "wait_sites", "preparation", "slow_steps"):
        damaged = profiler.result()
        damaged[name][0].clear()
        assert profiler.result() == result
        assert result[name][0]
    profiler.feed(waits("x", ("click", 4, 1)))
    profiler.feed(
        {"kind": "note", "lifecycle_phase": "context.create", "duration_ms": 5, "ok": True}
    )
    current = profiler.result()
    assert current["operations"][0]["ms"] == 7 and result["operations"][0]["ms"] == 3
    assert current["preparation"][0]["ms"] == 20 and result["preparation"][0]["ms"] == 15
    assert current["preparation"][0]["failed"] == 1
    assert current["browser_launches"]["n"] == 1
