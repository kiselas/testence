"""Compare quality receipts for ambiguous failures and time 1,000 successful copies."""

import argparse
import importlib.util
import re
import sys
from copy import deepcopy
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

from each import variant

from testence import ci, ui_policy
from testence.evidence.reader import read_run_ledgers
from testence.export import LoadedRun
from testence.identity import proof_id

REF = re.compile(r" \[((?:gw[0-9]+|controller):[0-9]+)\]")


def module(path):
    name = "testence.previous_" + path.stem
    spec = importlib.util.spec_from_file_location(name, path)
    instance = importlib.util.module_from_spec(spec)
    sys.modules[name] = instance
    spec.loader.exec_module(instance)
    return instance


def inspect(root, versions):
    (path,) = (root / "runs").iterdir()
    view = LoadedRun.from_directory(path)
    assert len(view.tests) == 48 and not view.integrity_errors and view.run_status == "passed"
    assert len({test.nodeid for test in view.tests}) == 1
    assert len([t for t in view.tests if t.assurance == "verified"]) == 46
    refs = {
        e["variant_id"]: e["event_id"]
        for e in view.events
        if e["kind"] == "test.end"
        and e["worker"] == "gw3"
        and e["variant_id"] in {variant(300), variant(301)}
    }
    assert len(refs) == 2
    receipts = []
    for gate, policy in versions:
        with patch.dict(sys.modules, {"testence.ui_policy": policy}):
            receipts.append(
                gate.evaluate_ci(
                    run_dir=path,
                    run_id=path.name,
                    test_exit=0,
                    quality_mode="assurance",
                    ui_plan=root / "plan.json",
                )
            )
    before, after = receipts
    assert before["final_exit"] == after["final_exit"] == ci.QUALITY_FAILURE_EXIT
    clean = deepcopy(after)
    errors = after["quality"]["errors"]
    clean["quality"]["errors"] = [REF.sub("", e) for e in errors]
    assert clean == before
    assert len(errors) == 5
    assert set(REF.findall(errors[0])) == set(refs.values())
    assert sorted(REF.findall(" ".join(errors))) == sorted(list(refs.values()) * 3)
    for reason, width in (("missing approved ui proof", 300), ("no bound UI check", 301)):
        (message,) = [e for e in errors if reason in e]
        assert REF.findall(message) == [refs[variant(width)]]
    print(
        "verified",
        path.name,
        after["final_exit"],
        len(errors),
        *sorted(refs.values()),
        "identical after removing event references",
        flush=True,
    )


def replicated(root):
    # Reuse a complete browser recording to measure quality evaluation, not
    # execution time. All copies stay in memory and share one masked test name.
    (path,) = (root / "runs").iterdir()
    raw = read_run_ledgers(path)
    sample = next(e for e in raw if e["kind"] == "test.start" and e["worker"] == "gw0")
    template = [e for e in raw if e.get("proof_id") == sample["proof_id"]]
    assert template[0]["kind"] == "test.start" and template[-1]["kind"] == "test.end"
    run_id = sample["run_id"]
    start = next(e for e in raw if e["kind"] == "run.start" and e["worker"] == "controller")
    end = next(e for e in raw if e["kind"] == "run.end" and e["worker"] == "controller")
    events = [{k: v for k, v in start.items() if k != "xdist_dist"}]
    for i in range(1, 1001):
        aid = f"attempt-gw0-{i}"
        proof = proof_id(run_id, sample["case_id"], sample["variant_id"], aid)
        for event in template:
            seq = len(events)
            events.append(
                dict(event, attempt_id=aid, proof_id=proof, seq=seq, event_id=f"gw0:{seq}")
            )
    events.append(end)
    run = LoadedRun.from_events(events, path)
    assert len(run.tests) == 1000 and not run.integrity_errors and run.run_status == "passed"
    assert all(t.status == "passed" and t.assurance == "verified" for t in run.tests)
    print(
        "verified",
        path.name,
        len(run.tests),
        len(events),
        "in-memory successful copies",
        flush=True,
    )
    return run


def compare(root, versions, pairs, errors):
    run = replicated(root)
    jobs = [("assurance", None, 20), ("approved", root / "plan.json", 1)]
    if errors:
        affected = {run.tests[i].proof_id for i in (0, 999)}
        expected = {
            e["event_id"]
            for e in run.events
            if e["kind"] == "test.end" and e.get("proof_id") in affected
        }
        assert len(expected) == 2
        run = LoadedRun.from_events(
            [e for e in run.events if not (e["kind"] == "assertion" and e["proof_id"] in affected)],
            run.run_dir,
        )
        assert len(run.tests) == 1000 and run.run_status == "passed"
        assert {t.proof_id for t in run.tests if t.assurance != "verified"} == affected
        jobs = [("two-errors", None, 2), ("approved-two-errors", root / "plan.json", 1)]
    for name, plan, loops in jobs:
        times = [[], []]
        reference = None
        for i in range(pairs + 1):
            for slot in (i % 2, 1 - i % 2):
                gate, policy = versions[slot]
                with (
                    patch.dict(sys.modules, {"testence.ui_policy": policy}),
                    patch.object(gate, "_load_run", lambda *a, **kw: run),
                ):
                    start = perf_counter_ns()
                    for _ in range(loops):
                        receipt = gate.evaluate_ci(
                            run_dir=run.run_dir,
                            run_id=run.run_id,
                            test_exit=0,
                            quality_mode="assurance",
                            ui_plan=plan,
                        )
                    elapsed = (perf_counter_ns() - start) / 1e6 / loops
                if errors:
                    assert receipt["final_exit"] == ci.QUALITY_FAILURE_EXIT
                    messages = receipt["quality"]["errors"]
                    if slot == 1:
                        assert set(REF.findall(" ".join(messages))) == expected
                        receipt["quality"]["errors"] = [REF.sub("", e) for e in messages]
                else:
                    assert receipt["final_exit"] == 0 and not receipt["quality"]["errors"]
                if reference is None:
                    reference = receipt
                assert receipt == reference
                if i:
                    times[slot].append(elapsed)
        before, after = map(median, times)
        delta = [b - a for a, b in zip(*times, strict=True)]
        print(
            name,
            "before",
            round(before, 4),
            "after",
            round(after, 4),
            "delta",
            round(median(delta), 4),
            "faster",
            sum(v < 0 for v in delta),
            "/",
            pairs,
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("green", type=Path)
    parser.add_argument("negative", type=Path, nargs="+")
    parser.add_argument("--pairs", type=int, default=16)
    parser.add_argument("--errors", action="store_true")
    args = parser.parse_args()
    versions = [
        (module(args.baseline / "ci.py"), module(args.baseline / "ui_policy.py")),
        (ci, ui_policy),
    ]
    for directory in args.negative:
        inspect(directory, versions)
    compare(args.green, versions, args.pairs, args.errors)
