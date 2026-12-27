"""A change in a row is useful for diagnosis, never a new assertion oracle."""

import json
from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock

import pytest
from playwright.sync_api import Locator, Page
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence import timing
from testence.engine import row, secondary_waits
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.engine.protocol import SplitRow
from testence.timing_aggregate import load_aggregate
from testence.timing_waits import render_waits, wait_row
from tests.test_visibility_probes import observed, payload
from tests.test_wait_outcomes import write_run


class Scan:
    def __init__(self, monkeypatch, flags, late=False):
        self.now = 0.0
        self.reads = []
        self.gaps = []
        self.flags = iter(flags)
        self.late = late
        self.record = {}
        monkeypatch.setattr(row, "time", SimpleNamespace(monotonic=lambda: self.now))

    def get_attribute(self, key, *, timeout):
        assert key == "data-scan" and 0 < timeout <= 1000
        self.reads.append(timeout)
        try:
            flags = next(self.flags)
        except StopIteration:
            if self.late:
                self.now = 1.1
                return "row,v0,v1"
            raise PlaywrightTimeout("pending") from None
        self.now += 0.001
        return flags

    def wait_for_timeout(self, ms):
        self.gaps.append(ms)
        self.now += ms / 1000

    def run(self, counted=False):
        return row.sample(
            cast(Page, self),
            cast(Locator, self),
            [1, 2, 3] if counted else [1, 2],
            1,
            counted=counted,
            count_index=1 if counted else None,
            record=self.record,
        )


def test_reads_are_fresh_even_for_empty_or_repeated_results(monkeypatch):
    spy = Mock(wraps=row.decode)
    monkeypatch.setattr(row, "decode", spy)
    flags = [""] * 3 + ["row,v0"] * 4 + ["", "row,v0", "row,v1"]
    scan = Scan(monkeypatch, flags)
    assert scan.run() == ["mismatch", None]
    assert len(scan.reads) == len(flags) + 1
    assert all(a > b for a, b in zip(scan.reads, scan.reads[1:], strict=False))
    assert scan.gaps == [12] * 6 + [40] * 4
    assert [call.args[0] for call in spy.call_args_list] == ["", "row,v0", "", "row,v0", "row,v1"]
    assert scan.record == {"row_samples": (10, 4, 1)}
    fresh = Scan(monkeypatch, ["row,v1"])
    assert fresh.run() == ["mismatch", None]
    assert spy.call_count == 6 and fresh.record == {"row_samples": (1, 0, 0)}


@pytest.mark.parametrize(
    ("flags", "expected", "metric"),
    [
        (["row,v0,v1"], [None, None], (1, 0, 0)),
        (["row,v0", "row,v1", "row,v0,v1"], [None, None], (3, 2, 0)),
        (["row,v0", "row,v0", "row,v1", "row,v1"], ["mismatch", None], (4, 1, 1)),
        (["row,v0", "row,v0", "d2,row,v1", "row,v0,v1"], ["mismatch", "ambiguous"], (3, 1, 0)),
        (["v0,v1", "row,v1"], ["mismatch", None], (2, 1, 0)),
        (["row,v1", "row,v1"], ["mismatch", None], (2, 0, 0)),
    ],
)
def test_only_last_sample_supplies_results(monkeypatch, flags, expected, metric):
    scan = Scan(monkeypatch, flags)
    result = scan.run()
    assert result == expected
    assert isinstance(result, SplitRow) == bool(metric[2])
    assert scan.record["row_samples"] == metric


@pytest.mark.parametrize(
    ("first", "split"),
    [
        ("row,v0", 0),
        ("d1,row,v0,v1", 0),
        ("d0,row,v0,v1", 0),
        ("d3,row,v0,v1", 0),
        ("row,v0,v1", 1),
    ],
)
def test_only_unique_count_confirmed_samples_can_contribute(monkeypatch, first, split):
    scan = Scan(monkeypatch, [first, first, "row,v1,v2"])
    result = scan.run(counted=True)
    assert result == ["mismatch", None, None]
    assert isinstance(result, SplitRow) == bool(split)
    assert scan.record["row_samples"] == (3, 1, split)


@pytest.mark.parametrize("late", [True, False])
def test_late_or_timed_out_reply_never_counts(monkeypatch, late):
    scan = Scan(monkeypatch, ["row,v0"], late)
    assert scan.run() == [None, "mismatch"]
    assert scan.record["row_samples"] == (1, 0, 0)
    missing = Scan(monkeypatch, [], late)
    with pytest.raises(TimeoutError, match="no complete"):
        missing.run()
    assert not missing.record


@pytest.mark.parametrize(
    "invalid", [None, 0, False, [], {}, b"", "row,row", "row,v2", "v0,row", "private"]
)
def test_corrupt_sample_after_repetition_cannot_reuse_previous_result(monkeypatch, invalid):
    scan = Scan(monkeypatch, ["", "", invalid])
    with pytest.raises(RuntimeError, match="simultaneous observation"):
        scan.run()
    assert not scan.record


def entry(**updates):
    return {
        "op": "observe_together",
        "ms": 10,
        "detail": "private",
        "ok": True,
        "condition": "mismatch",
        "row_samples": (4, 1, 1),
        **updates,
    }


def test_downstream_failure_discards_counters():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    with pytest.raises(RuntimeError, match="rewrite"):
        with engine._timed("observe_together") as record:
            record["row_samples"] = (1, 0, 0)
            raise RuntimeError("rewrite")
    (failed,) = engine.wait_ledger()
    assert not failed["ok"] and "row_samples" not in failed


def test_reports_do_not_count_failed_calls_tables_or_old_rows_as_samples(tmp_path):
    secondary = secondary_waits.summary(entry())
    assert "private" not in json.dumps(secondary)
    legacy = entry()
    del legacy["row_samples"]
    raw = payload(
        secondary,
        entry(condition="matched", row_samples=(2, 1, 0)),
        entry(condition="ambiguous", row_samples=(1, 0, 0)),
        legacy,
        entry(ok=False),
        entry(op="expect_table"),
    )
    path = write_run(tmp_path, raw=raw)
    doc = timing.load(path)
    result = doc["wait_outcomes"]
    assert result == doc["by_test"][0]["wait_outcomes"] == load_aggregate(path)["wait_outcomes"]
    assert result["row_samples"] == dict(
        measured=3, unmeasured=1, samples=7, changes=2, unchanged=2, split=1
    )
    assert result["together_conditions"]["mismatch"]["n"] == 3
    assert result["failed"]["n"] == 1 and result["ok"]["ms"] == 50
    assert "all fields matched separately" in timing.render(doc)
    assert "private" not in json.dumps(result)
    earlier = wait_row([observed(payload(legacy))], complete=True)
    assert earlier is not None and "row_samples" not in earlier


@pytest.mark.parametrize(
    "bad",
    [
        dict(condition="matched"),
        dict(condition="ambiguous"),
        dict(condition="unknown"),
        dict(ok=1),
        dict(ok=False),
        dict(op="expect_table"),
        dict(op="click"),
        dict(row_samples=None),
        dict(row_samples=[2, 1, 1]),
        dict(row_samples=(1,)),
        dict(row_samples=(0, 0, 0)),
        dict(row_samples=(1, 1, 1)),
        dict(row_samples=(2, 0, 1)),
        dict(row_samples=(4, 2, 2)),
        dict(row_samples=(2, True, 0)),
        dict(row_samples=(2, 1, False)),
        dict(row_samples=(10**15, 0, 0)),
        dict(row_samples=(2, 0, 0), condition="matched"),
    ],
)
def test_invalid_raw_counters_are_never_forwarded(bad):
    raw = entry(**bad)
    assert "row_samples" not in secondary_waits.summary(raw)
    assert "row_samples" not in payload(raw)["by_op"][raw["op"]]


@pytest.mark.parametrize(
    "bad",
    [
        "foreign",
        "table",
        "unknown",
        "legacy",
        "matched",
        "ambiguous",
        "missing",
        "extra",
        "type",
        {"measured": True},
        {"measured": 2},
        {"samples": 1},
        {"samples": 10**15},
        {"split": 2},
        {"changes": 0},
        {"changes": 4},
        {"changes": -1},
        {"changes": 1.0},
    ],
)
def test_invalid_group_only_suppresses_row_diagnostics(bad):
    good = observed(payload(entry()))
    event = payload(entry())
    group = event["by_op"]["observe_together"]
    data = group["row_samples"]
    if isinstance(bad, dict):
        data.update(bad)
    elif bad in ("foreign", "table"):
        event["by_op"] = {"expect_table" if bad == "table" else "private": group}
    elif bad in ("unknown", "matched", "ambiguous"):
        group["conditions"] = {bad: group["conditions"]["mismatch"]}
        if bad == "unknown":
            data["split"] = 0
    elif bad == "legacy":
        del group["conditions"]
        data["split"] = 0
    elif bad == "extra":
        data["private"] = 0
    elif bad == "missing":
        del data["changes"]
    else:
        group["row_samples"] = []
    damaged = observed(event)
    for pair in ([good, damaged], [damaged, good]):
        result = wait_row(pair, complete=True)
        assert result is not None
        assert result["ok"] == {"ms": 20, "n": 2}
        assert "row_samples" not in result and "private" not in json.dumps(result)
        assert "identical repeats" not in " ".join(render_waits(result))
