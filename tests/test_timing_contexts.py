"""Random browser IDs may change. The steps sharing each one must stay together."""

import json

import pytest

from testence.evidence.reconcile import reconcile_events
from testence.metrics import read_raw_run
from testence.timing_changes import ComparedSteps
from testence.timing_workload import describe
from tests.test_timing_changes import pair, result
from tests.test_timing_selection import compare
from tests.test_timing_workload import write_run

ABSENT = object()


@pytest.fixture
def saved(tmp_path):
    raw = read_raw_run(write_run(tmp_path, "same"))
    return raw, reconcile_events(raw)


def attach(operation, token):
    if token is not ABSENT:
        operation["browser_context"] = token


def workload(saved, contexts, *, broken=None):
    raw, events = saved
    rows = []
    for event in events:
        if event["kind"] in ("step.start", "step.end"):
            i, j = int(event["variant_id"]), int(event["step"])
            opening = event["kind"] == "step.start"
            op = dict(method=("fill", "click")[j], dispatch="not_called" if opening else "returned")
            token = contexts[i][j]
            if broken is not None and (i, j) == (0, 0):
                token = broken[int(not opening)]
            attach(op, token)
            event = dict(event, operation=op)
        rows.append(event)
    return describe(raw, rows)


def track(tokens, *, worker="gw1", broken=None, fail_first=False):
    index = ComparedSteps()
    for i, token in enumerate(tokens):
        start, end = pair(worker, 2 * i + 2, f"s{i}", "click" if i % 2 == 0 else "expect_text")
        start["seq"] = 2 * i + 1
        if not i and fail_first:
            end["status"] = "fail"
        for j, edge in enumerate((start, end)):
            attach(edge["operation"], broken[j] if broken is not None and not i else token)
        index.add(start, end, 10)
    return index


def test_new_random_ids_and_rescheduled_workers_preserve_context_reuse(saved):
    # The writer reuses attempt_id across two different variants.
    a = workload(saved, [("private-a", "private-b"), ("private-b", "private-b")])
    b = workload(saved, [("private-x", "private-y"), ("private-z", "private-z")])
    assert not a["issues"] and not b["issues"]
    assert compare(a, b)["wall_change_pct"] == -50
    left = track(["private-a", "private-a", "private-b", "private-a"])
    right = track(["private-x", "private-x", "private-y", "private-x"], worker="gw0")
    doc = result(left, right)
    assert (doc["matched"], doc["adjacent"]) == (4, 1)
    assert "private-" not in json.dumps(doc)


@pytest.mark.parametrize(
    "after",
    [
        [("a", "a"), ("b", "b")],
        [("a", "a"), ("a", "b")],
        [("a", "b"), ("b", "a")],
        [(ABSENT, "b"), ("b", "b")],
        [(ABSENT, ABSENT), (ABSENT, ABSENT)],
    ],
)
def test_merging_splitting_moving_or_removing_context_withholds_percentage(saved, after):
    a = workload(saved, [("a", "b"), ("a", "a")])
    report = compare(a, workload(saved, after))
    assert report["differences"] == ["operations"]
    assert report["wall_change_pct"] is None


@pytest.mark.parametrize("bad", [None, False, 1, {}, [], "", " \t"])
@pytest.mark.parametrize("side", [0, 1, 2])
def test_malformed_context_cannot_match_itself(saved, bad, side):
    broken = (bad if side != 1 else "a", bad if side != 0 else "a")
    check_invalid(saved, broken)


@pytest.mark.parametrize(
    "broken", [(ABSENT, "a"), ("a", ABSENT), ("a", "b"), (None, ABSENT), (ABSENT, None)]
)
def test_missing_or_changed_context_at_one_edge(saved, broken):
    check_invalid(saved, broken)


def check_invalid(saved, broken):
    work = workload(saved, [("a", "b"), ("a", "a")], broken=broken)
    assert "invalid_operations" in work["issues"]
    assert compare(work, work)["wall_change_pct"] is None
    index = track(["a", "a"], broken=broken)
    doc = result(index, index)
    assert (doc["matched"], doc["adjacent"]) == (1, 0)


@pytest.mark.parametrize("third", ["b", "c", ABSENT])
@pytest.mark.parametrize("failed", [False, True])
def test_failed_action_still_establishes_order_for_later_matches(third, failed):
    left = track(["a", "b", "a"], fail_first=failed)
    right = track(["a", "b", third], fail_first=failed)
    assert result(left, right)["matched"] == 2 - int(failed)


def test_separate_browsers_never_form_a_click_pair():
    index = track(["a", "b", "a", "b"])
    doc = result(index, index)
    assert (doc["matched"], doc["adjacent"]) == (4, 0)
    assert "click_pairs" not in doc


def test_recorded_and_unrecorded_pairs_do_not_pool():
    index = track(["a", "a", ABSENT, ABSENT])
    doc = result(index, index)
    assert doc["matched"] == 4
    assert "click_pairs" not in doc


def test_contexts_are_local_to_each_interleaved_attempt():
    a, b = ComparedSteps(), ComparedSteps()
    for i in range(2):
        for j in range(2):
            for index, worker, token in (
                (a, f"gw{j}", f"private-{j}"),
                (b, f"gw{1 - j}", "private-x"),
            ):
                start, end = pair(
                    worker,
                    2 * i + 2,
                    f"s{i}",
                    "click" if not i else "expect_text",
                    case_id=f"case{j}",
                )
                start["seq"] = 2 * i + 1
                for edge in (start, end):
                    attach(edge["operation"], token)
                index.add(start, end, 10)
    doc = result(a, b)
    assert (doc["matched"], doc["adjacent"]) == (4, 2)
    assert doc["click_pairs"]["rows"][0]["count"] == 2
    assert "private-" not in json.dumps(doc)
