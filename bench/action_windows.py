"""Measure the reviewed UI gate on unmodified and deliberately incomplete step_scale events."""

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path
from statistics import median


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--source", type=Path, default=Path("src"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.source.resolve()))
    from testence.contracts import load_plan
    from testence.export import LoadedRun
    from testence.metrics import load_run
    from testence.ui_policy import ui_plan_errors

    root = args.root
    plan = load_plan(root / "plan.json")
    metadata = json.loads((root / "result.json").read_text(encoding="utf-8"))
    path = root / "runs" / metadata["id"]
    run = LoadedRun.from_events(load_run(path), path)
    assert len(run.tests) == metadata["cases"] and not run.integrity_errors
    assert all(t.assurance == "verified" and not t.reruns for t in run.tests)
    assert not ui_plan_errors(run, plan)
    ms = []
    for _ in range(25):
        start = time.perf_counter()
        errors = ui_plan_errors(run, plan)
        ms.append((time.perf_counter() - start) * 1000)
        assert not errors

    # Exercise only this predicate, without rewriting the evidence directory or CI receipt.
    seen = Counter()
    kept = []
    for e in run.events:
        method = (e.get("operation") or {}).get("method")
        if e["kind"] in {"step.start", "step.end"} and method in ("fill", "click"):
            key = e["proof_id"], method, e["kind"]
            seen[key] += 1
            if seen[key] > 1:
                continue
        kept.append(e)
    steps = metadata["steps"]
    assert len(seen) == 4 * len(run.tests) and set(seen.values()) == {steps}
    removed = len(run.events) - len(kept)
    run.events = kept
    problems = ui_plan_errors(run, plan)
    rules = plan.extensions["x-testence-ui"]
    pinned = any("actions_after" in rule for rule in rules.values())
    if pinned:
        expected = {
            f"{t.nodeid} / a.visible.{i}: missing ordered UI action fill after a.visible.{i - 1} and before check"
            for t in run.tests
            for i in range(2, steps + 1)
        }
        assert set(problems) == expected and len(problems) == len(expected)
    else:
        assert not problems
    row = dict(
        id=metadata["id"],
        plan_digest=plan.digest,
        actions_after=pinned,
        median_ms=round(median(ms), 3),
        iterations=len(ms),
        removed_events=removed,
        missing_actions=len(problems),
    )
    with args.out.open("x", encoding="utf-8") as file:
        json.dump(row, file, indent=2)
        file.write("\n")
    print(row["id"], row["median_ms"], row["missing_actions"])


if __name__ == "__main__":
    main()
