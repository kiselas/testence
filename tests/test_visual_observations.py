"""An expect_screenshot dispatch cannot replace a coherent pixel comparison."""

import pytest

from testence.assurance import evaluate_attempt, ui_steps
from tests.test_assurance_scope import _ui
from tests.test_ui_observations import reject

PIN = "sha256:" + "a" * 64


def receipt(*, pin=PIN, changed=0, limit=0):
    return {
        "schema": "testence/visual-comparison/1",
        "baseline_digest": pin,
        "profile": {"width": 10, "height": 10, "dpr": 1, "userAgent": "private-agent"},
        "channel_tolerance": 0,
        "max_changed_pixels": limit,
        "changed_pixels": changed,
        "total_pixels": 100,
        "changed_bbox": [0, 0, changed, 1] if changed else None,
        "outcome": "failed" if changed > limit else "passed",
        "artifacts": {
            name: {"path": f"visual-{'b' * 32}-{name}.png", "digest": "sha256:" + char * 64}
            for name, char in zip(("expected", "actual", "stability", "diff"), "cdef", strict=True)
        },
    }


def snapshot(changed=0, limit=0):
    events = _ui(False)
    start, begin, check, finish, end = events
    start["plan"]["schema"] = "testence/planspec/2"
    for edge in (begin, finish):
        edge["operation"].update(
            method="expect_screenshot", producer="testence.dsl.steps.Actions.expect_screenshot"
        )
    begin["target"] = None
    actual = receipt(changed=changed, limit=limit)
    check.update(expected={"baseline_digest": PIN}, actual=actual, outcome=actual["outcome"])
    if changed > limit:
        finish["status"] = "fail"
        end["status"] = "failed"
    return events


@pytest.mark.parametrize(
    ("changed", "limit", "expected"),
    [(0, 0, "verified"), (1, 1, "verified"), (2, 1, "violated"), (1, 0, "violated")],
)
def test_bound_comparison_and_allowance(changed, limit, expected):
    events = snapshot(changed, limit)
    assert ui_steps(events) == {"Dish": events[1]}
    result = evaluate_attempt(events, events[-1])
    assert result["assurance"] == expected
    assert result["observed_required_assertions"] == int(expected == "verified")


@pytest.mark.parametrize("changed", [0, 2])
@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("schema", "private"),
        ("baseline_digest", "sha256:" + "f" * 64),
        ("baseline_digest", None),
        ("profile", None),
        ("profile", {"width": True, "height": 10}),
        ("profile", {"width": 1, "height": 0}),
        ("error", "private"),
        ("channel_tolerance", True),
        ("channel_tolerance", 255),
        ("channel_tolerance", -1),
        ("max_changed_pixels", False),
        ("max_changed_pixels", 100),
        ("max_changed_pixels", 0.0),
        ("changed_pixels", False),
        ("changed_pixels", 2.0),
        ("changed_pixels", -1),
        ("changed_pixels", 101),
        ("total_pixels", True),
        ("total_pixels", 0),
        ("total_pixels", 8000001),
        ("total_pixels", 100.0),
        ("artifacts", {}),
        ("artifacts", []),
        ("outcome", "inconclusive"),
    ],
)
def test_invalid_receipt_neither_verifies_nor_attributes_a_product_defect(changed, key, value):
    events = snapshot(changed)
    events[2]["actual"][key] = value
    assert "screenshot" in str(reject(events))


@pytest.mark.parametrize("bad", [None, [], {}, {"matched": True}, {"error": "private"}])
def test_status_is_not_a_comparison(bad):
    events = snapshot()
    events[2]["actual"] = bad
    reject(events)


@pytest.mark.parametrize(
    "bad", [None, {}, {"baseline_digest": "private"}, {"baseline_digest": PIN, "extra": True}]
)
def test_missing_or_changed_pin(bad):
    events = snapshot()
    events[2]["expected"] = bad
    reject(events)


@pytest.mark.parametrize(
    ("changed", "box"),
    [
        (0, [0, 0, 1, 1]),
        (1, None),
        (1, [False, 0, 1, 1]),
        (1, [0, 0, 2, 2]),
        (2, [1, 1, 2, 2]),
        (2, [-1, 0, 2, 1]),
        (2, [0, 0, 11, 10]),
        (2, [0, 0, 2]),
        (2, [3, 0, 1, 1]),
        (2, "private"),
    ],
)
def test_impossible_difference_area(changed, box):
    events = snapshot(changed)
    events[2]["actual"]["changed_bbox"] = box
    reject(events)


@pytest.mark.parametrize(
    "fault",
    [
        "outside",
        "crossed",
        "kind",
        "missing",
        "extra",
        "digest",
        "opaque",
        "identical",
        "stability",
    ],
)
def test_corrupt_file_references(fault):
    events = snapshot(1)
    artifacts = events[2]["actual"]["artifacts"]
    entry = artifacts["actual"]
    if fault == "outside":
        entry["path"] = "../private/" + entry["path"]
    elif fault == "crossed":
        entry["path"] = entry["path"].replace("b" * 32, "a" * 32)
    elif fault == "kind":
        entry["path"] = artifacts["expected"]["path"]
    elif fault == "missing":
        del artifacts["diff"]
    elif fault == "extra":
        artifacts["private"] = entry
    elif fault == "digest":
        entry["digest"] = "sha256:" + "g" * 64
    elif fault == "opaque":
        artifacts["actual"] = 42
    elif fault == "identical":
        entry["digest"] = artifacts["expected"]["digest"]
    else:
        artifacts["stability"]["digest"] = artifacts["expected"]["digest"]
    reject(events)


@pytest.mark.parametrize("changed", [0, 1])
def test_decision_must_follow_recorded_pixel_threshold(changed):
    events = snapshot(changed)
    replacement = receipt(changed=1 - changed)
    replacement["outcome"] = events[2]["outcome"]
    events[2]["actual"] = replacement
    assert "pixel result" in str(reject(events))


def test_unavailable_capture_retains_inconclusive_status():
    events = snapshot()
    events[2].update(actual={"error": "private"}, outcome="inconclusive")
    events[3]["status"] = "fail"
    events[3]["operation"]["dispatch"] = "raised"
    events[-1]["status"] = "failed"
    assert evaluate_attempt(events, events[-1])["assurance"] == "inconclusive"
    events[2]["actual"] = receipt()
    reject(events)


def test_api_write_is_reported_even_with_an_invalid_comparison():
    events = snapshot()
    events[2]["actual"] = None
    events.insert(2, {"kind": "api.request", "method": "POST"})
    reasons = reject(events)
    assert any("unexpected test API request" in reason for reason in reasons)
    assert any("screenshot" in reason for reason in reasons)
