"""Inject a single recorded client event at each boundary in a copy of the receipt."""

import argparse
import json
import time
from collections import Counter
from pathlib import Path
from statistics import median, quantiles

from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors


def main(directory):
    plan = load_plan(directory.parents[1] / "approved.json")
    run = LoadedRun.from_events(load_run(directory))
    assert not ui_plan_errors(run, plan)
    events = run.events
    sample = next(row for row in events if row["kind"] == "api.request")
    ends = [
        i
        for i, row in enumerate(events)
        if row["kind"] == "step.end" and row.get("operation", {}).get("method") == "expect_text"
    ]
    assert len(ends) == 6
    counts = Counter()
    for i, (start, stop) in enumerate(zip(ends[:-1], ends[1:], strict=True), 1):
        for pos in range(start + 1, stop + 1):
            for method in ("GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE", None):
                injected = {**sample, "method": method, "event_id": "controller:9999"}
                events.insert(pos, injected)
                try:
                    errors = ui_plan_errors(run, plan)
                finally:
                    events.pop(pos)
                if method in ("GET", "HEAD", "OPTIONS"):
                    assert not errors, (i, pos, errors)
                    counts["allowed"] += 1
                else:
                    assert len(errors) == 1 and f" / a.{i}: unexpected test API" in errors[0], (
                        i,
                        pos,
                        errors,
                    )
                    counts["blocked"] += 1
    for pos, row in enumerate(events):
        if row["kind"] != "assertion":
            continue
        del events[pos]
        try:
            errors = ui_plan_errors(run, plan)
        finally:
            events.insert(pos, row)
        assert any(f" / {row['assertion_id']}: missing approved" in error for error in errors)
        counts["missing_assertion"] += 1
    assert counts["missing_assertion"] == 11
    samples = []
    for _ in range(500):
        start = time.perf_counter_ns()
        errors = ui_plan_errors(run, plan)
        samples.append((time.perf_counter_ns() - start) / 1e6)
        assert not errors
    print(
        json.dumps(
            dict(
                run=directory.name,
                events=len(events),
                counts=counts,
                p50=median(samples),
                p95=quantiles(samples, n=20, method="inclusive")[-1],
            )
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    main(parser.parse_args().directory.resolve())
