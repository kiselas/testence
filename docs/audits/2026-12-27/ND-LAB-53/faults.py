"""Only perturb in-memory copies after loading synthetic four-worker runs."""

import json
import sys
from copy import deepcopy
from pathlib import Path

from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import read_raw_run
from testence.ui_policy import ui_plan_errors_batch


def check(path, mode):
    data = json.loads((path / "result.json").read_bytes())
    root = path / "runs" / data["id"]
    events = read_raw_run(root)
    plan = load_plan(path / "plan.json")
    original = LoadedRun.from_events(events, root)
    assert not original.integrity_errors and len(original.tests) == 22
    assert {t.nodeid.split("[")[-1][:-1]: t.assurance for t in original.tests} == data["results"]
    total = bad = 0
    for name in ("stable", "delayed"):
        suffix = f"[{name}]"
        first, last = [
            e for e in events if e["kind"] == "api.request" and e["test"].endswith(suffix)
        ]
        assert last["attempts"] >= 3 and first["url"] == last["url"]
        assert first["response"]["body"]["stored"] == (name == "stable")
        assert last["response"]["body"]["stored"] is True
        pos = events.index(first)
        edits = [
            dict(method="HEAD"),
            dict(url=first["url"] + "-other"),
            dict(attempts=2),
            dict(response=None),
        ]
        if mode == "new":
            altered = deepcopy(first["response"])
            altered["body"] = {"stored": "replaced"}
            edits.extend([dict(response=altered), dict(event_id="gw0:9999")])
        for change in edits:
            copy = list(events)
            copy[pos] = dict(first, **change)
            run = LoadedRun.from_events(copy, root)
            assert not run.integrity_errors and len(run.tests) == 22
            (test,) = [t for t in run.tests if t.nodeid.endswith(suffix)]
            a, b = ui_plan_errors_batch(run, [plan, plan])
            assert a == b
            issues = [e for e in a if suffix in e]
            if mode != "before":
                # Also recheck the independent review after modifying a loaded report.
                loaded = LoadedRun.from_events(list(events), root)
                (initial,) = ui_plan_errors_batch(loaded, [plan])
                assert not any(suffix in e for e in initial)
                index = next(
                    i for i, e in enumerate(loaded.events) if e.get("event_id") == first["event_id"]
                )
                loaded.events[index] = copy[pos]
                (repeated,) = ui_plan_errors_batch(loaded, [plan])
                assert repeated == a
            total += 1
            if test.assurance == "verified" and not issues:
                bad += 1
            else:
                assert test.status == "passed" and test.assurance == "unverified"
                for errors in (issues, test.assurance_reasons):
                    assert any("a.stored" in e and "first fresh read" in e for e in errors)
            for x, y in zip(original.tests, run.tests, strict=True):
                if y is not test:
                    assert x == y
    print(path.name, total, bad, flush=True)
    return total, bad


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root, mode = Path(sys.argv[1]), sys.argv[2]
    assert mode in ("before", "legacy", "new")
    labels = ["new"] if mode == "new" else ["full", "shell"]
    results = [check(root / f"p{i}-{c}", mode) for i in range(6) for c in labels]
    total, bad = map(sum, zip(*results, strict=True))
    print("mutations", total, "false verifications", bad)
    assert bad == (total if mode == "before" else 0)
