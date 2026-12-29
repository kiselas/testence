"""A cached ordinary field never overrides the current key, policy or container."""

from copy import deepcopy
from typing import Any

import pytest

from testence.evidence.sanitize import (
    DEFAULT_POLICY,
    REDACTED,
    RedactionPolicy,
    _fixed_policy,
    redact_events,
    sanitize,
)


@pytest.mark.parametrize("value", [None, False, True, 0, 7, 0.0, -0.5, "repeat", ""])
@pytest.mark.parametrize("slot", ["NaMe", "FiElD", "Key", "header", "param", "PARAMETER"])
def test_warm_scalars_keep_the_current_field_and_name_rules(value, slot):
    public = {"actual": value, "value": value}
    hidden = {"actual": value, "value": value, "name": "ordinary", slot: "password"}
    events = [public, hidden, {"secret": value}, public]
    before = deepcopy(events)
    result = redact_events(events)
    assert events == before
    assert result == [sanitize(e) for e in events]
    assert result[1]["value"] == result[1]["actual"] == (None if value is None else REDACTED)
    assert result[2]["secret"] == REDACTED
    assert type(result[0]["actual"]) is type(result[3]["value"]) is type(value)
    assert result[0] is not result[3] and result[0] is not public


@pytest.mark.parametrize(
    "field,setting,key,text",
    [
        ("keys", "note", "note", "same text"),
        ("url_params", "ticket", "url", "https://example.test/?ticket=secretvalue"),
        ("pii", "email", "label", "sample@example.org"),
        ("pii", "phone", "label", "+1 202 555 0184"),
    ],
)
def test_direct_mutable_policy_revokes_old_read_decisions(field, setting, key, text):
    names: Any = set()
    policy = RedactionPolicy(**{field: names})
    assert not _fixed_policy(policy)
    row = {key: text}

    class Events(list):
        def __iter__(self):
            yield row
            names.add(setting)
            yield row

    first, second = redact_events(Events([row, row]), policy)
    assert first == row
    assert second == sanitize(row, policy=policy)
    assert text not in second[key] and REDACTED in second[key]


def test_withdrawing_an_explicit_allow_rule_applies_within_the_same_read():
    allowed: Any = {"pin"}
    policy = RedactionPolicy(allow_keys=allowed)

    class Events(list):
        def __iter__(self):
            yield {"pin": 123}
            allowed.clear()
            yield {"pin": 123}

    assert redact_events(Events(), policy) == [{"pin": 123}, {"pin": REDACTED}]


def test_only_builtin_immutable_policy_inputs_allow_reuse():
    class Label(str):
        pass

    class ProjectPolicy(RedactionPolicy):
        pass

    assert _fixed_policy(DEFAULT_POLICY)
    assert _fixed_policy(RedactionPolicy.from_config({"keys": ["amount"]}))
    assert not _fixed_policy(RedactionPolicy(keys=frozenset({Label("amount")})))
    assert not _fixed_policy(ProjectPolicy())


def test_string_subclass_cannot_equal_itself_into_an_earlier_safe_value():
    class Label(str):
        def __hash__(self):
            raise AssertionError("custom string used as a cached key")

    result = redact_events([{"label": "repeat"}, {"label": Label("repeat")}])
    assert result == [{"label": "repeat"}] * 2
    assert type(result[1]["label"]) is str


def test_mutable_descendants_are_rebuilt_even_for_a_repeated_input():
    raw: dict[str, Any] = {
        "nested": [{"label": "same", "duration": 0.0, "ok": True}, {"token": "same"}]
    }
    left, right = redact_events([raw, raw])
    assert left == right == sanitize(raw)
    left["nested"][0]["label"] = "mutated"
    assert right["nested"][0]["label"] == raw["nested"][0]["label"] == "same"
    assert right["nested"][1]["token"] == REDACTED


@pytest.mark.parametrize("empty", [[], {}])
def test_empty_containers_are_fresh_and_still_checked(empty):
    item = {"public": empty, "password": empty}
    one, two = redact_events([item, item])
    assert one["public"] == two["public"] == empty
    assert one["public"] is not two["public"] and one["public"] is not empty
    assert one["password"] == two["password"] == REDACTED


def test_subclass_length_cannot_hide_its_contents():
    class Rows(list):
        def __len__(self):
            return 0

    class Details(dict):
        def __len__(self):
            return 0

    raw = Rows([Details({"count": 1, "password": "private"})])
    assert redact_events([{"rows": raw}]) == [{"rows": [{"count": 1, "password": REDACTED}]}]
