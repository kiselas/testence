"""Elapsed cost never upgrades incomplete or stale simultaneous observations."""

import json

import pytest

from testence import timing
from testence.engine import secondary_waits
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.timing_aggregate import load_aggregate
from testence.timing_waits import render_waits, wait_row
from tests.test_row_samples import Scan, entry
from tests.test_visibility_probes import observed, payload
from tests.test_wait_outcomes import write_run


@pytest.mark.parametrize(
    ("flags", "expected", "cost"),
    [
        (["row,v0,v1"], [None, None], (0, 0, 0, 1000, 0)),
        (["row,v0", "row,v0,v1"], [None, None], (1, 0, 0, 2000, 12000)),
        (["row,v0", "row,v1"], ["mismatch", None], (2, 1, 0, 2000, 24000)),
        (["d1,row,v1"], ["ambiguous", None], (0, 0, 0, 1000, 0)),
        ([""] * 8, ["mismatch", "mismatch"], (8, 1, 0, 8000, 152000)),
    ],
)
def test_complete_reads_and_final_timeout(monkeypatch, flags, expected, cost):
    scan = Scan(monkeypatch, flags)
    scan.record["op"] = "observe_together"
    assert scan.run() == expected
    assert scan.record["row_cost"] == cost
    assert scan.record["row_samples"][0] == len(flags)
    assert cost[0] == len(scan.gaps)
    assert len(scan.reads) == len(flags) + cost[1]


def test_late_green_counts_as_cost_but_never_as_a_sample(monkeypatch):
    scan = Scan(monkeypatch, ["row,v0"], late=True)
    scan.record["op"] = "observe_together"
    assert scan.run() == [None, "mismatch"]
    assert scan.record["row_samples"] == (1, 0, 0)
    assert scan.record["row_cost"] == (1, 0, 1, 1088000, 12000)


@pytest.mark.parametrize("late", [True, False])
def test_no_complete_result_has_no_cost_breakdown(monkeypatch, late):
    scan = Scan(monkeypatch, [], late)
    scan.record["op"] = "observe_together"
    with pytest.raises(TimeoutError):
        scan.run()
    assert "row_cost" not in scan.record and "row_samples" not in scan.record


def test_rewrite_failure_cannot_contribute():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    with pytest.raises(RuntimeError, match="rewrite"):
        with engine._timed("observe_together") as record:
            record.update(row_samples=(1, 0, 0), row_cost=(0, 0, 0, 1, 0))
            raise RuntimeError("rewrite")
    (failed,) = engine.wait_ledger()
    assert not failed["ok"] and "row_cost" not in failed and "row_samples" not in failed


def measured(**updates):
    return entry(**{"row_cost": (4, 1, 0, 2500, 7000), **updates})


def test_totals_include_tail_calls_and_separate_legacy_and_transport_failures(tmp_path):
    secondary = secondary_waits.summary(measured())
    assert "private" not in json.dumps(secondary)
    raw = payload(
        secondary,
        measured(row_cost=(4, 0, 1, 2050, 8001)),
        measured(condition="matched", row_samples=(2, 1, 0), row_cost=(1, 0, 0, 500, 3000)),
        entry(),
        measured(ok=False),
        measured(op="expect_table"),
    )
    path = write_run(tmp_path, raw=raw)
    doc = timing.load(path)
    result = doc["wait_outcomes"]
    assert result == doc["by_test"][0]["wait_outcomes"] == load_aggregate(path)["wait_outcomes"]
    assert result["row_cost"] == dict(
        measured=3,
        unmeasured=1,
        reads=12,
        timeouts=1,
        late=1,
        pauses=9,
        read_ms=5.05,
        pause_ms=18.001,
    )
    assert result["row_samples"]["samples"] == 14
    assert result["failed"]["n"] == 1
    assert "12 reads in 5.050 ms" in timing.render(doc)
    assert "9 pauses in 18.001 ms" in timing.render(doc)
    legacy = wait_row([observed(payload(entry()))], complete=True)
    assert legacy is not None and "row_cost" not in legacy


@pytest.mark.parametrize(
    "bad",
    [
        dict(row_cost=None),
        dict(row_cost=[4, 0, 0, 0, 0]),
        dict(row_cost=(4, 1, 0, 2000)),
        dict(row_cost=(4, 1, 1, 0, 0)),
        dict(row_cost=(3, 0, 1, 0, 0)),
        dict(row_cost=(2, 0, 0, 0, 0)),
        dict(row_cost=(5, 0, 0, 0, 0)),
        dict(row_cost=(4, True, 0, 0, 0)),
        dict(row_cost=(4, 0, 0, -1, 0)),
        dict(row_cost=(4, 0, 0, 10.1, 0)),
        dict(row_cost=(4, 0, 0, 5052, 5000)),
        dict(row_cost=(0, 0, 0, 0, 1), row_samples=(1, 0, 0)),
        dict(condition="matched", row_samples=(4, 2, 0)),
        dict(row_samples=None),
        dict(op="expect_table"),
        dict(ok=False),
    ],
)
def test_secondary_and_persisted_groups_discard_impossible_costs(bad):
    raw = measured(**bad)
    assert "row_cost" not in secondary_waits.summary(raw)
    assert "row_cost" not in payload(raw)["by_op"][raw["op"]]


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        {},
        {"measured": True},
        {"measured": 2},
        {"samples": 5},
        {"samples": 3},
        {"timeouts": 2},
        {"late": 1},
        {"late": 0.0},
        {"pauses": 3},
        {"pauses": 5},
        {"pause_us": -1},
        {"read_us": 3052},
        {"read_us": "private"},
        {"private": 1},
    ],
)
def test_damaged_costs_never_hide_valid_samples_or_total_times(bad):
    good = observed(payload(measured()))
    event = payload(measured())
    group = event["by_op"]["observe_together"]
    if isinstance(bad, dict) and bad:
        group["row_cost"].update(bad)
    else:
        group["row_cost"] = bad
    damaged = observed(event)
    for pair in ([good, damaged], [damaged, good]):
        result = wait_row(pair, complete=True)
        assert result is not None
        assert result["ok"] == {"ms": 20, "n": 2}
        assert result["row_samples"]["samples"] == 8
        assert "row_cost" not in result and "private" not in json.dumps(result)
        assert "observe_together cost" not in " ".join(render_waits(result))
