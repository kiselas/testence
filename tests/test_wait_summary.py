"""An operation's outcome rows may share arithmetic but never mutable state."""

from copy import deepcopy
from itertools import product
from typing import Any

import pytest

from testence.timing_waits import WaitOutcomes, summarize_operations, wait_row


@pytest.mark.parametrize("first", [True, False, None])
@pytest.mark.parametrize("second", [True, False, None])
@pytest.mark.parametrize("last", [True, False, None])
def test_switch_outcomes_after_a_common_prefix(first, second, last):
    labels = {True: "ok", False: "failed", None: "unknown"}
    ledger: list[dict[str, Any]] = []
    for i, status in enumerate((first, first, second, first, last, second, last)):
        call = dict(op="expect_text", ms=(1.1, 0.2, 0.3, 0.0, 0.1, 0.7, 0.4)[i])
        if status is not None:
            call["ok"] = status
        ledger.append(call)
        ledger.append(dict(op="click", ms=0.1, ok=True))
    original = deepcopy(ledger)
    groups = summarize_operations(ledger)
    assert ledger == original
    assert groups["click"] == {"ms": 0.7, "n": 7, "outcomes": {"ok": {"ms": 0.7, "n": 7}}}
    expected = {}
    for status, name in labels.items():
        durations = [e["ms"] for e in ledger if e["op"] == "expect_text" and e.get("ok") is status]
        if durations:
            expected[name] = dict(n=len(durations), ms=sum(round(v * 10) for v in durations) / 10)
    assert groups["expect_text"] == {"n": 7, "ms": 2.8, "outcomes": expected}
    sample = WaitOutcomes()
    sample.observe(dict(by_op=groups, ops=14, waited_ms=3.5))
    projection = wait_row([sample], complete=True)
    assert projection is not None
    for name in labels.values():
        assert projection["by_op"]["expect_text"][name] == expected.get(name, dict(n=0, ms=0.0))
    for group in groups.values():
        for part in group["outcomes"].values():
            part.update(ms=999, n=999)
        assert group["n"] == 7 and group["ms"] < 3


def test_round_at_each_call_across_one_and_multiple_outcomes():
    ledger = [
        dict(op="custom", ms=ms, ok=ok)
        for ms, ok in product((0.05, 0.15, 0.25, 0.35), (True, False))
    ]
    ledger[:0] = [dict(op="custom", ms=0.05, ok=True) for _ in range(3)]

    def total(entries):
        result = 0.0
        for e in entries:
            result = round(result + e["ms"], 1)
        return dict(n=len(entries), ms=result)

    expected = total(ledger)
    expected["outcomes"] = {
        k: total([e for e in ledger if e["ok"] is ok])
        for ok, k in ((True, "ok"), (False, "failed"))
    }
    assert summarize_operations(ledger) == {"custom": expected}


def test_grouped_conditions_stay_independent_of_engine_outcomes():
    ledger = [
        dict(op="observe_together", ms=1.2, ok=True, condition="matched"),
        dict(op="observe_together", ms=3.3, ok=True, condition="mismatch"),
        dict(op="observe_together", ms=0.4, ok=False, condition="matched"),
        dict(op="observe_together", ms=0.3, ok=True, condition="ambiguous"),
        dict(op="observe_together", ms=0.6, ok=True),
    ]
    group = summarize_operations(ledger)["observe_together"]
    assert group == dict(
        n=5,
        ms=5.8,
        outcomes=dict(ok=dict(n=4, ms=5.4), failed=dict(n=1, ms=0.4)),
        conditions=dict(
            matched=dict(n=1, ms=1.2),
            mismatch=dict(n=1, ms=3.3),
            ambiguous=dict(n=1, ms=0.3),
            unknown=dict(n=1, ms=0.6),
        ),
    )
    group["conditions"]["matched"].clear()
    assert group["outcomes"]["ok"] == {"n": 4, "ms": 5.4}
