"""Synthetic in-memory policy scale model, never a run receipt or browser benchmark."""

import json
import sys
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

from attempt_batch import previous
from scenario_scale import measure

from testence import ui_policy
from testence.contracts import PlanSpec, load_plan
from testence.export import LoadedRun
from testence.identity import proof_id


def scenario_set(source, size):
    raw = json.loads((source / "approved.json").read_bytes())
    doc = dict(raw, claims=[], assertions=[], scenarios=[])
    rules = {}
    doc["x-testence-ui"] = rules
    for i in range(size):
        for claim in raw["claims"]:
            doc["claims"].append(dict(claim, id=f"{claim['id']}.{i}"))
        for item in raw["assertions"]:
            doc["assertions"].append(
                dict(item, id=f"{item['id']}.{i}", claim_id=f"{item['claim_id']}.{i}")
            )
        doc["scenarios"].append(
            dict(id=f"save.{i}", title=f"Save {i}", claims=[f"visible.{i}", f"stored.{i}"])
        )
        rules[f"a.visible.{i}"] = raw["x-testence-ui"]["a.visible"]
    digest = "sha256:" + sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()
    return PlanSpec.from_dict(doc, digest=digest)


def model(source, seed, size):
    plan = scenario_set(source, size)
    run = LoadedRun(run_id="synthetic-policy-scale", project_id=plan.project_id)
    (test,) = seed.tests
    template = [e for e in seed.events if e.get("proof_id") == test.proof_id]
    assert template[0]["kind"] == "test.start" and template[-1]["kind"] == "test.end"
    # Preserve the shape and order of each action and independent assertion.
    # This model tests ui_plan_errors only, without serialization or replay.
    for i, case in enumerate(plan.scenarios):
        nodeid = f"test_synthetic.py::test_order[{i}]"
        pid = proof_id(run.run_id, case.id, test.variant_id, test.attempt_id)
        run.tests.append(replace(test, name=nodeid, nodeid=nodeid, case_id=case.id, proof_id=pid))
        for e in template:
            row = dict(
                e,
                run=run.run_id,
                run_id=run.run_id,
                test=nodeid,
                proof_id=pid,
                case_id=case.id,
                plan_digest=plan.digest,
                claims=list(case.claims),
                seq=len(run.events) + 1,
                event_id=f"model:{len(run.events) + 1}",
            )
            if "plan" in e:
                row["plan"] = dict(e["plan"], digest=plan.digest)
            if "assertions" in e:
                row["assertions"] = [
                    dict(a, id=f"{a['id']}.{i}", claim_id=f"{a['claim_id']}.{i}")
                    for a in e["assertions"]
                ]
            if e["kind"] == "assertion":
                row.update(claim_id=f"{e['claim_id']}.{i}", assertion_id=f"{e['assertion_id']}.{i}")
            run.events.append(row)
    return run, plan


def check(source, run_id, sizes):
    before = previous()
    seed = LoadedRun.from_directory(source / "runs" / run_id)
    assert not ui_policy.ui_plan_errors(seed, load_plan(source / "approved.json"))
    for size in sizes:
        sample, plan = model(source, seed, size)

        def verify(errors):
            assert not errors, errors[:2]

        print(size, "synthetic events", len(sample.events))
        measure(
            size,
            "filled",
            (
                lambda: before.ui_plan_errors(sample, plan),
                lambda: ui_policy.ui_plan_errors(sample, plan),
            ),
            verify,
        )
        for i in sorted({0, size // 2, size - 1}):
            for kind, label in (("visible", "a.visible"), ("stored", "a.stored")):
                aid = f"{label}.{i}"
                index = next(j for j, e in enumerate(sample.events) if e.get("assertion_id") == aid)
                event = sample.events.pop(index)
                try:
                    assert event["claim_id"] == f"{kind}.{i}"
                    prior = before.ui_plan_errors(sample, plan)
                    actual = ui_policy.ui_plan_errors(sample, plan)
                    assert actual == prior and any(f" / {aid}:" in e for e in actual), actual[:2]
                    assert all(
                        err.startswith(f"test_synthetic.py::test_order[{i}] / {aid}:")
                        for err in actual
                    ), actual[:2]
                finally:
                    sample.events.insert(index, event)
        verify(ui_policy.ui_plan_errors(sample, plan))
        print("checked omissions", size)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    check(Path(sys.argv[1]), sys.argv[2], list(map(int, sys.argv[3:])))
