"""Cross-check serial loyalty attempts, UI plans, stand traffic and independent reads."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from uuid import UUID

from bundle_plugin import routes
from channel_module import paired
from loyalty_replay import CASES, FAULTS

from testence.config import Settings
from testence.contracts import load_plan
from testence.controls import declared_controls, evaluate_negative_proof
from testence.export import LoadedRun
from testence.ui_policy import ui_plan_errors_batch

FAIL = {
    "spend-amount": "loyalty.ru.core-297.guest.amount",
    "reward-again": "loyalty.ru.core-299.guest.active",
}
READS = {"spend": 5, "reward": 6}
ORACLES = {"spend": {"ui": 19, "custom": 10}, "reward": {"ui": 22, "custom": 13}}


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def trace(events):
    # Compare structural UI decisions, without logging entered values or network paths.
    keys = "kind case_id variant_id step depth intent target weakenings source_line status children operation".split()
    contexts = {}
    rows = []
    for event in events:
        if event["kind"] not in {"step.start", "step.end", "native.used"}:
            continue
        row = {key: event[key] for key in keys if key in event}
        op = row.get("operation")
        if op and "browser_context" in op:
            token = op["browser_context"]
            assert UUID(token).version == 4
            row["operation"] = {**op, "browser_context": contexts.setdefault(token, len(contexts))}
        rows.append(row)
    starts = [(e["case_id"], e["step"]) for e in events if e["kind"] == "step.start"]
    ends = [(e["case_id"], e["step"]) for e in events if e["kind"] == "step.end"]
    assert starts and len(starts) == len(set(starts)) and Counter(starts) == Counter(ends)
    return rows


def capture(events):
    values = {}
    for event in events:
        if event["kind"] == "assertion":
            key = (event["case_id"], event["variant_id"], event["claim_id"], event["assertion_id"])
            assert key not in values
            values[key] = json.dumps(event["actual"], sort_keys=True, allow_nan=False)
    return values


def clock(root, mode, kinds):
    totals = []
    for kind in kinds:
        record = load(root / (kind + ".json"))
        assert record["done"] and record["kind"] == kind and record["mode"] == mode
        times = record["reads_ns"]
        assert len(times) == READS[kind] and min(times) > 0
        if mode != "raw":
            assert record["closed"] == "closed" and record["launch_ns"] > 0
            op = "read" if kind == "reward" else kind
            assert [k for k, _ in record["exchanges"]] == ["open", *[op] * len(times), "retire"]
        before = record["before_ns"]
        setup = record["open_ns"]
        totals.append((before, setup, times[0], sum(times), record["close_ns"], record["total_ns"]))
    return [sum(col) / 1e6 for col in zip(*totals, strict=True)]


def verify(suite, root):
    from stand import compare

    meta = load(root / "completed.json")
    mode = meta["mode"]
    control = meta["control"]
    name = meta["name"]
    assert name == root.name + "-" + mode and mode in {"raw", "early", "strict"}
    timing = load(root / "timing.json")
    assert timing["code"] == meta["code"] == int(bool(control))
    active = declared_controls(Settings.load(suite).extra)[control] if control else None
    kinds = [FAULTS[control]] if control else list(CASES)
    if meta.get("reverse", False):
        assert not control
        kinds.reverse()
    cases, events = compare.serial_cases(suite / "runs" / name, control=active)
    run = LoadedRun.from_events(events)
    assert not run.integrity_errors and run.run_id == name
    assert [(t.case_id, t.variant_id) for t in run.tests] == [(CASES[k], "default") for k in kinds]
    assert set(cases) == {(CASES[k], "default") for k in kinds}
    assert all(not t.rerun and not t.reruns for t in run.tests)
    plans = []
    for kind in kinds:
        plan = load_plan(suite / "specs" / f"loyalty-{kind}.md")
        plans.append(plan)
        case = cases[CASES[kind], "default"]
        required = {(a.claim_id, a.id): a.oracle for a in plan.assertions if a.required}
        assert Counter(required.values()) == ORACLES[kind]
        evidence = [e for e in events if e.get("case_id") == CASES[kind]]
        assert {
            (e["claim_id"], e["assertion_id"]): e["oracle_kind"]
            for e in evidence
            if e["kind"] == "assertion"
        } == required
        assert sum(e["kind"] == "oracle" for e in evidence) == ORACLES[kind]["custom"]
        assert [(e["method"], e["status"]) for e in evidence if e["kind"] == "api.request"] == [
            ("POST", 200)
        ]
        assert len(required) == len(plan.assertions) == (29 if kind == "spend" else 35)
        assert case.plan == plan.digest and case.declared == required
        assert case.required == case.observations.keys() == required.keys() == case.expected.keys()
        failed = {
            aid for (_, aid), (_, outcome) in case.observations.items() if outcome == "failed"
        }
        assert failed == ({FAIL[control]} if control else set())
    assert all(
        (t.status, t.assurance) == (("failed", "violated") if control else ("passed", "verified"))
        for t in run.tests
    )
    assert run.run_status == ("failed" if control else "passed")
    errors = ui_plan_errors_batch(run, plans)
    if not control:
        assert not any(errors), [len(e) for e in errors]
        assert sum(e["kind"] == "step.start" for e in events) == 180
        assert sum(e["kind"] == "step.end" and "operation" in e for e in events) == 93
        assert sum(e["kind"] == "native.used" for e in events) == 28
    values = capture(events)
    assert len(values) == sum(len(p.assertions) for p in plans)
    flow = trace(events)
    path = root / "15158.jsonl"
    methods = [
        json.loads(line)
        for line in Path(str(path) + ".methods").read_text(encoding="utf-8").splitlines()
    ]
    traffic = paired(routes(path, 15158), methods)
    writes = Counter({k: v for k, v in traffic.items() if k[1] not in {"GET", "HEAD", "OPTIONS"}})
    assert writes
    costs = clock(root, mode, kinds)
    total = timing["ns"] / 1e6
    stand = int((root / "stand-ms.txt").read_text(encoding="utf-8-sig"))
    print(
        name,
        len(values),
        len(flow),
        sum(writes.values()),
        [round(t, 3) for t in costs],
        round(total, 3),
        stand,
        flush=True,
    )
    return run, cases, flow, values, writes, costs, total, stand


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("tags", nargs="+")
    args = parser.parse_args()
    sys.path.append(str(args.suite))
    from stand import compare

    normal = []
    negatives = []
    for tag in args.tags:
        sample = verify(args.suite, args.folder / ("s8361-" + tag))
        if sample[0].run_status == "failed":
            negatives.append(sample)
        else:
            normal.append(sample)
    base = normal[0]
    for subject in normal[1:]:
        assert set(base[1]) == set(subject[1])
        for key, before in base[1].items():
            after = subject[1][key]
            assert before.source == after.source and before.policy == after.policy
        review = compare.expectations(base[1], subject[1])
        assert review["same_proof"] == 64 and not review["changes"]
        assert base[3] == subject[3]
        # Compare whole event sequences in the declared order for each run.
        ordered = [
            row for test in subject[0].tests for row in base[2] if row["case_id"] == test.case_id
        ]
        assert len(ordered) == len(base[2]) and ordered == subject[2]
        assert base[4] == subject[4]
    if negatives:
        assert len(negatives) == 2
        for ordinary in normal:
            proof = evaluate_negative_proof(ordinary[0], [s[0] for s in negatives])
            assert proof["counts"]["proven"] == 2
            found = [
                e for row in proof["variants"]["bindings"] for e in row["failed_assertion_ids"]
            ]
            assert sorted(found) == sorted(FAIL.values())
        print("two targeted controls for every ordinary run")
    print("verified", len(normal), "ordinary", len(negatives), "controls")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
