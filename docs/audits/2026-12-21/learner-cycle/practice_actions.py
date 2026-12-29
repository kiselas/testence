"""CORE-284. Test a separate upload index in a synthetic rehearsal, never on a saved run."""

import json
import sys
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from rehearsal import actions, check
from stand import probe_learner
from stand.probe_first import check_bindings
from stand.probe_practice import Practice, ui

from testence.assurance import ui_steps
from testence.dsl.steps import Actions, Capability, require_capabilities
from testence.ui_policy import BUILTIN_ENGINE_TYPES, _action_index

WINDOWS = {
    "mime": "first.comment",
    "signature": "mime.removed",
    "size": "signature.removed",
    "first": "size.removed",
    "second": "second.comment",
}
PICKER = ui.css(ui.PICKER).describe()


def upload(self, target, paths, intent=None):
    """Synthetic-only prototype. Use a distinct producer and preserve the original engine operation."""
    operation = self._operation("upload")
    operation.producer = "practice_actions.upload"
    with self.step(intent or "upload", target, _operation=operation):
        require_capabilities(self.engine, "upload", Capability.DOM, Capability.FILES)
        operation.invoke(self.engine.upload, target, paths)


def missing(events):
    steps = ui_steps(events)
    spans, _ = _action_index(events)
    outcomes = {e["assertion_id"]: e["outcome"] for e in events if e["kind"] == "assertion"}
    hits = []
    for first, last in spans.values():
        event, end = events[first], events[last]
        op = end.get("operation") or {}
        if (
            op.get("producer") == "practice_actions.upload"
            and op.get("engine_type") in BUILTIN_ENGINE_TYPES
            and op.get("method") == "upload"
            and op.get("dispatch") == "returned"
            and event.get("operation") == {**op, "dispatch": "not_called"}
            and end["status"] == "ok"
            and event.get("target") == PICKER
            and not event.get("weakenings")
        ):
            hits.append((first, last, event))
    rejected = set()
    for name, before in WINDOWS.items():
        anchor = ui.CLAIM + "." + before
        after = ui.CLAIM + "." + name + ".name"
        left, right = steps[anchor], steps[after]
        valid = [
            start
            for start, finish, record in hits
            if spans[id(left)][1] < start < finish < spans[id(right)][0]
            and all(
                left.get(k) == record.get(k) == right.get(k)
                for k in ("worker", "test", "attempt_id")
            )
        ]
        if len(valid) != 1 or outcomes[anchor] != "passed" or outcomes[after] != "passed":
            rejected.add(name)
    return rejected


def observe(plan, events):
    count = check_bindings(plan, events)
    check(not actions(plan, events), "existing action windows")
    uploads = [e["step"] for e in events if e["kind"] == "step.start" and e.get("target") == PICKER]
    check(len(uploads) == len(WINDOWS), "picker count")
    prototype = any(
        (e.get("operation") or {}).get("producer") == "practice_actions.upload" for e in events
    )
    check(missing(events) == (set() if prototype else set(WINDOWS)), "original receipt")
    start = perf_counter()
    for step, name in zip(uploads, WINDOWS, strict=True):
        removed = [e for e in events if e.get("step") != step]
        check(not actions(plan, removed), "baseline policy changed")
        if prototype:
            check(missing(removed) == {name}, "borrowed upload")
            for change in (
                {"attempt_id": "other"},
                {"test": "other"},
                {"worker": "other"},
                {"target": "other"},
                {"operation": {}},
                {"weakenings": ["fast"]},
            ):
                altered = [
                    dict(e, **change)
                    if e.get("step") == step
                    and (e["kind"] == "step.start" or "weakenings" not in change)
                    else e
                    for e in events
                ]
                check(missing(altered) == {name}, "missed altered upload")
            for change in ({"status": "failed"}, {"operation": {"dispatch": "raised"}}):
                altered = [
                    dict(e, **change) if e.get("step") == step and e["kind"] == "step.end" else e
                    for e in events
                ]
                check(missing(altered) == {name}, "missed failed call")
    print(
        "Upload audit",
        prototype,
        "UI",
        count,
        "existing missed",
        len(uploads),
        "prototype detected",
        45 if prototype else 0,
        "elapsed ms",
        round(1000 * (perf_counter() - start), 2),
    )  # noqa: T201
    return count


if __name__ == "__main__":
    Practice.projection = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    Practice.modes = ("base", "recovery")
    with patch.object(probe_learner, "check_bindings", observe):
        probe_learner.run(rebuild=False, scenario=Practice)
        with patch.object(Actions, "upload", upload):
            probe_learner.run(rebuild=False, scenario=Practice)
    print("History failures", Practice.missing)  # noqa: T201
    check(not Practice.missing, "missing visible decision history")
