"""Regression checks outside the frozen dropped-oracle corpus source."""

from testence.assurance import evaluate_attempt
from testence.export import LoadedRun
from tests.test_assurance import _assertion, _events


def test_api_inventory_cannot_hide_a_missing_assertion_behind_an_optional_alias():
    events = _events(_assertion())
    items = events[0]["assertions"]
    second = {**items[0], "id": "second"}
    items.extend([second, {**second, "required": False}])
    result = LoadedRun.from_events(events).tests[0]
    assert result.assurance == "unverified"
    assert "duplicate or missing assertion declaration ID" in result.assurance_reasons
    counts = evaluate_attempt(events, events[-1])
    assert counts["required_assertions"] == 2
    assert counts["observed_required_assertions"] == 1
