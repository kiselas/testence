"""Time the actual comparison call, including reads, without retaining its input."""

import json
import statistics
import sys
import time
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from testence import comparison, kernels, metrics
from testence.evidence import reader


def sample(root: Path) -> Counter:
    # Each wrapped call runs serially. Subtract nested time from its caller.
    stages = Counter()
    stack = ["other"]

    def measured(original, name):
        def run(*args, **kwargs):
            stack.append(name)
            start = time.perf_counter_ns()
            try:
                return original(*args, **kwargs)
            finally:
                ns = time.perf_counter_ns() - start
                stages[stack.pop()] += ns
                stages[stack[-1]] -= ns

        return run

    with ExitStack() as context:
        for module, name in [
            (metrics, "read_run_ledgers"),
            (reader, "_parse_complete_prefix"),
            (kernels, "parse_ledger"),
            (reader, "_event_issues"),
            (reader, "_manifest_issues"),
            (metrics, "reconcile_events"),
            (comparison, "_snapshot"),
        ]:
            context.enter_context(patch.object(module, name, measured(getattr(module, name), name)))
        start = time.perf_counter_ns()
        report = comparison.compare_runs(root / "nd058-214", root / "nd058-212")
        json.dumps(report, separators=(",", ":"))
        total = time.perf_counter_ns() - start
        stages["other"] += total
        assert report["counts"]["lost_required"] == 25
        assert sum(stages.values()) == total and min(stages.values()) >= 0
        stages["total"] = total
    return stages


if __name__ == "__main__":
    root = Path(sys.argv[1])
    sample(root)
    rows = [sample(root) for _ in range(5)]
    for name in sorted(rows[0]):
        milliseconds = [round(row[name] / 1e6, 1) for row in rows]
        print(name, milliseconds, statistics.median(milliseconds))
