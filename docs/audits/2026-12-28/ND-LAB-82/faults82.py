"""Mutate copies only. Never count a diagnostic fingerprint as UI proof."""

import sys
from copy import deepcopy
from pathlib import Path

from report82 import LoadedRun, load_plan, order, read, read_raw_run, ui_plan_errors_batch


def controls(path):
    plan = load_plan(path / "plan.json")
    root = path / "runs" / read(path / "result.json")["run_id"]
    events = read_raw_run(root)
    (one,) = [e for e in events if e["kind"] == "test.start" and e["nodeid"].endswith("[0]")]
    rows = [e for e in events if e.get("proof_id") == one["proof_id"]]
    order(rows, 0)
    run = LoadedRun.from_events(events, root)
    assert ui_plan_errors_batch(run, [plan, plan]) == [[], []]
    count = 0
    for fault in ("omit", "api", "client", "context", "stale", "missing"):
        test = deepcopy(rows)
        (anchor,) = [e for e in test if e.get("assertion_id") == "a.pending"]
        (result,) = [e for e in test if e["kind"] == "step.end" and e["step"] == "s8"]
        if fault == "omit":
            test.remove(anchor)
        elif fault == "api":
            anchor["oracle_kind"] = "api"
        elif fault == "client":
            # Move the existing cleanup write to the reviewed transition.
            (post,) = [e for e in test if e["kind"] == "api.request" and e["method"] == "DELETE"]
            test.remove(post)
            click = next(e for e in test if e["kind"] == "step.start" and e["step"] == "s7")
            test.insert(test.index(click), post)
        elif fault == "context":
            for e in test:
                if e["kind"] in ("step.start", "step.end") and e["step"] == "s7":
                    e["operation"]["browser_context"] = "another"
        elif fault == "stale":
            result["fingerprint"]["text"] = "Pending"
        else:
            del result["fingerprint"]
        if fault in ("stale", "missing"):
            try:
                order(test, 0)
            except (KeyError, AssertionError):
                count += 1
                continue
            raise AssertionError(fault)
        # Rebuild the attempt in its original worker position.
        changed = events.copy()
        indexes = [i for i, e in enumerate(changed) if e.get("proof_id") == one["proof_id"]]
        for i, row in zip(indexes, test):
            changed[i] = row
        if len(test) < len(indexes):
            changed.pop(indexes[-1])
        altered = LoadedRun.from_events(changed, root)
        first, second = ui_plan_errors_batch(altered, [plan, plan])
        assert first == second and first and all("test_save[0]" in e for e in first)
        expect = {
            "omit": "a.pending",
            "api": "a.pending",
            "client": "unexpected test API request",
            "context": "missing ordered UI action click",
        }
        assert any(expect[fault] in e for e in first), (fault, first)
        count += 1
    assert read_raw_run(root) == events
    return count


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1])
    tests = [
        root / f"stock-{size}" / f"p0-{arm}"
        for size in ("small", "large")
        for arm in ("base", "scan")
    ]
    print("rejected", sum(controls(path) for path in tests))
