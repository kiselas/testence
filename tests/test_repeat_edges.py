"""Keep unsafe evidence visible in the profile without suggesting a repeat."""

import json
from typing import Any

import pytest

from testence._repeated_steps import RepeatedSteps, render_repeats
from testence.profiling import summarize


def pair(i, ms, method="click"):
    common = {"test": "test_save", "step": f"s{i}"}
    start: dict[str, Any] = dict(
        common, kind="step.start", intent="private", target="#private", weakenings=[]
    )
    end: dict[str, Any] = dict(common, kind="step.end", seq=i, status="ok", duration_ms=ms)
    if method:
        start["operation"] = {"method": method, "dispatch": "not_called"}
        end["operation"] = {"method": method, "dispatch": "returned"}
    return start, end


def check_exclusion(bad):
    repeats = RepeatedSteps(capacity=1)
    events = [*bad, *pair(2, 4), *pair(3, 5)]
    profile = summarize(events, repeated=repeats)
    assert profile["steps"] == 3 and profile["slow_steps"][0]["self_ms"] == 999
    result = repeats.result(5)
    assert result["groups"] == result["omitted_steps"] == 1
    (row,) = result["rows"]
    assert row["count"] == 2 and row["sample_seq"] == 2
    assert row["self_ms"] == 9 and row["outside_largest_ms"] == 4
    text = " ".join(render_repeats(result, 5))
    assert "Omitted ok steps: 1" in text
    assert "private" not in text + json.dumps(result)


@pytest.mark.parametrize("edge", [0, 1])
@pytest.mark.parametrize(
    "flags", [["fast-actionability"], ["private"], [False], None, False, {}, ""]
)
def test_weakened_or_malformed_step_cannot_inflate_a_repeat(edge, flags):
    bad = pair(1, 999)
    bad[edge]["weakenings"] = flags
    check_exclusion(bad)


@pytest.mark.parametrize("edge", [0, 1])
@pytest.mark.parametrize("op", [None, [], {}, {"method": []}, {"method": " "}, {"method": "fill"}])
def test_bad_or_changed_method_cannot_claim_the_first_slot(edge, op):
    bad = pair(1, 999)
    bad[edge]["operation"] = op
    check_exclusion(bad)


def test_opening_method_must_have_a_matching_end():
    bad = pair(1, 999)
    del bad[1]["operation"]
    check_exclusion(bad)


def test_legacy_methods_and_wrappers_are_separate_from_confirmed_methods():
    repeats = RepeatedSteps()
    events: list[dict[str, Any]] = []
    for i in range(1, 7):
        start, end = pair(i, i, None if i > 4 else "click")
        if i < 3:
            del start["operation"], start["weakenings"]
        events.extend((start, end))
    summarize(events, repeated=repeats)
    result = repeats.result(5)
    assert result["groups"] == 3 and result["omitted_steps"] == 0
    assert [(r["sample_seq"], r["count"], r["self_ms"]) for r in result["rows"]] == [
        (5, 2, 11),
        (3, 2, 7),
        (1, 2, 3),
    ]


def test_weakened_wrapper_and_failed_step_cannot_create_a_repeat():
    repeats = RepeatedSteps()
    weak = pair(1, 999, None)
    weak[0]["weakenings"] = ["private"]
    failed = pair(2, 30, None)
    failed[1].update(status="fail", weakenings=["private"])
    summarize([*weak, *failed, *pair(3, 4, None)], repeated=repeats)
    assert repeats.result(5) == {"groups": 0, "rows": [], "omitted_steps": 1}
