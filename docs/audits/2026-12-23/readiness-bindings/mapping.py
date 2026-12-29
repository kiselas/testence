"""Exercise scenario/check identities without accessing a target or copying check parameters."""

import json
import sys
import tempfile
from collections import Counter
from pathlib import Path
from time import perf_counter

from testence.contracts import PlanSpec, load_plan
from testence.readiness import ReadinessError, check_plan_bindings, prepare_plan

FIELD = "x-testence-readiness"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def audit(target, root):
    raw = json.loads((target / "testence.json").read_text(encoding="utf-8"))
    cfg = raw["readiness"]
    ids = [row["id"] for row in cfg["checks"]]
    original = cfg["scenarios"]
    settings = root / "testence.json"
    seed = root / "seed"
    seed.touch()
    bindings = dict(original)
    params = {
        "project_id": raw["project_id"],
        "base_url": "http://127.0.0.1:1",
        "readiness": {
            "schema": "testence/readiness/1",
            "checks": [{"type": "file", "id": key, "path": "seed"} for key in ids],
            "scenarios": bindings,
        },
    }
    totals, blocked = Counter(), Counter()
    seen = set()
    started = perf_counter()
    for path in sorted((target / "specs").glob("*.md")):
        base = load_plan(path)
        doc = json.loads(
            path.read_text(encoding="utf-8").split("```testence-planspec")[1].split("```")[0]
        )
        require(FIELD not in doc, "review an already pinned plan separately")
        refs = {s.id: original[s.id] for s in base.scenarios}
        require(not seen.intersection(refs), "duplicate scenario")
        seen.update(refs)
        plan = PlanSpec.from_dict({**doc, FIELD: refs})

        def probe(kind, scenario=None, values=None, plan=plan):
            if scenario:
                bindings[scenario] = values
            try:
                settings.write_text(json.dumps(params), encoding="utf-8")
                totals[kind] += 1
                check_plan_bindings(plan, root)
            except ReadinessError as error:
                require(scenario and scenario in str(error), "failure for the wrong scenario")
                if values:
                    missing = set(original[scenario]).difference(values)
                    require(
                        str(error)
                        == f"{scenario} missing required readiness checks: {', '.join(sorted(missing))}",
                        "wrong missing inventory",
                    )
                blocked[kind] += 1
            finally:
                if scenario:
                    bindings[scenario] = original[scenario]

        probe("original")
        for key, checks in refs.items():
            replacement = next(i for i in ids if i not in checks)
            probe("reorder", key, list(reversed(checks)))
            probe("extra", key, [*checks, replacement])
            for i in range(len(checks)):
                rest = checks[:i] + checks[i + 1 :]
                probe("partial" if rest else "empty", key, rest)
                probe("substitute", key, [*rest, replacement])
            if len(checks) > 2:  # With two, first_only repeats the deletion above.
                probe("first_only", key, checks[:1])
    require(seen == original.keys(), "incomplete inventory")
    print(
        json.dumps(
            {"total": totals, "blocked": blocked, "ms": round((perf_counter() - started) * 1000, 1)}
        )
    )
    require(not any(blocked[t] for t in ("original", "reorder", "extra")), "valid mapping rejected")
    return all(blocked[t] == totals[t] for t in ("empty", "partial", "substitute", "first_only"))


def false_ready(root):
    plan = root / "plan.json"
    scenarios = {"checkout": ["common", "cart"], "browse": ["common", "catalog"]}
    doc = {
        "schema": "testence/planspec/2",
        "id": "shop",
        "title": "Shop",
        "project_id": "shop",
        "claims": [{"id": "page", "statement": "Page is visible", "oracles": ["ui"]}],
        "scenarios": [{"id": k, "title": k, "claims": ["page"]} for k in scenarios],
        "assertions": [{"id": "visible", "claim_id": "page", "oracle": "ui"}],
        FIELD: scenarios,
    }
    plan.write_text(json.dumps(doc), encoding="utf-8")
    statuses = {}
    for kind, mapped in (
        ("original", scenarios),
        ("common_only", dict(scenarios, checkout=["common"])),
        ("substitute", dict(scenarios, checkout=["common", "catalog"])),
        ("swap", {"checkout": scenarios["browse"], "browse": scenarios["checkout"]}),
    ):
        settings = {
            "project_id": "shop",
            "base_url": "http://127.0.0.1:1",
            "readiness": {
                "schema": "testence/readiness/1",
                "checks": [
                    {"type": "file", "id": k, "path": "absent" if k == "cart" else "seed"}
                    for k in ("common", "cart", "catalog")
                ],
                "scenarios": mapped,
            },
        }
        (root / "testence.json").write_text(json.dumps(settings), encoding="utf-8")
        try:
            result = prepare_plan(plan, root)
        except ReadinessError as error:
            require(
                str(error) == "checkout missing required readiness checks: cart",
                "expected checkout to lose cart",
            )
            statuses[kind] = "invalid"
        else:
            require(not result["checks"][1]["ok"], "missing input was not checked")
            statuses[kind] = [result["status"], *(s["status"] for s in result["scenarios"])]
    print(json.dumps(statuses))
    require(statuses.pop("original") == ["blocked", "blocked", "ready"], "bad baseline")
    return all(value == "invalid" for value in statuses.values())


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        offline_ok = audit(Path(sys.argv[1]), folder)
        prepare_ok = false_ready(folder)
        sys.exit(0 if offline_ok and prepare_ok else 1)
