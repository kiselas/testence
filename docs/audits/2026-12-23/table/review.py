"""Cross-check all earlier required IDs, the extra table bindings and one synthetic defect."""

import json
from pathlib import Path

from stand.compare import control_delta, serial_cases

from testence.contracts import load_plan, validate_document
from testence.controls import Control
from testence.export import LoadedRun
from testence.ui_policy import ui_plan_errors

OLD = Path("stand/launch")
NEW = Path(".local/launch264")
CLAIM = "training-admin.ru.core-336.launch"
PHASES = ("before", "draft", "active")
KEYS = {f"{CLAIM}.{phase}.table" for phase in PHASES}


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def project(path, n, control):
    cases, events = serial_cases(path / "runs" / f"nd058-{n}", control)
    plan = load_plan(path / "launch.md")
    run = LoadedRun.from_events(events)
    require(not run.integrity_errors and len(cases) == 1, "bad run")
    (case,) = cases.values()
    required = {(a.claim_id, a.id): a.oracle for a in plan.assertions}
    require(case.plan == plan.digest and required == case.declared, "plan mismatch")
    require(case.observations.keys() == case.required == required.keys(), "missing observation")
    errors = ui_plan_errors(run, plan)
    missing = {
        f" / {key}: missing approved {kind} proof"
        for (_, key), (kind, outcome) in case.observations.items()
        if outcome == "failed"
    }
    require(
        len(errors) == len(missing) and all(any(e.endswith(t) for e in errors) for t in missing),
        "binding error",
    )
    for e in events:
        if e.get("operation"):
            validate_document(e, "evidence.schema.json")
    return cases, events


def compare(number, ctrl):
    previous, _ = project(OLD, number - 3, ctrl)
    current, events = project(NEW, number, ctrl)
    require(current.keys() == previous.keys(), "wrong variant")
    (key,) = previous
    a, b = previous[key], current[key]
    require(
        len(a.required) == 32 and b.required == a.required | {(CLAIM, k) for k in KEYS},
        "different inventory",
    )
    for p in a.required:
        require(a.observations[p] == b.observations[p] and a.expected[p] == b.expected[p], p[1])
    for phase in PHASES:
        base = f"{CLAIM}.{phase}"
        require(
            b.observations[CLAIM, base + ".table"]
            == ("ui", b.observations[CLAIM, base + ".rows"][1]),
            phase,
        )

    times = {}
    endpoints = []
    manual = []
    for e in events:
        if e["kind"] == "step.start" and e.get("intent") == (
            "Сверить состав видимых строк одного сотрудника без привязки к сортировке"
        ):
            manual.append(e["step"])
        if e["kind"] == "step.end":
            times[e["step"]] = e["duration_ms"]
            if e.get("operation", {}).get("method") == "expect_table":
                endpoints.append(e["step"])
        if e.get("operation", {}).get("method") == "expect_table" or e.get("assertion_id") in KEYS:
            require(
                "Соколова" not in json.dumps(e, ensure_ascii=False), "cell value in table event"
            )
    require(len(manual) == len(endpoints) == 3, "missing step")
    require(sum(o == "ui" for o in b.declared.values()) == 28, "UI count changed")
    print(
        json.dumps(
            {
                "run": number,
                "table_steps": endpoints,
                "ms": [times[s] for s in endpoints],
                "manual_ms": [times[s] for s in manual],
                "typed": sum(bool(e.get("operation")) for e in events),
            }
        )
    )
    return current


def main():
    name = "wrong-progress"
    config = json.loads((NEW / "testence.json").read_text(encoding="utf-8"))
    ctrl = Control.from_json({"name": name, **config["controls"][name]})
    before = compare(519, None)
    trial = compare(520, ctrl)
    after = compare(521, None)
    delta = control_delta(before, trial, ctrl)
    require(delta == control_delta(after, trial, ctrl), "return differs")
    changed = delta["variants"][0]["new_failures"]
    require(changed == [CLAIM + ".active.rows", CLAIM + ".active.table"], "wrong progress escaped")
    print(json.dumps(delta))


if __name__ == "__main__":
    main()
