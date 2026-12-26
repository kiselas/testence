"""Challenge the UI dispatch and typed evidence in the synthetic save receipts."""

import sys
from copy import deepcopy
from itertools import groupby
from pathlib import Path
from unittest.mock import patch

from compare import browser, cycle, preview


def inspect_receipts(rows, log):
    for row, (name, group) in zip(rows, groupby(log, key=lambda e: e["test"]), strict=True):
        assert name == row["case"]
        events = list(group)
        starts = [e for e in events if e["kind"] == "step.start"]
        ends = [e for e in events if e["kind"] == "step.end"]
        assert len(starts) == len(ends) == cycle.COUNT + 5
        for number, (start, end) in enumerate(zip(starts[1:], ends[1:], strict=True), 2):
            assert start["step"] == end["step"] == f"s{number}"
            method = {2: "fill", cycle.COUNT + 4: "click"}.get(number, "expect_text")
            dispatch = (
                "raised" if number == cycle.COUNT + 5 and row["fault"] == "wrong-ui" else "returned"
            )
            assert start["weakenings"] == [] and end.get("weakenings", []) == []
            for event, state in ((start, "not_called"), (end, dispatch)):
                assert event["operation"] == {
                    "producer": f"testence.dsl.steps.Actions.{method}",
                    "engine_type": "testence.engine.playwright_cdp.PlaywrightCdpEngine",
                    "method": method,
                    "dispatch": state,
                }
            if 4 <= number <= cycle.COUNT + 3:
                k = number - 4
                assert end["fingerprint"] == preview(
                    k, f"{k} box {row['direction']} {row['i'] + 1} {row['fault']}"
                )
        for event in events:
            if event["kind"] == "assertion" and event["oracle_kind"] == "ui":
                assert event["expected"]["exact"] is True
                if event["outcome"] == "passed":
                    assert event["actual"]["matched"] is True
            if event["kind"] == "oracle":
                attempts = event["observation"]["attempts"]
                assert type(attempts) is int and attempts == 1


def challenge(path):
    rows = cycle.lines(path / "cycles.jsonl")
    log = cycle.lines(path / "source/run.jsonl")
    assert len(rows) == 48 and len(log) == 48 * (14 + 3 * cycle.COUNT) - 4
    inspect_receipts(rows, log)
    # Each edit must first pass the historical content checks on the same log.
    edits = [
        (
            "step.start",
            f"s{cycle.COUNT + 4}",
            "operation",
            "producer",
            "testence.api.ApiClient.post",
        ),
        ("step.end", f"s{cycle.COUNT + 4}", "operation", "engine_type", "testence.api.ApiClient"),
        ("step.start", "s2", None, "weakenings", ["optional"]),
        ("step.end", "s4", "fingerprint", "role", "button"),
        ("assertion", "s4", "expected", "exact", 1),
        ("assertion", "s4", "actual", "matched", 1),
        ("oracle", None, "observation", "attempts", True),
    ]
    for kind, step, field, key, value in edits:
        copy = list(log)
        (idx,) = [
            i
            for i, e in enumerate(log)
            if e["test"] == "ok-0-0-1" and e["kind"] == kind and e.get("step") == step
        ]
        copy[idx] = deepcopy(log[idx])
        target = copy[idx] if field is None else copy[idx][field]
        target[key] = value
        with patch.object(cycle, "lines", return_value=copy), patch("builtins.print"):
            cycle.verify(path, rows)
            browser.review.check_content(rows, copy)
        try:
            inspect_receipts(rows, copy)
        except AssertionError:
            continue
        raise AssertionError(f"accepted {kind} {step} {field} {key}")
    print(path.name, len(rows), "checked", len(edits), "historically accepted, now rejected")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for arg in sys.argv[1:]:
        challenge(Path(arg))
