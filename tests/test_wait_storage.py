"""Keep sparse wait reports complete, ordered and independent across tests."""

from copy import deepcopy
from typing import Any

import pytest

from testence import timing
from testence.timing_waits import WaitOutcomes, summarize_operations, wait_row


def _event(*entries: dict[str, Any]) -> dict[str, Any]:
    return {
        "kind": "test.waits",
        "by_op": summarize_operations(list(entries)),
        "ops": len(entries),
        "waited_ms": round(sum(e["ms"] for e in entries), 1),
    }


def _plain() -> dict[str, Any]:
    return _event(
        {"op": "expect_text", "ms": 0.1, "ok": True, "confirmation": (5, 4900)},
        {"op": "expect_text", "ms": 0.2, "ok": False},
        {"op": "private operation", "ms": 0.3},
    )


def _read(*events: dict[str, Any]) -> WaitOutcomes:
    sample = WaitOutcomes()
    for event in events:
        sample.observe(event)
    assert not sample.invalid
    return sample


def test_deadlines_and_mixed_outcomes_do_not_need_detail_counters():
    sample = _read(_plain())
    row = wait_row([sample], complete=True)
    assert row is not None
    assert row["ok"] == {"n": 1, "ms": 0.1}
    assert row["failed"] == {"n": 1, "ms": 0.2}
    assert row["unknown"] == {"n": 1, "ms": 0.3}
    assert list(row["by_op"]) == ["expect_text", "other"]
    assert row["deadlines"]["expect_text"]["remaining_ms"] == 4.9
    assert sample.details is None


@pytest.mark.parametrize("op", ["observe_together", "expect_table"])
@pytest.mark.parametrize("condition", ["matched", "ambiguous", "mismatch", "unknown"])
def test_group_after_plain_attempt_still_requires_exact_partition(op, condition):
    event = _event({"op": op, "ms": 0.2, "ok": True, "condition": condition})
    sample = _read(_plain(), event)
    result = wait_row([sample], complete=True)
    assert result is not None
    assert result["ok"] == {"n": 2, "ms": 0.3}
    assert result["together_conditions"][condition] == {"n": 1, "ms": 0.2}
    event["by_op"][op]["conditions"][condition]["ms"] = 0.1
    sample.observe(event)
    assert sample.invalid
    assert wait_row([sample, _read(_plain())], complete=True) is None


@pytest.mark.parametrize("key", ["text_probes", "visibility_probes", "hidden_probes"])
@pytest.mark.parametrize("reverse", [True, False])
def test_misplaced_metric_cannot_be_hidden_by_plain_attempts(key, reverse):
    probes = _event(
        {"op": "expect_text", "ms": 1, "ok": True, "text_probes": (0, 0, 0)},
        {"op": "expect_visible", "ms": 1, "ok": True, "visibility_probes": (0, 0, 0)},
        {"op": "expect_hidden", "ms": 1, "ok": True, "hidden_probes": (0, 0, 0)},
    )
    wrong = _event({"op": "click", "ok": True, "ms": 1})
    events = [wrong, _plain(), probes]
    if reverse:
        events.reverse()
    expected = wait_row([_read(*events)], complete=True)
    assert expected is not None
    misplaced = expected.pop(key)
    assert misplaced["measured"] == 1
    wrong["by_op"]["click"][key] = next(g[key] for g in probes["by_op"].values() if key in g)
    assert wait_row([_read(*events)], complete=True) == expected
    assert wait_row((_read(e) for e in events), complete=True) == expected


@pytest.mark.parametrize("complete", [True, False])
@pytest.mark.parametrize("predecoded", [True, False])
def test_draining_rows_preserves_ties_and_per_test_evidence(complete, predecoded):
    end = {"kind": "run.end", "duration_ms": 40}
    events: list[dict[str, Any]] = [{"kind": "run.start"}]
    for name, duration, count in (("z", 10, 2), ("a", 10, 3), ("slow", 20, 0)):
        events.append(
            {"kind": "test.phase", "test": name, "phase": "call", "duration_ms": duration}
        )
        if count:
            events.append(
                {
                    "kind": "net",
                    "test": name,
                    "reads": [{"method": "GET", "path": "/x", "n": count}],
                }
            )
            events.append({**_plain(), "test": name})
    events.append(end)
    before = deepcopy(events)
    decoded = {id(e): _read(e) for e in events if e["kind"] == "test.waits"} if predecoded else None
    result = timing._from_reconciled("run", events, [end] if complete else [], _decoded=decoded)
    assert not decoded
    assert events == before
    assert result["tests"] == 3
    assert result["phases_ms"]["call"] == 40
    slow, first, second = result["by_test"]
    assert [r["test"] for r in result["by_test"]] == ["slow", "z", "a"]
    assert slow["wait_outcomes"] is slow["browser_reads"] is None
    assert result["browser_reads"]["gets"] == (5 if complete else None)
    assert first["browser_reads"]["gets"] == (2 if complete else None)
    assert second["browser_reads"]["gets"] == (3 if complete else None)
    if complete:
        first["wait_outcomes"]["ok"].clear()
        assert second["wait_outcomes"]["ok"] == {"n": 1, "ms": 0.1}
        assert result["wait_outcomes"]["ok"] == {"n": 2, "ms": 0.2}
    else:
        assert first["wait_outcomes"] is second["wait_outcomes"] is result["wait_outcomes"] is None
