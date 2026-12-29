from __future__ import annotations

import json
from typing import Any

from testence._repeated_steps import RepeatedSteps


def _pair(intent="open", target=None, method=None, **end) -> tuple[dict[str, Any], dict[str, Any]]:
    start = {"intent": intent, "target": target, "case_id": "c1"}
    finish = {"status": "ok", "case_id": "c1", **end}
    if method is not None:
        finish["operation"] = {"method": method}
    return start, finish


def _feed(steps, *items):
    for key, ms in items:
        steps.add(*_pair(*key), ms)


def test_ranks_by_time_outside_largest_and_limit_cuts_rows_only():
    steps = RepeatedSteps()
    _feed(steps, (("spike",), 100.0), (("spike",), 0.1), (("spike",), 0.2))
    _feed(steps, (("steady",), 5.0), (("steady",), 5.0))
    _feed(steps, (("once",), 999.0))
    result = steps.result(limit=10)
    assert result["groups"] == 2
    steady, spike = result["rows"]
    assert (steady["count"], steady["self_ms"], steady["outside_largest_ms"]) == (2, 10.0, 5.0)
    assert (spike["count"], spike["self_ms"], spike["max_self_ms"]) == (3, 100.3, 100.0)
    assert spike["outside_largest_ms"] == 0.3
    limited = steps.result(limit=1)
    assert limited["groups"] == 2 and limited["rows"] == [steady]
    assert steps.result(limit=0)["rows"] == []


def test_capacity_omits_new_keys_but_known_groups_keep_counting():
    steps = RepeatedSteps(capacity=1)
    _feed(steps, (("a",), 1.0), (("b",), 2.0), (("a",), 3.0), (("b",), 4.0))
    result = steps.result(limit=5)
    assert result["groups"] == 1
    assert result["omitted_steps"] == 2
    assert [(r["count"], r["self_ms"]) for r in result["rows"]] == [(2, 4.0)]


def test_key_is_exact_intent_target_and_method():
    keys = [
        ("click", "#a", None),
        ("click", "#a", "GET"),
        ("click", "#a ", None),
        ("click", None, None),
        ("click", "", None),
        ("Click", "#a", None),
    ]
    steps = RepeatedSteps()
    for key in keys:
        _feed(steps, (key, 1.0), (key, 1.0))
    _feed(steps, (keys[0], 1.0))
    result = steps.result(limit=10)
    assert result["groups"] == 6
    assert result["omitted_steps"] == 0
    assert sorted(r["count"] for r in result["rows"]) == [2, 2, 2, 2, 2, 3]


def test_rows_are_anonymous_and_sample_comes_from_first_valid_observation():
    steps = RepeatedSteps()
    first = ("SECRET-INTENT", "SECRET-TARGET", "SECRET-METHOD")
    steps.add(*_pair(*first, worker="gw3", seq=7), 1.0)
    steps.add(*_pair(*first, worker="gw9", seq=8), 2.0)
    for _ in range(2):
        steps.add(*_pair("SECRET-B", worker="gw/../x", seq=True), 1.0)
        steps.add(*_pair("SECRET-C", seq=0), 1.0)
    steps.add(*_pair("SECRET-C", status="failed"), 50.0)
    steps.add(*_pair("SECRET-C", proof_id="SECRET-PROOF"), 50.0)
    result = steps.result(limit=10)
    assert result["groups"] == 3
    assert result["omitted_steps"] == 1
    expected_keys = {
        "count",
        "self_ms",
        "max_self_ms",
        "outside_largest_ms",
        "sample_worker",
        "sample_seq",
    }
    assert all(set(row) == expected_keys for row in result["rows"])
    samples = {(r["sample_worker"], r["sample_seq"], r["count"]) for r in result["rows"]}
    assert samples == {("gw3", 7, 2), (None, None, 2), ("controller", None, 2)}
    dumped = json.dumps(result)
    assert "SECRET" not in dumped and "c1" not in dumped
