"""Audit one synthetic Testence Save proof without touching its original events."""

import argparse
import json
import shutil
import tempfile
from collections import Counter
from copy import deepcopy
from pathlib import Path

from testence.assurance import evaluate_attempt
from testence.ci import CIError, evaluate_ci
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.ui_policy import ui_plan_errors


def variants(source):
    yield "positive", source
    for change in (
        "duplicate",
        "hide",
        "optional",
        "integer",
        "absent",
        "wrong-claim",
        "different-oracle",
    ):
        data = deepcopy(source)
        begin = next(e for e in data if e["kind"] == "test.start")
        inventory = begin["assertions"]
        entry = next(i for i in inventory if i["id"] == "a.visible")
        if change in ("duplicate", "hide"):
            inventory.append({**entry, "required": False})
            if change == "hide":
                data = [e for e in data if e.get("assertion_id") != "a.visible"]
                for i, e in enumerate(data, 1):
                    e.update(seq=i, event_id=f"controller:{i}")
        elif change == "absent":
            inventory.remove(entry)
        elif change == "wrong-claim":
            entry["claim_id"] = "stored"
        elif change == "different-oracle":
            entry["oracle"] = "api"
        else:
            entry["required"] = 1 if change == "integer" else False
        yield change, data

    for key in (
        "variant_id",
        "worker",
        "attempt_id",
        "case_id",
        "test",
        "project_id",
        "run_id",
        "plan_digest",
        "test_digest",
        "policy_digest",
    ):
        for target in ("step", "read"):
            data = deepcopy(source)
            step = next(e["step"] for e in data if e.get("assertion_id") == "a.visible")
            changed = 0
            for event in data:
                if (
                    target == "step"
                    and event.get("step") == step
                    and event["kind"] in ("assertion", "step.start", "step.end")
                ) or (target == "read" and event.get("assertion_id") == "a.stored"):
                    event[key] = (
                        "sha256:" + "a" * 64 if key.endswith("_digest") else "synthetic-other"
                    )
                    changed += 1
            assert changed == (3 if target == "step" else 1)
            yield f"{target}-{key}", data


def main(root, path, require):
    approved = root / "approved.json"
    plan = load_plan(approved)
    source = [
        json.loads(line) for line in (path / "run.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len({e["proof_id"] for e in source if e["kind"] == "test.start"}) == 1
    counters = Counter()
    for name, data in variants(source):
        end = next(e for e in data if e["kind"] == "test.end")
        events = [e for e in data if e.get("proof_id") == end["proof_id"]]
        state = evaluate_attempt(events, end)
        run = LoadedRun.from_events(data)
        errors = ui_plan_errors(run, plan)
        result = {
            "attempt": state["assurance"] == "verified",
            "loaded": any(t.assurance == "verified" for t in run.tests),
            "review": not errors,
        }
        with tempfile.TemporaryDirectory() as working:
            scenario = Path(working) / path.name
            shutil.copytree(path, scenario)
            if name != "positive":
                (scenario / "run.jsonl").write_text(
                    "".join(json.dumps(e) + "\n" for e in data), encoding="utf-8"
                )
            for key, selected in (("ci", None), ("pinned", approved)):
                try:
                    receipt = evaluate_ci(
                        run_dir=scenario, run_id=path.name, test_exit=0, ui_plan=selected
                    )
                    result[key] = receipt["final_exit"] == 0
                    if "run has integrity errors" in receipt["quality"]["errors"]:
                        counters["integrity-" + key] += 1
                except CIError:
                    if name == "positive":
                        raise
                    result[key] = False
                    counters["invalid-" + key] += 1
        if name == "positive":
            assert all(result.values()), result
        else:
            counters.update(result)
            counters["mutations"] += 1
            if require:
                # Only a separate reviewed plan can distinguish a clean optional
                # declaration from an unapproved downgrade of the required flag.
                assert result["attempt"] == result["loaded"] == (name == "optional"), name
                assert not any(result[k] for k in ("review", "ci", "pinned")), name
                if name in ("duplicate", "hide"):
                    assert state["required_assertions"] == 2
                if name.startswith(("step-", "read-")):
                    assert state["observed_required_assertions"] == 1
        print(
            json.dumps(
                {"change": name, "accepted": result, "required": state["required_assertions"]}
            ),
            flush=True,
        )
    assert counters["mutations"] == 27
    print(json.dumps({"summary": counters}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("run")
    parser.add_argument("--require", action="store_true")
    args = parser.parse_args()
    main(args.project, args.project / "runs" / args.run, args.require)
