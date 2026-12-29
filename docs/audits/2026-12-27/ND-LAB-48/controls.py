"""Inject single faults after parsing. Keep all plan bindings and saved ledgers."""

import sys
from copy import deepcopy
from pathlib import Path

from measure import marks, read, trace

from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import read_raw_run
from testence.ui_policy import ui_plan_errors


def receipt(path):
    py = read(path / "python-gw0.json")
    data = read(path / "node-gw0.json")
    clicks = trace(py, data)[:3]
    triple = data["frames"][:3]
    delay = triple[0][-1][-1]
    marks(clicks, triple, delay)
    for name in ("lost", "untrusted", "reordered", "hidden", "late"):
        clone = deepcopy(triple)
        if name == "lost":
            clone.pop()
        elif name == "untrusted":
            clone[1][1] = False
        elif name == "reordered":
            clone.reverse()
        elif name == "hidden":
            clone[0][2] = False
        else:
            clone[0][0] = clicks[0]["window"][1] + 1
        try:
            marks(clicks, clone, delay)
        except (ValueError, AssertionError):
            print("rejected", name)
            continue
        raise AssertionError(name)
    for tag in ("checkElementStates", "mousePressed", "mouseReleased"):
        clone = deepcopy(data)
        rpc = next(r for r in data["calls"] if r[1] == "click")
        row = next(r for r in clone["cdp"] if rpc[2] <= r[2] < rpc[3] and r[4] == tag)
        clone["cdp"].remove(row)
        try:
            trace(py, clone)
        except (ValueError, AssertionError):
            print("rejected", tag)
            continue
        raise AssertionError(tag)


def ledger(path):
    plan = load_plan(path / "plan.json")
    events = read_raw_run(path / "runs" / ("session-" + path.name))
    assert not ui_plan_errors(LoadedRun.from_events(events, path), plan)
    first = next(e for e in events if e["kind"] == "test.start")
    for step in ("s5", "s6", "s7", "s9", "a.selection", "a.visible", "a.stored"):
        copy = list(events)
        if step.startswith("a."):
            event = next(
                e
                for e in events
                if e.get("proof_id") == first["proof_id"]
                and e["kind"] == "assertion"
                and e["assertion_id"] == step
            )
            copy.remove(event)
        else:
            indexes = [
                i
                for i, e in enumerate(events)
                if e.get("proof_id") == first["proof_id"]
                and e.get("step") == step
                and e["kind"] in ("step.start", "step.end")
            ]
            start, end = indexes
            assert events[start]["operation"]["method"] == "click"
            del copy[end]
            copy[start] = {
                **{
                    k: v
                    for k, v in events[start].items()
                    if k not in ("operation", "target", "step", "intent")
                },
                "kind": "api.request",
                "method": "POST",
                "url": "/save",
                "status": 201,
            }
        run = LoadedRun.from_events(copy, path)
        assert len(run.tests) == 12 and not run.integrity_errors
        assert all(t.assurance == "verified" for t in run.tests if t.proof_id != first["proof_id"])
        errors = ui_plan_errors(run, plan)
        assert errors and all(first["test"] in error for error in errors)
        if not step.startswith("a."):
            assert any("missing ordered UI action click" in error for error in errors)
        else:
            assert any(step in error for error in errors)
        print("rejected", step, errors[0])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    receipt(root)
    ledger(root)
