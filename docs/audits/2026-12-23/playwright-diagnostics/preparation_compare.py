"""Paired readiness costs with all checks preserved, followed by one independent UI replay."""

import json
import math
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path
from statistics import median

from bundle_compare import load
from bundle_plugin import routes
from bundle_processes import verify
from module_replay import ORDER, inventory
from presence_compare import KEY, methods, receipts


def normalized(validation, report):
    # Exclude only the documented clocks. Preserve types, list order and probe details.
    copy = deepcopy(report)
    clocks = copy.pop("timings")
    assert set(clocks) == {
        "plan_ms",
        "checks_ms",
        "configuration_ms",
        "capabilities_ms",
        "fixes_ms",
        "total_ms",
    }
    for check in copy["checks"]:
        sample = check.pop("duration_ms")
        assert type(sample) in (float, int) and math.isfinite(sample) and sample >= 0
    return json.dumps([validation, copy], sort_keys=True, allow_nan=False)


def period(folder, plans, config):
    import preflight

    docs = {}
    for spec, (cid, plan) in plans.items():
        validation = load(folder / "plans" / (spec + "-validate.json"))
        report = load(folder / "plans" / (spec + "-prepare.json"))
        assert preflight.check_pair(spec, {cid}, validation, report, config) == plan.digest
        assert report["fixes"] == [] and all(row["ok"] is True for row in report["checks"])
        assert [row["id"] for row in report["checks"]] == [row["id"] for row in config["checks"]]
        docs[spec] = normalized(validation, report)
    return docs


def controls(folder, plans):
    for spec in plans:
        validation = load(folder / "plans" / (spec + "-validate.json"))
        report = load(folder / "plans" / (spec + "-prepare.json"))
        clean = normalized(validation, report)
        for key, value in (("ok", False), ("ok", 1), ("detail", "changed")):
            for check in report["checks"]:
                old = check[key]
                check[key] = value
                assert normalized(validation, report) != clean
                check[key] = old
        report["checks"].reverse()
        assert normalized(validation, report) != clean
    print("mutations", len(plans) * (36 * 3 + 1))


def confirm_ui(suite, output):
    from stand import compare

    name = output.name + "-plain"
    folder = output / name
    assert load(output / "completed.json") == {"plain": 0}
    assert load(folder / "timing.json")["code"] == 0
    verify(load(folder / "api.json"), "paired")
    info = load(folder / "inspection.json")
    assert info["tests"] == 1 and info["run_id"] == name and not info["integrity_errors"]
    assert info["execution"] == {"passed": 1} and info["assurance"] == {"verified": 1}
    cases, events = compare.serial_cases(suite / "runs" / name)
    original, old = compare.serial_cases(suite / "runs/s8296-a-plain")
    assert cases.keys() == original.keys() == {KEY}
    assert cases[KEY].policy == original[KEY].policy and cases[KEY].source == original[KEY].source
    result = compare.expectations(original, cases)
    assert not result["changes"] and result["same_proof"] == len(cases[KEY].required) == 18
    assert (
        receipts(events) == receipts(old)
        and methods(events) == methods(old)
        and len(methods(events)) == 42
    )
    print(
        name,
        "verified",
        result["same_proof"],
        "operations",
        len(methods(events)),
        load(folder / "timing.json")["ms"],
    )


def audit(suite, output):
    import preflight

    plans = inventory(suite)
    config = preflight.readiness_config(suite)
    assert Counter(row["type"] for row in config["checks"]) == {"http": 26, "env": 10}
    prior = period(output.parent / "s8296-a" / "s8296-a-plain", plans, config)
    paths = [output / f"period-{i}" for i in range(len(ORDER))]
    paths.append(output / (output.name + "-plain"))
    seconds = {1: [], 2: []}
    for path, workers in zip(paths, (*ORDER, 2), strict=True):
        clock = load(path / "prepare-time.json")
        assert clock["workers"] == workers and type(clock["ns"]) is int and clock["ns"] > 0
        assert period(path, plans, config) == prior, path.name
        if path != paths[-1]:
            seconds[workers].append(clock["ns"] / 1e9)
        print(path.name, workers, clock["ns"] / 1e9)
    controls(paths[0], plans)
    traffic = Counter((k, s) for _, k, s in routes(output / "15158.jsonl", 15158))
    assert set(traffic) == {("login", 204), ("other", 200)} and traffic["login", 204] == 1
    # 22 API paths and one uploaded file use the proxy. The other three paths
    # are served by Vite. Server startup and the UI case also generate traffic.
    assert traffic["other", 200] >= 23 * len(plans) * len(paths)
    print("traffic", dict(traffic))
    confirm_ui(suite, output)
    left, right = seconds[1], seconds[2]
    print(
        "pairs",
        [
            (round(a, 3), round(b, 3), round(100 * (1 - b / a), 2))
            for a, b in zip(left, right, strict=True)
        ],
    )
    print(
        "median",
        median(left),
        median(right),
        "sum",
        sum(left),
        sum(right),
        "saved %",
        100 * (1 - sum(right) / sum(left)),
    )


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 3:
        raise SystemExit("Require assertions, suite and series")
    suite = Path(sys.argv[1]).resolve()
    sys.path.append(str(suite))
    audit(suite, Path(sys.argv[2]).resolve())
