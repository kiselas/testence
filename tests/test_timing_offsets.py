"""An apparently faster action can be followed by a slower assertion."""

import json

import pytest

from testence.cli import main
from testence.timing_changes import ComparedSteps, render_changes
from tests.test_timing_changes import pair, result, save


def test_cli_compares_siblings_inside_a_wrapper_without_counting_parent_time(tmp_path, capsys):
    a = save(tmp_path, "first", 90, sibling=12)
    b = save(tmp_path, "second", 20, sibling=81)
    assert main(["timing", str(a), str(b), "--json", "--top", "1"]) == 0
    result = json.loads(capsys.readouterr().out)["step_changes"]
    assert (result["matched"], result["adjacent"], result["opposing"]) == (3, 1, 1)
    (row,) = result["offsets"]
    assert row["delta_ms"] == -1 and row["offset_ms"] == 69
    assert (row["first"]["source_line"], row["second"]["source_line"]) == (11, 12)
    assert "private-label" not in json.dumps(result)


def leaf(index, step, seq, ms, worker="gw1", *, method="click", **fields):
    start, end = pair(worker, seq, step, method, **fields)
    start["seq"] = seq - 1
    index.add(start, end, ms)


def test_overlapping_opposite_changes_have_an_independent_stable_top_and_private_labels():
    a, b = ComparedSteps(), ComparedSteps()
    for index, values, start in ((a, [100, 8.3, 10, 4], 4), (b, [20, 2.2, 15.3, 2], 14)):
        for i, value in enumerate(values):
            leaf(index, str(i), start + 2 * i, value, method="synthetic-private")
    report = result(a, b, limit=1)
    assert report["rows"][0]["delta_ms"] == -80
    assert (report["matched"], report["adjacent"], report["opposing"]) == (4, 3, 2)
    (row,) = report["offsets"]
    assert row["offset_ms"] == 5.3 and row["delta_ms"] == -0.8
    assert row["first"]["delta_ms"] == -6.1 and row["second"]["delta_ms"] == 5.3
    text = "\n".join(render_changes(report, 1))
    assert "-0.8 ms combined" in text and "gw1 seq=6,8 -> gw1 seq=16,18" in text
    assert "synthetic-private" not in text + json.dumps(report)


def test_worker_local_adjacency_survives_interleaving_and_rescheduling():
    a, b = ComparedSteps(), ComparedSteps()
    for index, workers, ms in ((a, ("gw0", "gw1"), 5), (b, ("gw3", "gw2"), 15)):
        for step, seq, value in (("x", 2, ms), ("y", 4, 20 - ms)):
            for case, worker in zip(("first", "second"), workers):
                leaf(index, step, seq, value, worker, case_id=case, depth=1, proof_id=worker)
    report = result(a, b)
    assert report["opposing"] == report["adjacent"] == 2
    assert [r["first"]["after_worker"] for r in report["offsets"]] == ["gw3", "gw2"]
    assert [r["delta_ms"] for r in report["offsets"]] == [0, 0]
    assert sum("combined" in line for line in render_changes(report, 1)) == 1


@pytest.mark.parametrize(
    "field",
    [
        "worker",
        "attempt_id",
        "proof_id",
        "case_id",
        "variant_id",
        "project_id",
        "test",
        "plan_digest",
        "test_digest",
        "policy_digest",
        "depth",
    ],
)
def test_distinct_owners_or_depths_never_form_pairs_even_when_every_position_matches(field):
    a, b = ComparedSteps(), ComparedSteps()
    for index, ms in ((a, 10), (b, 20)):
        leaf(index, "s1", 2, ms)
        value = {"worker": "gw0", "depth": 1}.get(field, "different")
        leaf(index, "s2", 4, 30 - ms, **{field: value})
    report = result(a, b)
    assert report["matched"] == 2
    assert not report["adjacent"] and not report["offsets"]


@pytest.mark.parametrize("side", ["before", "after"])
@pytest.mark.parametrize(
    "fault",
    [
        "no_seq",
        "bool",
        "gap",
        "backwards",
        "parent",
        "interrupted",
        "duplicate",
        "failed",
        "changed",
        "reordered",
    ],
)
def test_no_pair_across_unreliable_steps_on_either_side(side, fault):
    a, b = ComparedSteps(), ComparedSteps()
    for index, label, ms in ((a, "before", 10), (b, "after", 20)):
        bad = fault if label == side else ""
        x, y = pair(step="left", seq=2)
        u, v = pair(step="right", seq=4)
        x["seq"], u["seq"] = 1, 3
        if bad == "no_seq":
            del u["seq"]
        elif bad == "bool":
            x["seq"] = True
        elif bad == "gap":
            u["seq"], v["seq"] = 4, 5
        elif bad == "backwards":
            v["seq"] = 3
        elif bad == "parent":
            y["children"] = 1
        elif bad == "failed":
            v["status"] = "fail"
        elif bad == "changed":
            x["source_line"] = 61
        elif bad == "reordered":
            index.add(u, v, 30 - ms)
            index.add(x, y, ms)
            continue
        index.add(x, y, ms)
        if bad == "interrupted":
            leaf(index, "skip", 7, 1)
        index.add(u, v, 30 - ms)
        if bad == "duplicate":
            index.add(x, y, ms)
    report = result(a, b)
    assert report["adjacent"] == 0 and not report["offsets"]


def test_equal_steps_count_towards_adjacency_but_cannot_offset_an_increase():
    a, b = ComparedSteps(), ComparedSteps()
    for index, ms in ((a, 1), (b, 2)):
        leaf(index, "s1", 2, ms)
        leaf(index, "s2", 4, 1)
        leaf(index, "s3", 6, 4 - ms)
    report = result(a, b)
    assert (report["adjacent"], report["opposing"], report["offsets"]) == (2, 0, [])
    assert "offsets" not in result(a, b, issue="repeated_attempt")
    assert render_changes(report, 1) == render_changes(
        {"before_ok": 3, "after_ok": 3, "matched": 3, "rows": report["rows"]}, 1
    )
