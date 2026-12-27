"""Validate all 22 selected variants against each worker, starts, ends and the reviewed plan."""

import json
import sys
from copy import deepcopy
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "bench"))
from persistence_proof import OUTCOMES, PLAN  # noqa: E402

from testence.contracts import load_plan  # noqa: E402
from testence.metrics import read_raw_run  # noqa: E402
from testence.persistence import persistence_rules  # noqa: E402

NODES = [f"test_save.py::test_save[{name}]" for name in OUTCOMES]
WORKERS = {f"gw{i}" for i in range(4)}


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False)


def snapshot(row):
    return encode(
        {
            key: row[key]
            for key in (
                "nodeid",
                "parameters",
                "claims",
                "assertions",
                "case_id",
                "variant_id",
                "project_id",
                "plan_digest",
                "policy_digest",
            )
        }
    )


def declarations(events, approved, *, nodes=NODES, project="audit", claims=("visible", "stored")):
    inventory = {}
    starts = {}
    ends = {}
    for e in events:
        if e["kind"] == "collection.end":
            worker = e["worker"]
            assert worker in WORKERS and worker not in inventory
            assert e["selected"] == len(nodes) and e["deselected"] == e["errors"] == 0
            assert e["nodeids"] == [c["nodeid"] for c in e["cases"]] == nodes
            inventory[worker] = {c["nodeid"]: snapshot(c) for c in e["cases"]}
        elif e["kind"] in ("test.start", "test.end"):
            bucket = starts if e["kind"] == "test.start" else ends
            name = e["nodeid"]
            assert name not in bucket and e["worker"] in WORKERS
            assert e["project_id"] == project and e["case_id"] == "save"
            assert e["claims"] == list(claims) and encode(e["assertions"]) == approved
            bucket[name] = (e["worker"], e["proof_id"], snapshot(e))
    assert set(inventory) == WORKERS and set(starts) == set(nodes) and starts == ends
    assert len({data[1] for data in starts.values()}) == len(nodes)
    ordered = {name: data[2] for name, data in starts.items()}
    assert all(items == ordered for items in inventory.values())
    return ordered


def controls(events, approved):
    cases = next(e["cases"] for e in events if e["kind"] == "collection.end")
    start = next(e for e in events if e["kind"] == "test.start")
    end = next(e for e in events if e["kind"] == "test.end")
    for item, key, value in (
        (cases[0], "parameters", cases[1]["parameters"]),
        (cases[0]["assertions"][1], "expected", True),
        (cases[0]["assertions"][1], "required", 1),
        (start, "variant_id", "other"),
        (end["assertions"][0], "claim_id", "stored"),
        (end["assertions"][1]["persistence"], "method", "PUT"),
    ):
        old = item[key]
        item[key] = value
        try:
            declarations(events, approved)
        except AssertionError:
            print("rejected", key)
        else:
            raise AssertionError(f"accepted {key}")
        finally:
            item[key] = old
    declarations(events, approved)


def verify(roots):
    ref = None
    count = 0
    for root in roots:
        folders = sorted(root.glob("p*-*/result.json"))
        assert len(folders) == 12 and len(NODES) == 22
        for manifest in folders:
            data = json.loads(manifest.read_bytes())
            plan = manifest.parent / "plan.json"
            assert encode(json.loads(plan.read_bytes())) == encode(PLAN)
            records = [dict(a, required=True) for a in PLAN["assertions"]]
            records[1]["persistence"] = persistence_rules(load_plan(plan))["a.stored"].declaration()
            approved = encode(records)
            events = read_raw_run(manifest.parent / "runs" / data["id"])
            actual = declarations(events, approved)
            if ref is None:
                ref = actual
                controls(deepcopy(events), approved)
            assert actual == ref, manifest
            count += 1
    print(
        count,
        "runs",
        count * 4,
        "inventories",
        count * 4 * 22,
        "collected",
        count * 22,
        "start/end pairs",
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    verify([Path(v) for v in sys.argv[1:]])
