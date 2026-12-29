"""Offline xdist-each receipt against a separately retained, complete synthetic inventory."""

import json
import re
import sys
from copy import deepcopy
from itertools import combinations
from pathlib import Path
from time import perf_counter

from testence.export import LoadedRun


def require(ok):
    if not ok:
        raise ValueError("Unreliable each inventory")


def identity(row):
    fields = ("project_id", "case_id", "variant_id", "nodeid", "plan_digest", "policy_digest")
    key = tuple(row[k] for k in fields)
    require(all(isinstance(x, str) and x for x in key))
    require(row["plan"]["digest"] == row["plan_digest"])
    payload = {k: row[k] for k in ("parameters", "claims", "assertions", "plan")}
    return key + (json.dumps(payload, sort_keys=True, allow_nan=False),)


def inventory(run, count):
    found = {}
    workers = set()
    for e in run.events:
        if e["kind"] == "run.start":
            require(e["xdist_dist"] == "each")
            if e["worker"] != "controller":
                require(e["worker"] not in workers)
                workers.add(e["worker"])
        if e["kind"] != "collection.end":
            continue
        name = e["worker"]
        require(re.fullmatch(r"gw[0-9]+", name) and name not in found)
        require(
            e["xdist_dist"] == "each"
            and type(e["xdist_workers"]) is int
            and e["xdist_workers"] == count
        )
        require(e["errors"] == e["deselected"] == 0)
        cases = {identity(c) for c in e["cases"]}
        require(len(cases) == len(e["cases"]) == e["selected"] > 0)
        require(len({c[:4] for c in cases}) == len(cases))
        found[name] = cases
    require(found and workers == found.keys())
    return found


def measure(reference, run):
    require(reference.run_status == "passed" and not reference.integrity_errors)
    require(reference.project_id == run.project_id)
    n = sum(e["kind"] == "collection.end" for e in reference.events)
    require(n >= 1)
    expected = inventory(reference, n)
    observed = inventory(run, n)
    require(all(expected.get(w) == cases for w, cases in observed.items()))
    missing = expected.keys() - observed.keys()
    codes = {issue["code"] for issue in run.integrity_errors}
    if missing:
        require(run.run_status == "incomplete" and codes == {"manifest_shards", "each_count"})
    else:
        require(not codes and run.run_status in ("passed", "failed"))
    starts = {}
    for e in run.events:
        if e["kind"] == "test.start":
            require(e["proof_id"] and e["proof_id"] not in starts)
            starts[e["proof_id"]] = (e["worker"], identity(e))
    seen = set()
    verified = 0
    for test in run.tests:
        require(not test.reruns and not test.rerun)
        worker, case = starts.pop(test.proof_id)
        require(case in observed[worker] and (worker, case) not in seen)
        require(case[:4] == (test.project_id, test.case_id, test.variant_id, test.nodeid))
        seen.add((worker, case))
        verified += test.status == "passed" and test.assurance == "verified"
    require(not starts and len(seen) == sum(map(len, observed.values())))
    total = sum(map(len, expected.values()))
    return dict(
        status=run.run_status,
        missing_workers=len(missing),
        expected=total,
        observed=len(seen),
        verified=verified,
        absent=total - len(seen),
    )


def receipt(reference, run):
    try:
        return measure(reference, run)
    except (ValueError, KeyError, TypeError, AttributeError):
        return {"status": "unknown", "expected": None, "verified": None}


def probe(archive):
    import shutil
    import tempfile

    (source,) = (archive / "runs").glob("r-*/manifest.json")
    reference = LoadedRun.from_directory(source.parent)
    start = perf_counter()
    for count in range(5):
        for lost in combinations(range(4), count):
            with tempfile.TemporaryDirectory() as root:
                folder = Path(root) / source.parent.name
                folder.mkdir()
                for path in (
                    source,
                    source.parent / "run.jsonl",
                    *source.parent.glob("run-gw*.jsonl"),
                ):
                    if path.name not in {f"run-gw{i}.jsonl" for i in lost}:
                        shutil.copyfile(path, folder / path.name)
                current = LoadedRun.from_directory(folder)
                result = receipt(reference, current)
                if count == 4:
                    assert result["status"] == "unknown" and result["verified"] is None
                    continue
                assert result == dict(
                    status="incomplete" if lost else "passed",
                    missing_workers=count,
                    expected=48,
                    observed=48 - count * 12,
                    verified=48 - count * 12,
                    absent=count * 12,
                ), result
        print("lost", count, result)

    for fault in (
        "duplicate",
        "params",
        "mode",
        "worker",
        "digest",
        "empty",
        "wrong-variant",
        "test.start",
        "extra",
        "reference",
        "another project",
        "rerun",
    ):
        broken = deepcopy(reference)
        event = next(e for e in broken.events if e["kind"] == "collection.end")
        if fault == "duplicate":
            event["cases"][1] = event["cases"][0]
        if fault == "params":
            event["cases"][0]["parameters"]["changed"] = True
        if fault == "mode":
            event["xdist_dist"] = "load"
        if fault == "worker":
            event["xdist_workers"] = 3
        if fault == "digest":
            event["cases"][0]["plan_digest"] = "wrong"
        if fault == "empty":
            event["cases"] = []
        if fault == "wrong-variant":
            broken.tests[0].variant_id = "other"
        if fault == "test.start":
            next(e for e in broken.events if e["kind"] == "test.start")["proof_id"] = "wrong"
        if fault == "extra":
            broken.tests.append(broken.tests[0])
        if fault == "reference":
            broken.run_status = "incomplete"
            assert receipt(broken, reference)["status"] == "unknown"
            continue
        if fault == "another project":
            broken.project_id = "different"
        if fault == "rerun":
            broken.tests[0].rerun = True
        assert receipt(reference, broken)["status"] == "unknown", fault
    failed = deepcopy(reference)
    failed.run_status = "failed"
    failed.tests[0].status = "failed"
    failed.tests[0].assurance = "violated"
    assert receipt(reference, failed) == dict(
        status="failed", missing_workers=0, expected=48, observed=48, verified=47, absent=0
    )
    print("16 copies, 12 invalid bindings, 1 recorded failure", round(perf_counter() - start, 3))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1] == "--probe":
        probe(Path(sys.argv[2]))
    else:
        print(json.dumps(receipt(*(LoadedRun.from_directory(Path(p)) for p in sys.argv[1:]))))
