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
from testence.evidence.reader import order_run_events, read_pytest_shards
from testence.export import LoadedRun
from testence.ui_policy import ui_plan_errors_batch
from testence.variant_comparison import compare_all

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


def parallel_cases(path):
    from stand import compare

    physical = read_pytest_shards(path)
    assert {e["worker"] for e in physical} == {"controller", "gw0", "gw1"}
    assert all(
        e["run_id"] == path.name and "source_schema" not in e and e["kind"] != "ledger.damage"
        for e in physical
    )
    cases = {}
    for worker in ("controller", "gw0", "gw1"):
        shard = [e for e in physical if e["worker"] == worker]
        assert all(type(e["seq"]) is int and e["seq"] == i for i, e in enumerate(shard, 1))
        assert shard[0]["kind"] == "run.start" and shard[0]["xdist_dist"] == "loadfile"
        assert shard[-1]["kind"] == "run.end" and shard[-1]["run_status"] == "passed"
        if worker == "controller":
            assert not any(e["kind"] in {"test.start", "test.end", "assertion"} for e in shard)
            continue
        local = compare.cases_from_events(iter(shard))
        assert len(local) == 1 and cases.keys().isdisjoint(local)
        cases.update(local)
    order_run_events(physical)
    return cases, physical


def verify_schedule(root, mode, workers, kinds, events):
    records = [load(root / (kind + ".json")) for kind in kinds]
    assert workers in {1, 2} and mode in {"first", "strict", "ahead"}
    assert {r["worker"] for r in records} == ({"main"} if workers == 1 else {"gw0", "gw1"})
    assert workers == 1 or (mode != "ahead" and len(records) == 2)
    for i, (kind, r) in enumerate(zip(kinds, records, strict=True)):
        position = i if workers == 1 else 0
        assert r["position"] == position
        owner = "controller" if workers == 1 else r["worker"]
        assert {e["worker"] for e in events if e.get("case_id") == CASES[kind]} == {owner}
        begin = r["start_at"]
        guest = begin + r["before_ns"]
        start = r["launched_at"]
        ready = r["ready_at"]
        engine = r["engine_at"]
        assert begin <= engine - r["engine_ns"] < engine <= guest
        assert start < ready <= guest + r["open_ns"] < begin + r["total_ns"]
        if mode == "strict" or (mode == "first" and position):
            assert guest <= start
        elif position == 0:
            assert begin <= start < engine - r["engine_ns"]
        else:
            prior = records[i - 1]
            assert prior["start_at"] + prior["before_ns"] + prior["open_ns"] < start
            assert start + r["launch_ns"] <= prior["start_at"] + prior["total_ns"] <= begin
            assert prior["stage_ns"] >= r["launch_ns"]
        assert ("stage_ns" in r) == (mode == "ahead" and i + 1 < len(records))
    if workers == 2:
        assert max(r["start_at"] for r in records) < min(
            r["start_at"] + r["total_ns"] for r in records
        )


def verify(suite, root):
    from stand import compare

    meta = load(root / "completed.json")
    mode = meta["mode"]
    control = meta["control"]
    name = meta["name"]
    workers = meta.get("workers", 0)
    assert root.name.startswith("s8364-" if workers else "s8361-")
    assert name == root.name + "-" + mode
    assert mode in ({"strict", "first", "ahead"} if workers else {"raw", "early", "strict"})
    timing = load(root / "timing.json")
    assert timing["code"] == meta["code"] == int(bool(control))
    active = declared_controls(Settings.load(suite).extra)[control] if control else None
    kinds = [FAULTS[control]] if control else list(CASES)
    if meta.get("reverse", False):
        assert not control
        kinds.reverse()
    if workers == 2:
        assert not control
        cases, events = parallel_cases(suite / "runs" / name)
    else:
        cases, events = compare.serial_cases(suite / "runs" / name, control=active)
    run = LoadedRun.from_events(events)
    assert not run.integrity_errors and run.run_id == name
    actual = [(t.case_id, t.variant_id) for t in run.tests]
    expected = [(CASES[k], "default") for k in kinds]
    if workers == 2:
        assert Counter(actual) == Counter(expected)
    else:
        assert actual == expected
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
    if workers != 2:
        assert flow == [row for kind in kinds for row in flow if row["case_id"] == CASES[kind]]
    path = root / "15158.jsonl"
    methods = [
        json.loads(line)
        for line in Path(str(path) + ".methods").read_text(encoding="utf-8").splitlines()
    ]
    traffic = paired(routes(path, 15158), methods)
    writes = Counter({k: v for k, v in traffic.items() if k[1] not in {"GET", "HEAD", "OPTIONS"}})
    assert writes
    costs = clock(root, mode, kinds)
    if workers:
        verify_schedule(root, mode, workers, kinds, events)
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
    parser.add_argument("--series", choices=("s8361", "s8364"), default="s8361")
    args = parser.parse_args()
    sys.path.append(str(args.suite))
    from stand import compare

    normal = []
    negatives = []
    for tag in args.tags:
        sample = verify(args.suite, args.folder / (args.series + "-" + tag))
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
        # Concurrent workers can interleave. Preserve every event within each case.
        for case in CASES.values():
            assert [r for r in base[2] if r["case_id"] == case] == [
                r for r in subject[2] if r["case_id"] == case
            ]
        assert base[4] == subject[4]
        comparison = compare_all(
            args.suite / "runs" / base[0].run_id, args.suite / "runs" / subject[0].run_id
        )
        assert not comparison["changed"] and comparison["variants"]["retained"] == 2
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
