"""Paired step totals are diagnostics. Labels stay local to the comparison."""

import json

import pytest

from testence.timing_changes import ComparedSteps, render_changes
from tests.test_timing_changes import pair, result


def transition(
    index,
    n,
    click_ms=30,
    next_ms=10,
    *,
    worker="gw1",
    first="private-click",
    second="private-result",
    method=None,
    project="private-project",
    fault="",
):
    for i, (duration, target, action) in enumerate(
        ((click_ms, first, "click"), (next_ms, second, method))
    ):
        seq = 4 * n + 2 * i + 2
        start, end = pair(worker, seq, f"s{n}-{i}", action, project_id=project, case_id=f"case{n}")
        start.update(seq=seq - 1, target=target)
        if action is None or (not i and fault == "untyped_click"):
            del start["operation"], end["operation"]
        if i and fault in {"worker", "attempt_id", "proof_id", "test_digest", "depth"}:
            start[fault] = end[fault] = {"worker": "gw5", "depth": 1}.get(fault, "changed")
        if i and fault == "gap":
            start["seq"] += 1
            end["seq"] += 1
        if i and fault == "failed":
            end["status"] = "failed"
        if not i and fault == "duplicate":
            index.add(start, end, duration)
        if not i and fault == "weak":
            start["weakenings"] = ["weak"]
        if not i and fault == "dispatch":
            end["operation"]["dispatch"] = "not_called"
        index.add(start, end, duration)


def test_same_cost_and_offsets_survive_top_cut_and_rescheduling():
    a, b = ComparedSteps(), ComparedSteps()
    for i in range(2):
        transition(a, i, 30.2, 69.9)
        transition(b, i, 20, 80, worker="gw0")
    for index, cost in ((a, 100), (b, 1)):
        transition(index, 2, cost, 0, first="private-outlier")
        transition(index, 3, 1, 1, first="private-outlier")
    report = result(a, b, limit=1)
    assert report["rows"][0]["delta_ms"] == -99
    assert report["click_pairs"]["groups"] == 2
    (row,) = report["click_pairs"]["rows"]
    assert row == {
        "count": 2,
        "next_method": None,
        "click_before_ms": 60.4,
        "click_after_ms": 40.0,
        "next_before_ms": 139.8,
        "next_after_ms": 160.0,
        "before_ms": 200.2,
        "after_ms": 200.0,
        "delta_ms": -0.2,
        "sample": {
            "before_worker": "gw1",
            "before_seq": [2, 4],
            "after_worker": "gw0",
            "after_seq": [2, 4],
        },
    }
    text = "\n".join(render_changes(report, 1))
    assert "combined 200.2 -> 200.0 ms (-0.2 ms)" in text
    assert "gw1 seq=2,4 -> gw0 seq=2,4" in text
    assert "private" not in text + json.dumps(report)


@pytest.mark.parametrize(
    "fault",
    [
        "worker",
        "proof_id",
        "attempt_id",
        "test_digest",
        "depth",
        "gap",
        "failed",
        "duplicate",
        "weak",
        "dispatch",
        "untyped_click",
    ],
)
def test_a_broken_pair_on_one_side_cannot_complete_a_group(fault):
    a, b = ComparedSteps(), ComparedSteps()
    transition(a, 0)
    transition(b, 0)
    transition(a, 1)
    transition(b, 1, fault=fault)
    assert "click_pairs" not in result(a, b)


@pytest.mark.parametrize(
    "change",
    [
        {"first": "different"},
        {"second": "different"},
        {"project": "different"},
        {"method": "expect_text"},
        {"first": " "},
        {"second": None},
        {"method": "click"},
    ],
)
def test_both_targets_project_and_operation_must_match(change):
    a, b = ComparedSteps(), ComparedSteps()
    for index in (a, b):
        transition(index, 0)
        transition(index, 1, **change)
    assert "click_pairs" not in result(a, b)


def test_untargeted_and_click_chains_stay_out_even_when_repeated():
    a, b = ComparedSteps(), ComparedSteps()
    for index in (a, b):
        for i in range(2):
            transition(index, i, first=None)
            transition(index, i + 2, method="click")
            transition(index, i + 4, second="  ")
    assert "click_pairs" not in result(a, b)


def test_bounded_labels_keep_counting_admitted_pairs_and_mask_unknown_method():
    a, b = ComparedSteps(), ComparedSteps()
    for index in (a, b):
        index.capacity = 1
        for i, target in enumerate(["first", "second", "second", "first"]):
            transition(index, i, first=target, method="private-method")
    report = result(a, b)
    pairs = report["click_pairs"]
    assert (pairs["omitted_pairs"], pairs["groups"]) == (2, 1)
    assert pairs["rows"][0]["count"] == 2 and pairs["rows"][0]["next_method"] is None
    assert "private" not in json.dumps(report) + " ".join(render_changes(report, 1))
    assert "click_pairs" not in result(a, b, issue="repeated_attempt")
    assert "click_pairs" not in result(a, b, invalid=1)


def test_stable_ranking_uses_more_expensive_side_even_when_every_delta_is_zero_or_positive():
    a, b = ComparedSteps(), ComparedSteps()
    for index, cost in ((a, 1), (b, 50)):
        for i in range(2):
            transition(index, i, 50, 5, method="expect_text")
            transition(index, i + 2, cost, 5, method="fill")
    report = result(a, b)
    assert [(r["next_method"], r["delta_ms"]) for r in report["click_pairs"]["rows"]] == [
        ("expect_text", 0),
        ("fill", 98),
    ]
    assert sum("sample step.end" in line for line in render_changes(report, 1)) == 1
