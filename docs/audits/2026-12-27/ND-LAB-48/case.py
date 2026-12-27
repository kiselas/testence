"""Template for the synthetic test module written by session_scale."""

import os
from pathlib import Path

import pytest

import testence
from testence.engine import Target
from testence.oracle import ExpectedState

assert Path(testence.__file__).resolve().parent.parent == Path(os.environ["PYTHONPATH"])


@pytest.mark.parametrize("number", range(12))
@pytest.mark.testence(plan="plan.json", case_id="save", claims=["selection", "visible", "stored"])
def test_save(ex, testence_api, number):
    value = f"order-{number}"
    message = Target("testid", "message")
    selection = Target("testid", "selection")
    try:
        assert testence_api.get_fresh("/state").json == {"order": None}
        ex.goto("/form")
        ex.expect_text(message, "Pending")
        ex.expect_text(selection, "Empty")
        ex.fill(Target("role", "textbox", name="Order"), value)
        for dish in (12, 54, 93):
            ex.click(Target("css", f"#catalog > .dish{dish} > button"))
        ex.expect_text(selection, "12,54,93", assertion_id="a.selection", claim_id="selection")
        ex.click(Target("role", "button", name="Save"))
        ex.expect_text(message, "Saved", assertion_id="a.visible", claim_id="visible")
        ex.verify_state(
            "stored",
            lambda: testence_api.get_fresh("/state"),
            ExpectedState.fields("my order", {"order": value, "selection": "12,54,93"}),
            assertion_id="a.stored",
            claim_id="stored",
        )
    finally:
        assert testence_api.delete("/state").status == 204
        assert testence_api.get_fresh("/state").json == {"order": None}
