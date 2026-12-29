"""Summarize declared target kinds, not inferred browser internals."""

import argparse
from collections import Counter
from pathlib import Path

from testence.metrics import load_run


def summarize(path):
    events = load_run(path)
    assert events[-1]["run_status"] in ("failed", "passed") and not events[-1].get(
        "integrity_errors"
    )
    starts = {}
    groups = Counter()
    costs = Counter()
    for e in events:
        if (
            e["kind"] not in ("step.start", "step.end")
            or e.get("operation", {}).get("method") != "click"
        ):
            continue
        key = tuple(
            e[k]
            for k in (
                "project_id",
                "case_id",
                "variant_id",
                "attempt_id",
                "proof_id",
                "worker",
                "step",
            )
        )
        if e["kind"] == "step.start":
            assert key not in starts and not e["weakenings"]
            starts[key] = e["target"]
        else:
            assert not e["children"]
            target = starts.pop(key)
            kind = target.partition("=")[0]
            if kind not in {"role", "testid", "text", "label", "placeholder", "css"}:
                kind = "other"
            group = (kind, e["status"])
            groups[group] += 1
            costs[group] += e["duration_ms"]
    assert not starts
    print(path.name, sum(groups.values()), round(sum(costs.values()), 1))
    for group in sorted(groups):
        print(*group, groups[group], round(costs[group], 1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path, nargs="+")
    for run in parser.parse_args().run:
        summarize(run)
