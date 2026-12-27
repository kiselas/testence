"""An explicit inline diagnostic cannot turn an untimed legacy read into a measured one."""

import json

import pytest

from testence.timing_fingerprints import render_fingerprints
from tests.test_field_sample import BIND, FIELD, FP, PRIVATE, actions
from tests.test_state_budget import setup_clock
from tests.test_timing_fingerprints import collect, pair


def field(step="s1"):
    start, end = pair(
        step, method="expect_value", fingerprint=FP, fingerprint_source="visible_value"
    )
    del end["fingerprint_read_us"]
    for row in (start, end):
        row["operation"].update(
            engine_type="Browser", producer="testence.dsl.steps.Actions.expect_value"
        )
    return [start, end]


@pytest.mark.parametrize(
    ("payload", "empty", "errors"),
    [(FP, 0, 0), (False, 0, 1), (None, 1, 0), ({**FP, "text": PRIVATE}, 0, 1)],
)
def test_inline_diagnostic_keeps_the_wait_separate(monkeypatch, payload, empty, errors):
    engine, _, locator, _, _ = setup_clock(monkeypatch)
    locator.evaluate_all.return_value = ["matched", payload]
    ex, events = actions(engine)
    ex.expect_value(FIELD, PRIVATE, **BIND)
    result = collect(events)
    assert result["complete"] and result["inline"] == 1
    assert result["inline_fields"] == dict(n=1, empty=empty, errors=errors)
    assert result["n"] == result["errors"] == result["empty"] == 0 and result["ms"] is None
    assert result["invalid"] == result["unmeasured"] == 0 and not result["by_method"]
    text = " ".join(render_fingerprints(result, 1))
    assert "inline field diagnostics x1" in text
    assert PRIVATE not in text + json.dumps(result)


def test_old_field_and_measured_zero_are_not_inferred_from_blank_text():
    legacy = field("old")
    del legacy[1]["fingerprint_source"]
    measured = pair("measured", method="expect_value", us=0, fingerprint=FP)
    result = collect(legacy + measured + field())
    assert result["inline"] == result["unmeasured"] == result["n"] == 1
    assert result["ms"] == 0 and not result["complete"]
    assert result["by_method"]["expect_value"]["n"] == 1


@pytest.mark.parametrize(
    "damage",
    [
        {"fingerprint_source": None},
        {"fingerprint_source": "other"},
        {"fingerprint_kept": "stored"},
        {"fingerprint_read_us": 0},
        {"fingerprint_status": "empty"},
        {"fingerprint": None},
        {"fingerprint": {}},
        {"fingerprint": {**FP, "text": PRIVATE}},
        {"fingerprint": {**FP, "tag": "button"}},
        {"fingerprint": {**FP, "classes": [1]}},
        {"fingerprint": {**FP, "value": PRIVATE}},
        {"fingerprint": None, "fingerprint_status": "unknown"},
        {"status": "fail"},
        {"project_id": "different"},
        {"parameters": None},
        {"attempt": True},
    ],
)
def test_conflicting_markers_and_malformed_payloads_cannot_supply_inline_counts(damage):
    start, end = field()
    end.update(damage)
    result = collect([start, end])
    assert result["invalid"] == 1 and not result["complete"]
    assert result["inline"] == result["n"] == result["stored"] == 0
    assert "inline_fields" not in result
    assert PRIVATE not in json.dumps(result)


@pytest.mark.parametrize("damage", ["start", "producer", "engine", "mismatch", "method", "nested"])
def test_source_must_belong_to_one_bound_value_operation(damage):
    start, end = field()
    rows = [start, end]
    if damage == "start":
        start["fingerprint_source"] = "visible_value"
    elif damage == "mismatch":
        start["operation"]["engine_type"] = "Other"
    elif damage == "nested":
        child = pair("child")
        for item in child:
            item["depth"] = 1
        end.update(children=1, duration_ms=5)
        rows = [start, *child, end]
    else:
        for item in rows:
            op = item["operation"]
            if damage == "producer":
                op["producer"] = "adapter"
            elif damage == "engine":
                op.pop("engine_type")
            else:
                op["method"] = "click"
    result = collect(rows)
    assert result["invalid"] == 1 and result["inline"] == 0 and not result["complete"]
