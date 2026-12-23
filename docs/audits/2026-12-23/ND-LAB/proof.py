"""Measure both checks on a synthetic test_ui_policy recording, without replay."""

import json
import sys
import timeit
from copy import deepcopy
from pathlib import Path
from statistics import median

from testence.assurance import evaluate_attempt
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors


def measure(directory: Path):
    plan = load_plan(directory.parents[1] / "approved.json")
    run = LoadedRun.from_events(load_run(directory))
    assert plan.id == "shop.save" and run.tests[0].assurance == "verified"

    def review():
        return ui_plan_errors(run, plan)

    def evaluate():
        return evaluate_attempt(events, end)

    def attempt():
        rows = [e for e in run.events if e.get("test")]
        return rows, next(e for e in rows if e["kind"] == "test.end")

    events, end = attempt()
    assert evaluate()["assurance"] == "verified" and not review()
    print(
        "median us per call",
        {
            f.__name__: round(median(timeit.repeat(f, repeat=7, number=200)) * 5000, 2)
            for f in (evaluate, review)
        },
    )
    original = run.events
    for damage in (
        "api",
        "false",
        "numeric",
        "target",
        "missing",
        "extra_ui",
        "extra_api",
        "late_api",
        "foreign_api",
        "foreign_click",
        "early_click",
    ):
        rows = run.events = deepcopy(original)
        ui, api = [e for e in rows if e["kind"] == "assertion"]
        assert [ui["assertion_id"], api["assertion_id"]] == ["a.visible", "a.stored"]
        click = [e for e in rows if e.get("operation", {}).get("method") == "click"]
        if damage == "api":
            ui["actual"] = api["actual"]
        elif damage == "missing":
            del ui["actual"]
        elif damage == "target":
            ui["actual"]["target"] = "testid='different'"
        elif damage in ("false", "numeric"):
            ui["actual"]["matched"] = False if damage == "false" else 1
        elif damage.startswith("extra"):
            event = ui if damage == "extra_ui" else api
            rows.insert(rows.index(event), dict(event, outcome="failed"))
        elif damage == "late_api":
            rows.remove(api)
            rows.append(api)
        elif damage == "foreign_api":
            api["attempt_id"] = "other"
        elif damage == "foreign_click":
            for edge in click:
                edge["plan_digest"] = "other"
        else:
            start = next(e for e in rows if e["kind"] == "test.start")
            for edge in click:
                rows.remove(edge)
                rows.insert(rows.index(start), edge)
        events, end = attempt()
        result = evaluate()
        errors = review()
        print(
            json.dumps(
                {"damage": damage, "assurance": result["assurance"], "rejected": bool(errors)}
            )
        )
        if "--require" in sys.argv:
            assert result["assurance"] == "unverified" and errors


if __name__ == "__main__":
    measure(Path(sys.argv[1]))
