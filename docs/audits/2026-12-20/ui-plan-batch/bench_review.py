"""Run from NextDish tests_e2e/testence with the local ND-058 journals."""

import subprocess
import tempfile
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

from stand import review_ui as audit

from testence.ui_policy import ui_plan_errors_batch


def paired(name, before, after, count=8):
    reference = before()
    assert after() == reference
    series = [[], []]
    for i in range(count):
        for j in (0, 1) if i % 2 == 0 else (1, 0):
            fn = (before, after)[j]
            start = perf_counter_ns()
            value = fn()
            elapsed = (perf_counter_ns() - start) / 1e6
            assert value == reference
            series[j].append(round(elapsed, 3))
    a, b = map(median, series)
    print(
        name,
        series,
        "medians",
        round(a, 3),
        round(b, 3),
        "reduction",
        round(100 * (a - b) / a, 1),
        flush=True,
    )


def main():
    source = Path(".local/ui_policy_def0c97.py")
    spec = spec_from_file_location("testence._original_ui_policy", source)
    old = module_from_spec(spec)
    spec.loader.exec_module(old)
    current = audit.ui_policy
    with tempfile.TemporaryDirectory(dir=".local/tmp") as tmp:
        historical = []
        for stem in ("collaboration", "recovery"):
            path = Path(tmp) / f"banquet-{stem}.md"
            path.write_bytes(
                subprocess.check_output(
                    ["git", "show", f"1d300723:tests_e2e/testence/specs/{path.name}"]
                )
            )
            historical.append(audit.load_plan(path))
        plans = historical + [
            audit.load_plan(p)
            for p in sorted(Path("specs").glob("*.md"))
            if p.stem
            not in (
                "banquet-collaboration",
                "banquet-recovery",
                "banquet-lines",
                "banquet-revocation",
            )
        ]
        path = Path("runs/nd058-173")
        audit.read(path)
        run = audit.LoadedRun.from_events(audit.load_run(path))
        print(len(plans), len(run.tests), len(run.events))

        def baseline():
            return [old.ui_plan_errors(run, p) for p in plans]

        def candidate():
            return ui_plan_errors_batch(run, plans)

        assert len(plans) == 58 and len(run.tests) == 127
        assert sum(map(len, baseline())) == 78
        assert sum("expected exact plan text" in e for errors in baseline() for e in errors) == 6
        paired("policy", baseline, candidate)
        paired(
            "loaded-review", lambda: review(old, run, plans), lambda: review(current, run, plans)
        )

        def full(module):
            audit.read(path)
            loaded = audit.LoadedRun.from_events(audit.load_run(path))
            return review(module, loaded, plans)

        paired("with-ledger", lambda: full(old), lambda: full(current), 8)
        paired(
            "one",
            lambda: old.ui_plan_errors(run, plans[0]),
            lambda: current.ui_plan_errors(run, plans[0]),
            32,
        )
        assert source.exists()


def review(module, run, plans):
    with patch.object(audit, "ui_policy", module):
        return audit.review(run, plans)


if __name__ == "__main__":
    main()
