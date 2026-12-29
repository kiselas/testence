"""Verify adapter ownership and the object shape independently of the frozen R1 corpus."""

import json

import pytest

from testence.evidence import Event
from testence.identity import adapt_event


@pytest.mark.parametrize("schema", ["testence/1", "testence/2"])
def test_adapting_does_not_modify_a_callers_event(schema):
    original = {"v": schema, "project_id": "shop", "run_id": "login", "event_id": "reader:1"}
    snapshot = original.copy()
    result = adapt_event(original)
    assert result is not original and original == snapshot
    assert "run" in result


def test_adapting_lists_every_missing_current_identity_field_in_order():
    with pytest.raises(ValueError, match="missing project_id, run_id, event_id$"):
        adapt_event({"v": "testence/2", "run_id": "", "event_id": None})


def test_record_and_direct_adapter_reject_arrays_of_pairs():
    pairs = [("v", "testence/2"), ("project_id", "shop"), ("run_id", "r"), ("event_id", "c:1")]
    with pytest.raises(ValueError, match="JSON object"):
        Event.parse(json.dumps(pairs))
    with pytest.raises(ValueError, match="JSON object"):
        adapt_event(pairs)
