"""Exercise check definition drift on synthetic copies of a NextDish inventory."""

import json
import statistics
import sys
import tempfile
from collections import Counter
from pathlib import Path
from time import perf_counter

from testence.contracts import PlanSpec, load_plan
from testence.readiness import ReadinessError, check_plan_bindings

KEY = "x-testence-readiness"


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def fixture(target):
    source = json.loads((target / "testence.json").read_text(encoding="utf-8"))
    cfg = source["readiness"]
    checks = {}
    for i, check in enumerate(cfg["checks"]):
        item = {"type": check["type"], "id": check["id"]}
        if item["type"] == "http":
            require(check["status"] == 200, "review status")
            query = "?sample=1" if "?" in check["path"] else ""
            item.update(path=f"/route/{i}{query}", status=200)
        else:
            require(item["type"] == "env", "review new check type")
            item["variables"] = [f"LAB_{i}_{j}" for j in range(len(check["variables"]))]
        checks[item["id"]] = item
    return {
        "project_id": source["project_id"],
        "base_url": "http://127.0.0.1:1",
        "profiles": {"other": {"base_url": "http://127.0.0.1:2"}},
        "readiness": {
            "schema": "testence/readiness/1",
            "checks": list(checks.values()),
            "scenarios": cfg["scenarios"],
        },
    }, checks


def changes(original):
    if original["type"] == "env":
        yield "variable", dict(original, variables=["LAB_OTHER"])
        return
    yield "route", dict(original, path="/other")
    yield "status", dict(original, status=[200, 404])
    if "?" in original["path"]:
        yield "query", dict(original, path=original["path"].split("?")[0])


def benchmark(groups, root):
    measurements = {name: [] for name in groups}
    for i in range(12):
        order = list(groups) if i % 2 == 0 else list(reversed(groups))
        for name in order:
            start = perf_counter()
            for plan in groups[name]:
                check_plan_bindings(plan, root)
            elapsed = (perf_counter() - start) * 1000
            if i >= 2:
                measurements[name].append(round(elapsed, 2))
    print(
        json.dumps(
            {
                "median_ms": {name: statistics.median(v) for name, v in measurements.items()},
                "samples_ms": measurements,
            }
        )
    )


def audit(target, root):
    project, checks = fixture(target)
    settings = root / "testence.json"
    initial = json.dumps(project)
    settings.write_text(initial, encoding="utf-8")
    groups = {"ids": [], "definitions": []}
    seen = set()
    for path in sorted((target / "specs").glob("*.md")):
        base = load_plan(path)
        doc = json.loads(
            path.read_text(encoding="utf-8").split("```testence-planspec")[1].split("```")[0]
        )
        require(KEY not in doc, "review already pinned plans")
        draft = check_plan_bindings(base, root, draft=True)
        require(not seen.intersection(draft[KEY]), "duplicate")
        seen.update(draft[KEY])
        ids = PlanSpec.from_dict({**doc, KEY: draft[KEY]})
        pins = PlanSpec.from_dict({**doc, **draft})
        check_plan_bindings(pins, root, profile="other")
        groups["ids"].append(ids)
        groups["definitions"].append(pins)
    require(seen == project["readiness"]["scenarios"].keys(), "missing scenario")
    benchmark(groups, root)
    total, blocked = Counter(), Counter()
    coverage = set()
    for ids, pins in zip(*groups.values(), strict=True):
        for key in sorted({c for refs in ids.readiness_requirements().values() for c in refs}):
            coverage.add(key)
            item = checks[key]
            original = item.copy()
            for kind, change in changes(original):
                item.update(change)
                settings.write_text(json.dumps(project), encoding="utf-8")
                check_plan_bindings(ids, root)
                total[kind] += 1
                try:
                    check_plan_bindings(pins, root)
                except ReadinessError as error:
                    require(str(error) == f"readiness definition changed: {key}", "wrong reason")
                    blocked[kind] += 1
                finally:
                    item.clear()
                    item.update(original)
    settings.write_text(initial, encoding="utf-8")
    for pins in groups["definitions"]:
        check_plan_bindings(pins, root)
    print(
        json.dumps(
            {
                "plans": len(groups["ids"]),
                "scenarios": len(seen),
                "checks": len(coverage),
                "configured": len(checks),
                "total": total,
                "blocked": blocked,
            }
        )
    )
    require(total == blocked and all(total.values()) and len(total) == 4, "escaped")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        audit(Path(sys.argv[1]), Path(work))
