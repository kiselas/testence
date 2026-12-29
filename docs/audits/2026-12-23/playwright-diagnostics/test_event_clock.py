"""Laboratory controls for event accounting without importing the application."""

import json
from hashlib import sha256
from unittest.mock import Mock

import pytest
from step_clock import _readiness, event_totals


@pytest.mark.parametrize(
    "value, expected",
    [(True, "ready"), (False, "pending"), (None, "unknown"), (0, "unknown"), (1, "unknown")],
)
def test_readiness_uses_only_a_boolean(value, expected):
    info = Mock()
    info.is_done.return_value = value
    assert _readiness(info) == expected
    info.is_done.assert_called_once_with()


def test_readiness_does_not_replace_a_failing_observation():
    info = Mock()
    info.is_done.side_effect = RuntimeError("private")
    assert _readiness(info) == "unknown"


@pytest.fixture
def receipt(tmp_path):
    steps = [[1, 12, 12, {"event": [2, 9, 1]}], [3, 15, 3, {}], [6, 14, 14, {"event": [1, 8, 0]}]]
    clock = json.dumps(steps).encode()
    (tmp_path / "step-clock.json").write_bytes(clock)
    parts = [[1, {"ready": [1, 2, 0], "pending": [1, 7, 1]}], [6, {"unknown": [1, 8, 0]}]]
    data = {"clock": sha256(clock).hexdigest(), "events": parts}

    def read():
        (tmp_path / "event-clock.json").write_text(json.dumps(data), encoding="utf-8")
        return event_totals(tmp_path, steps)

    return read, data


def test_readiness_accounts_for_all_calls_and_errors(receipt):
    read, _ = receipt
    assert read() == {"ready": [1, 2, 0], "pending": [1, 7, 1], "unknown": [1, 8, 0]}


@pytest.mark.parametrize(
    "damage",
    [
        "hash",
        "missing",
        "extra",
        "swap",
        "bool_seq",
        "other_step",
        "extra_key",
        "unknown_label",
        "empty",
    ],
)
def test_unmatched_event_rows_are_rejected(receipt, damage):
    read, data = receipt
    rows = data["events"]
    if damage == "hash":
        data["clock"] = "0" * 64
    elif damage == "missing":
        rows.pop()
    elif damage == "extra":
        rows.append(rows[1])
    elif damage == "swap":
        rows.reverse()
    elif damage == "bool_seq":
        rows[0][0] = True
    elif damage == "other_step":
        rows[0][0] = 3
    elif damage == "extra_key":
        data["unexpected"] = 1
    elif damage == "unknown_label":
        rows[0][1]["delivered"] = rows[0][1].pop("ready")
    else:
        rows[0][1] = {}
    with pytest.raises(ValueError):
        read()


@pytest.mark.parametrize(
    "bad",
    [
        [1, 6, 1],
        [1, 8, 1],
        [2, 7, 1],
        [1, 7, 0],
        [1, 7, 2],
        [True, 7, 1],
        [1, 7, True],
        [1, 7.0, 1],
        [0, 7, 0],
        [1, -7, 1],
        None,
        [],
    ],
)
def test_event_partition_must_preserve_nanoseconds_count_and_failures(receipt, bad):
    read, data = receipt
    data["events"][0][1]["pending"] = bad
    with pytest.raises(ValueError):
        read()
