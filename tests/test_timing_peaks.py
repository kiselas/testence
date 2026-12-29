"""Individual wait diagnostics use only complete and consistent saved samples."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from testence import timing
from testence.timing_waits import summarize_operations


def call(ms, op="click", ok=True, **extra):
    return dict(ms=ms, op=op, detail="private-target", ok=ok, **extra)


def attempt(entries, seq=4, worker="controller"):
    common = dict(worker=worker, test="private-test", proof_id=f"private-{worker}-{seq}")
    total = round(sum(e["ms"] for e in entries), 1)
    return [
        dict(kind="test.start", **common),
        dict(
            kind="test.waits",
            **common,
            seq=seq,
            ops=len(entries),
            waited_ms=total,
            by_op=summarize_operations(entries),
            top=sorted(entries, key=lambda r: -r["ms"])[:5],
        ),
        dict(kind="test.end", **common, status="failed", duration_ms=total + 1),
    ]


def report(rows, limit=15, **end):
    workers = sorted({"controller", *(e["worker"] for e in rows)})
    starts = [dict(kind="run.start", worker=w) for w in workers]
    ends = [dict(kind="run.end", worker=w, duration_ms=200, **end) for w in workers]
    return timing._from_reconciled(Path("local"), starts + rows + ends, ends, profile_limit=limit)


def test_merge_workers_reruns_and_local_ties_without_labels():
    rows = attempt([call(x) for x in (4, 8, 7, 9, 10, 6)], worker="gw1")
    rows += attempt([call(9), call(10, "private-operation", False), call(9)], worker="gw0")
    rows += attempt([call(10)], seq=14, worker="gw0")
    original = deepcopy(rows)
    full = report(rows)
    peaks = full["slowest_waits"]
    assert rows == original
    assert [(r["ms"], r["worker"], r["seq"], r["rank"]) for r in peaks] == [
        (10, "gw0", 4, 1),
        (10, "gw0", 14, 1),
        (10, "gw1", 4, 1),
        (9, "gw0", 4, 2),
        (9, "gw0", 4, 3),
    ]
    assert peaks[0]["op"] == "other" and peaks[0]["outcome"] == "failed"
    assert "private" not in json.dumps(peaks)
    small = report(rows, limit=1)
    assert small["slowest_waits"] == peaks[:1]
    diff = timing.compare(full, small)
    assert diff["before"]["slowest_waits"] == peaks
    assert diff["after"]["slowest_waits"] == peaks[:1]
    rendered = timing.render(diff, top=1)
    assert rendered.count("test.waits gw0 seq=4 rank=1") == 2
    assert "test.waits gw1" not in rendered


def test_engine_return_is_distinct_from_condition_and_attempt():
    rows = attempt([call(2.1, "observe_together", condition="mismatch"), call(1.3)])
    doc = report(rows)
    assert doc["slowest_waits"][0] == dict(
        ms=2.1,
        worker="controller",
        seq=4,
        rank=1,
        op="observe_together",
        outcome="ok",
        condition="mismatch",
    )
    assert "engine=ok condition=mismatch" in timing.render(doc)
    rows[1]["top"][0]["condition"] = "matched"
    assert report(rows)["slowest_waits"] is None


def test_missing_samples_and_old_partitions():
    first = attempt([call(4)])
    first[1]["by_op"]["click"].pop("outcomes")
    assert report(first)["slowest_waits"][0]["outcome"] == "unknown"
    first[1].pop("top")
    legacy = report(first)
    assert "slowest_waits" not in legacy
    assert "individual engine" not in timing.render(legacy)
    second = attempt([call(5)], seq=10)
    mixed = report(first + second)
    assert mixed["slowest_waits"] is None
    assert mixed["waited_ms"] == 9 and mixed["wait_outcomes"] is not None
    assert "individual engine calls unavailable" in timing.render(mixed)


@pytest.mark.parametrize(
    "change",
    [
        dict(ms=True),
        dict(ms=-1),
        dict(ms=10.05),
        dict(ms=float("inf")),
        dict(ms=float("nan")),
        dict(ms=9),
        dict(ms=11),
        dict(ok=1),
        dict(ok=False),
        dict(ok=None),
        dict(op=[]),
        dict(op="missing"),
        dict(nested_in="outer"),
    ],
)
def test_bad_entry_cannot_hide_behind_top_one(change):
    rows = attempt([call(20), call(10)])
    rows[1]["top"][-1].update(change)
    assert report(rows, limit=1)["slowest_waits"] is None


@pytest.mark.parametrize(
    "change",
    [
        dict(seq=0),
        dict(seq=True),
        dict(seq=2**63),
        dict(seq="4"),
        dict(worker="gw2"),
        dict(proof_id="other"),
        dict(variant_id="other"),
        dict(test="other"),
        dict(top=[]),
        dict(top=None),
        dict(top=[None, None]),
        dict(top=[call(1), call(2)]),
        dict(ops=1),
        dict(waited_ms=5),
        dict(by_op={}),
    ],
)
def test_invalid_summary_does_not_yield_partial_ranking(change):
    rows = attempt([call(2), call(1)])
    rows[1].update(change)
    assert report(rows)["slowest_waits"] is None


@pytest.mark.parametrize("op", ["click", "fill"])
def test_unlisted_calls_cannot_exceed_cutoff(op):
    rows = attempt([call(10) for _ in range(5)] + [call(11, op)])
    rows[1]["top"] = [call(10) for _ in range(5)]
    assert report(rows)["slowest_waits"] is None


@pytest.mark.parametrize(
    "end", [dict(integrity_errors=["damage"]), dict(synthetic=True), dict(run_status="incomplete")]
)
def test_damaged_shard(end):
    assert report(attempt([call(1)]), **end)["slowest_waits"] is None


def test_unpaired_or_duplicate_waits_and_ambiguous_worker_position():
    start, wait, end = attempt([call(10)])
    for rows in (
        [start, wait],
        [start, end, wait],
        [start, wait, dict(wait, seq=5), end],
        [start, wait, end] + attempt([call(11)], seq=3),
        [start, wait, end] + attempt([call(11)], worker="bad\nname"),
    ):
        assert report(rows)["slowest_waits"] is None
