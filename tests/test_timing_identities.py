"""Step comparisons validate each side before counting positions and adjacent costs."""

import json

import pytest

from testence.timing_changes import ComparedSteps
from tests.test_timing_changes import pair, result


@pytest.mark.parametrize("field", ["project_id", "case_id", "variant_id", "step"])
@pytest.mark.parametrize("value", [" \t", [], 1, None])
def test_bad_position_blocks_comparison_before_hashing(field, value):
    a, b = ComparedSteps(), ComparedSteps()
    start, end = pair()
    start[field] = end[field] = value
    a.add(start, end, 10)
    b.add(*pair(), 11)
    assert result(a, b)["withheld"] == "invalid_position"


@pytest.mark.parametrize(
    "field",
    ["test", "plan_digest", "test_digest", "policy_digest", "attempt_id", "proof_id", "worker"],
)
@pytest.mark.parametrize("value", ["\u2003", {}, False, None])
def test_unusable_identifier_does_not_consume_or_reuse_an_adjacent_sample(field, value):
    a, b = ComparedSteps(), ComparedSteps()
    for index in (a, b):
        for i in range(3):
            start, end = pair(seq=2 * i + 2, step=f"s{i}")
            start["seq"] = 2 * i + 1
            if i == 1 and index is b:
                start[field] = end[field] = value
            index.add(start, end, 10 if index is a else 11)
    report = result(a, b)
    assert report["matched"] == 2
    assert report["adjacent"] == 0
    assert [r["before_seq"] for r in report["rows"]] == [2, 6]


@pytest.mark.parametrize("field", ["producer", "engine_type"])
@pytest.mark.parametrize("value", [False, {}, 0, []])
def test_same_malformed_operation_metadata_does_not_establish_a_match(field, value):
    a, b = ComparedSteps(), ComparedSteps()
    for index in (a, b):
        start, end = pair()
        start["operation"][field] = end["operation"][field] = value
        index.add(start, end, 10)
    assert result(a, b)["matched"] == 0


@pytest.mark.parametrize("worker", ["controller ", "gw-1", "gw0000000000", "gw１", "gw1\n"])
def test_worker_name_must_match_the_entire_recorded_identifier(worker):
    a, b = ComparedSteps(), ComparedSteps()
    a.add(*pair(worker=worker), 10)
    b.add(*pair(), 11)
    assert result(a, b)["matched"] == 0


@pytest.mark.parametrize("side", ["start", "end"])
@pytest.mark.parametrize("weak", [["private-fast-action"], None, {}, False, ""])
def test_weakening_on_either_edge_excludes_the_step_and_its_click_pair(side, weak):
    a, b = ComparedSteps(), ComparedSteps()
    for index in (a, b):
        for i in range(4):
            start, end = pair(
                seq=2 * i + 2, step=f"s{i}", method="click" if i % 2 == 0 else "expect_text"
            )
            start.update(seq=2 * i + 1, weakenings=[])
            end["weakenings"] = []
            if index is b and i == 2:
                (start if side == "start" else end)["weakenings"] = weak
            index.add(start, end, 10 if index is a else 11)
    report = result(a, b)
    assert (report["matched"], report["adjacent"]) == (3, 1)
    assert "click_pairs" not in report and "private-fast-action" not in json.dumps(report)
    assert [r["before_seq"] for r in report["rows"]] == [2, 4, 8]
