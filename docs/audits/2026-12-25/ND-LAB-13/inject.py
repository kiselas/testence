"""Inject a single client request around every typed gesture in a replay."""

import argparse
from collections import Counter
from copy import deepcopy
from pathlib import Path

from testence.assurance import evaluate_attempt
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors


def review(path, suffix, require):
    plan = load_plan(path / "approved.json")
    for folder in sorted((path / "runs").iterdir()):
        if folder.name.endswith("-collection"):
            continue
        events = load_run(folder)
        if any(e["kind"] == "test.start" and e["test"].endswith(suffix) for e in events):
            break
    else:
        raise AssertionError(suffix)
    assert not ui_plan_errors(LoadedRun.from_events(events), plan)
    end = next(e for e in events if e["kind"] == "test.end")
    counts = Counter()
    for i, event in enumerate(events):
        if event["kind"] != "step.start" or event.get("operation", {}).get("method") not in (
            "click",
            "fill",
        ):
            continue
        j = next(
            idx
            for idx, e in enumerate(events)
            if e["kind"] == "step.end" and e["step"] == event["step"]
        )
        for idx, key, value in [
            (i, "weakenings", None),
            (i, "weakenings", False),
            (j, "children", None),
            (j, "children", False),
            (j, "children", 1),
        ]:
            rows = deepcopy(events)
            if value is None:
                rows[idx].pop(key)
            else:
                rows[idx][key] = value
            errors = ui_plan_errors(LoadedRun.from_events(rows), plan)
            counts["damaged"] += 1
            counts["caught"] += bool(errors)
            if require:
                assert any("missing ordered UI action" in msg for msg in errors)
        for pos in (i, i + 1, j + 1):
            for method in ("GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE", None):
                rows = deepcopy(events)
                rows.insert(
                    pos,
                    {
                        **event,
                        "kind": "api.request",
                        "method": method,
                        "event_id": "controller:9999",
                    },
                )
                result = evaluate_attempt(rows, end)
                errors = ui_plan_errors(LoadedRun.from_events(rows), plan)
                if method in ("GET", "HEAD", "OPTIONS"):
                    counts["reads"] += 1
                    assert result["assurance"] == "verified" and not errors
                elif pos == i + 1:
                    counts["inside"] += 1
                    counts["reviewed"] += bool(errors)
                    counts["unverified"] += result["assurance"] == "unverified"
                    if require:
                        assert result["assurance"] == "unverified" and len(errors) == 1
                        assert any(
                            "unexpected test API request" in msg
                            for msg in result["assurance_reasons"]
                        )
                else:
                    counts["outside"] += 1
                    assert result["assurance"] == "verified"
    print(folder.name, dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--require", action="store_true")
    args = parser.parse_args()
    review(args.root / "ui-policy0", "test_real", args.require)
    review(args.root / "two-saves0", "test_save[True]", args.require)
