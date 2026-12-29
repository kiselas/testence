"""An identical operation count cannot establish which attempt owned it."""

import json

import pytest

from testence.evidence.reconcile import reconcile_events
from testence.metrics import read_raw_run
from testence.timing_workload import comparison, describe
from tests.test_timing_network import gate, mock, net, wait, write
from tests.test_timing_workload import write_run


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    path = write_run(
        tmp_path_factory.mktemp("owners"),
        "owners",
        waits=[{"click": 1, "expect_text": 2}] * 2,
        polls=[(2, 1)] * 2,
    )
    raw = read_raw_run(path)
    rows = reconcile_events(raw)
    assert not describe(raw, rows)["issues"]
    return raw, rows


def at(rows, kind, variant="0"):
    return next(i for i, e in enumerate(rows) if e["kind"] == kind and e["variant_id"] == variant)


def report(saved, rows, expected):
    raw, _ = saved
    work = describe(raw, rows)
    if expected:
        assert expected in work["issues"]
    else:
        assert not work["issues"]
    result = comparison(dict(workload=work, wall_ms=1000), dict(workload=work, wall_ms=500))
    assert result["wall_change_pct"] == (None if expected else -50)
    assert "private-" not in json.dumps(result)
    return work


KINDS = [
    ("test.waits", "invalid_wait_owner"),
    ("assertion", "invalid_assertion_owner"),
    ("oracle", "invalid_oracle_owner"),
]
FIELDS = [
    "project_id",
    "case_id",
    "variant_id",
    "attempt_id",
    "proof_id",
    "test",
    "nodeid",
    "worker",
    "run_id",
    "plan_digest",
    "test_digest",
    "policy_digest",
]


@pytest.mark.parametrize("kind,issue", KINDS)
@pytest.mark.parametrize("field", FIELDS)
def test_wrong_owner_with_unchanged_counts(saved, kind, issue, field):
    rows = saved[1].copy()
    i = at(rows, kind)
    rows[i] = dict(rows[i], **{field: "private-wrong"})
    report(saved, rows, issue)


@pytest.mark.parametrize("kind,issue", KINDS)
@pytest.mark.parametrize("place", ["before", "after", "during_other"])
def test_correct_fields_outside_attempt_do_not_count(saved, kind, issue, place):
    rows = saved[1].copy()
    event = rows.pop(at(rows, kind))
    index = {
        "before": at(rows, "test.start"),
        "after": at(rows, "test.end") + 1,
        "during_other": at(rows, "test.start", "1") + 1,
    }[place]
    rows.insert(index, event)
    report(saved, rows, issue)


@pytest.mark.parametrize("kind,issue", KINDS)
@pytest.mark.parametrize("bad", [None, False, [], {}, 1, "", "   "])
def test_bad_proof_never_falls_back_to_test_name(saved, kind, issue, bad):
    rows = saved[1].copy()
    i = at(rows, kind)
    rows[i] = dict(rows[i], proof_id=bad)
    report(saved, rows, issue)


def test_partial_writer_needs_identical_proof_presence(saved):
    rows = [{k: v for k, v in e.items() if k != "proof_id"} for e in saved[1]]
    i = at(rows, "test.waits")
    for key in ("run_id", "policy_digest", "plan_digest", "test_digest"):
        rows[i].pop(key, None)
    report(saved, rows, None)
    rows[i]["proof_id"] = None
    report(saved, rows, "invalid_wait_owner")
    rows[i].pop("proof_id")
    rows[i]["policy_digest"] = "private-wrong"
    report(saved, rows, "invalid_wait_owner")


@pytest.mark.parametrize(
    "field", ["test", "nodeid", "worker", "case_id", "attempt_id", "variant_id", "project_id"]
)
def test_missing_identity_is_not_an_omitted_wait(saved, field):
    rows = saved[1].copy()
    i = at(rows, "test.waits")
    assert field in rows[i]
    rows[i] = {k: v for k, v in rows[i].items() if k != field}
    report(saved, rows, "invalid_wait_owner")


@pytest.mark.parametrize("extra", [wait(), net(write()), mock(), gate()])
@pytest.mark.parametrize(
    "field", ["case_id", "proof_id", "run_id", "plan_digest", "test", "worker"]
)
def test_network_and_ui_use_the_same_owner(saved, extra, field):
    rows = saved[1].copy()
    i = at(rows, "test.waits")
    item = {**rows[i], **extra, field: "private-shift"}
    rows[i] = item
    doc = report(saved, rows, "invalid_network_owner")
    assert doc["network_waits"] == doc["browser_writes"] == doc["network_interventions"] == 0
    if extra["kind"] == "test.waits":
        assert "invalid_wait_owner" in doc["issues"]


@pytest.mark.parametrize(
    "bad",
    [
        None,
        False,
        {},
        [],
        {"click": {"n": 0}},
        {"api.request": {"n": True}},
        {" ": {"n": 1}},
        {"other": {"n": 10**15}},
    ],
)
def test_invalid_summary_is_never_an_empty_comparison(saved, bad):
    rows = saved[1].copy()
    i = at(rows, "test.waits")
    rows[i] = dict(rows[i], by_op=bad)
    report(saved, rows, "invalid_operations")


@pytest.mark.parametrize("split", [False, True])
def test_duplicate_even_when_groups_are_disjoint(saved, split):
    rows = saved[1].copy()
    i = at(rows, "test.waits")
    other = rows[i]
    if split:
        a, b = other["by_op"].items()
        rows[i] = dict(other, by_op=dict([a]))
        other = dict(other, by_op=dict([b]))
    rows.insert(i + 1, other)
    report(saved, rows, "duplicate_wait_summary")


def test_combined_ledger_and_absent_second_summary_are_valid(saved):
    rows = saved[1].copy()
    i = at(rows, "test.waits")
    rows[i] = dict(
        rows[i],
        ops=4,
        waited_ms=16,
        by_op={
            "click": {"n": 1, "ms": 3},
            "expect_visible": {"n": 2, "ms": 8},
            "api.request": {"n": 1, "ms": 5},
        },
    )
    rows.pop(at(rows, "test.waits", "1"))
    report(saved, rows, None)


def test_interleaving_and_reused_attempt_names_on_two_workers(saved):
    original = saved[1]
    chunks = [
        [dict(e, worker=w) for e in original if e.get("variant_id") == v]
        for w, v in [("gw1", "0"), ("gw0", "1")]
    ]
    # The raw inventory remains fixed. Reorder only the attempt projection.
    together = [e for seq in zip(*chunks, strict=True) for e in seq]
    sequential = chunks[1] + chunks[0]
    assert report(saved, sequential, None) == report(saved, together, None)
    i = at(together, "test.waits")
    together[i] = dict(together[i], worker="gw0")
    report(saved, together, "invalid_wait_owner")
