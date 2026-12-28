"""Audit one reviewed local demo flow without launching a browser or changing a ledger."""

import json
from pathlib import Path

from testence.contracts import load_plan
from testence.evidence import read_serial_ledger
from testence.export import LoadedRun
from testence.ui_policy import ui_plan_errors

DIGEST = "sha256:234e8dfbb3359689ca61b0faf5a727d5889815a39e2c396006ab017b094ca2a2"
CLAIM = "training-admin.ru.core-336.launch"
SEQUENCE = {
    6: "catalog",
    9: "before.all",
    11: "before.total",
    15: "program",
    16: "program",
    17: "program",
    19: "audience",
    21: "recipient",
    24: "preview",
    28: "draft.status",
    31: "draft.all",
    32: "draft.all",
    34: "draft.total",
    38: "active.status",
    39: "active.status",
    43: "active.all",
    44: "active.all",
    46: "active.total",
    50: "learner",
}


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def audit(number, plan):
    events = read_serial_ledger(Path(f"runs/nd058-{number}"))
    run = LoadedRun.from_events(events)
    require(not run.integrity_errors and len(run.tests) == 1, "bad source")
    base = ui_plan_errors(run, plan)
    require(len(base) == (5 if number == 517 else 4), "baseline changed")
    edges = {}
    timings = {}
    for i, row in enumerate(events):
        if row["kind"] not in ("step.start", "step.end"):
            continue
        step = int(row["step"][1:])
        if row["kind"] == "step.end":
            timings[step] = row["duration_ms"]
        if row.get("operation", {}).get("method") in ("click", "fill", "select"):
            edges.setdefault(step, []).append(i)
    require(list(edges) == list(SEQUENCE), "review changed operations")
    hits = 0
    for step, (start, end) in edges.items():
        method = events[start]["operation"]["method"]
        for field in ("dispatch", "browser_context", "variant_id"):
            altered = events.copy()
            for i in (end,) if field == "dispatch" else (start, end):
                original = events[i]
                if field == "variant_id":
                    altered[i] = {**original, field: "foreign"}
                else:
                    value = "not_called" if field == "dispatch" else "other"
                    altered[i] = {**original, "operation": {**original["operation"], field: value}}
            current = ui_plan_errors(LoadedRun.from_events(altered), plan)
            require([e for e in current if e in base] == base, "lost original error")
            message = f"{CLAIM}.{SEQUENCE[step]}: missing ordered UI action {method}"
            require(any(message in e for e in current if e not in base), (step, field))
            hits += 1
    print(
        json.dumps(
            {
                "run": number,
                "detected": hits,
                "filters_ms": [
                    round(sum(timings[i] for i in range(first, last + 1)), 1)
                    for first, last in ((9, 14), (31, 37), (43, 49))
                ],
                "reads_ms": [round(timings[i], 1) for i in (14, 37, 49)],
                "missing_ms": round(timings[52], 1),
            }
        )
    )


if __name__ == "__main__":
    approved = load_plan(Path("launch.md"))
    require(approved.digest == DIGEST, "wrong local launch plan")
    for run_id in (516, 517, 518):
        audit(run_id, approved)
