"""Find actions that can mask each other's absence within the same attempt."""

import argparse
import json
from itertools import combinations
from pathlib import Path

from matrix import categories, ensure, matrix, partition, violations

from testence.assurance import ui_steps
from testence.ui_policy import _action_index


def pairs(group):
    test, events, rules, steps, seen = group
    changes, initial, _ = matrix(group, fast=True)
    labels = categories(group, changes, initial)
    live = {k: r for k, r in rules.items() if k not in initial and seen[k]["outcome"] == "passed"}
    spans, index = _action_index(events)
    results = []
    count = 0
    for key, entries in index.items():
        candidates = [p for p in entries if labels[p[0]] == "matched_but_not_necessary"]
        for pair in combinations(candidates, 2):
            count += 1
            changed = events.copy()
            for _, end in pair:
                row = events[end]
                changed[end] = {**row, "operation": {**row["operation"], "dispatch": "not_called"}}
            reference = violations(live, ui_steps(changed), seen, changed, *_action_index(changed))
            reduced = {**index, key: [span for span in entries if span not in pair]}
            result = violations(live, steps, seen, events, spans, reduced)
            ensure(result == reference, "joint refusal differs")
            if result:
                results.append(
                    dict(
                        case=test["case_id"],
                        variant=test["variant_id"],
                        attempt=test["attempt_id"],
                        seq=[events[p]["seq"] for p, _ in pair],
                        method=key[-2],
                        lost=sorted(result),
                    )
                )
    return count, results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--specs", type=Path, default=Path("specs"))
    args = parser.parse_args()
    tested = 0
    found = []
    for group in partition(args.run, args.specs):
        n, rows = pairs(group)
        tested += n
        found.extend(rows)
    print(
        json.dumps({"run": args.run.name, "tested": tested, "found": len(found), "results": found})
    )


if __name__ == "__main__":
    main()
