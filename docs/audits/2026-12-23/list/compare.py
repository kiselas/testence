"""Audit the two returns. Compare only after proving retained bindings and outcomes."""

import json
import sys
from pathlib import Path

from testence.assurance import ui_steps
from testence.export import LoadedRun
from testence.metrics import load_run

CASE = "banquets.ru.core-463"
COUNT = "css='section.banquet-panel article.banquet-row'"
GROUPS = ("work", "paper")
PROPERTIES = ("heading", "count", "doc", "state", "sum")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def receipt(root, n, joint):
    ledger = load_run(root / "runs" / f"nd058-{n}")
    run = LoadedRun.from_events(ledger)
    require(not run.integrity_errors and ledger[-1]["kind"] == "run.end", "invalid run")
    rows = [e for e in ledger if e.get("case_id") == CASE]
    (start,) = [e for e in rows if e["kind"] == "test.start"]
    (stop,) = [e for e in rows if e["kind"] == "test.end"]
    require(
        start["run_id"] == f"nd058-{n}"
        and start["variant_id"] == "default"
        and stop["status"] == "failed",
        "unexpected case",
    )
    require(all(e.get("proof_id") == start["proof_id"] for e in rows), "mixed proof")
    declarations = {a["id"]: a for a in start["assertions"]}
    events = [e for e in rows if e["kind"] == "assertion"]
    proofs = {e["assertion_id"]: e for e in events}
    steps = ui_steps(rows)
    require(
        len(proofs) == len(events) == len(start["assertions"]) == (41 if joint else 39),
        "assertion count",
    )
    require(
        proofs.keys() == declarations.keys()
        and all(a["required"] is True for a in declarations.values()),
        "missing ID",
    )
    require(
        set(steps) == {k for k, v in declarations.items() if v["oracle"] == "ui"}, "missing UI step"
    )
    require(
        all(
            e["oracle_kind"] == declarations[k]["oracle"] and e["claim_id"] == CASE
            for k, e in proofs.items()
        ),
        "wrong source",
    )
    require(sum(e["outcome"] == "passed" for e in events) == 29, "changed success count")
    (call,) = [e for e in rows if e["kind"] == "test.phase" and e["phase"] == "call"]
    durations = []
    for group in GROUPS:
        keys = [f"{CASE}.{group}.{name}" for name in PROPERTIES]
        index = rows.index(steps[keys[0]])
        action = rows[index - 1]
        require(
            action["kind"] == "step.end"
            and action["status"] == "ok"
            and action.get("operation", {}).get("method") == "click",
            "missing direct click",
        )
        for i, k in enumerate(keys):
            if not joint or i == 0:
                opening = rows[index]
                index += 1
                require(opening["kind"] == "step.start", "expected opening")
            if not joint and i == 1:
                require(opening["intent"] == "expect 1 of " + COUNT, "unbound count changed")
            else:
                check = proofs[k]
                require(
                    rows[index] is check and steps[k] is opening and check["outcome"] == "failed",
                    "wrong step",
                )
                index += 1
            if not joint or i == 4:
                end = rows[index]
                require(
                    end["kind"] == "step.end"
                    and end["step"] == opening["step"]
                    and end["status"] == "fail"
                    and end["soft"] is True
                    and not end.get("children"),
                    "missing leaf failure",
                )
                durations.append(end["duration_ms"])
                index += 1
        if joint:
            require(
                proofs[keys[1]]["expected"]
                == {
                    "target": COUNT,
                    "check": "expect_count",
                    "count": 1,
                    "visible": True,
                    "together": group + ".listing",
                },
                "count binding",
            )
    return (
        declarations,
        proofs,
        {
            "case_ms": stop["duration_ms"],
            "call_ms": call["duration_ms"],
            "wait_ms": round(sum(durations), 1),
        },
    )


def compare(root, before, after):
    a, x, old = receipt(root, before, False)
    b, y, new = receipt(root, after, True)
    require(set(b) == set(a) | {f"{CASE}.{g}.count" for g in GROUPS}, "inventory drift")
    additions = {f"{CASE}.{g}.{p}" for g in GROUPS for p in PROPERTIES if p != "count"}
    for k, item in a.items():
        spec = b[k].copy()
        expected = y[k]["expected"]
        if k in additions:
            group = k.split(".")[-2] + ".listing"
            extra = {"together": group, "check": "expect_text"}
            require(
                spec.pop("simultaneous") == dict(extra, target=x[k]["expected"]["target"]),
                "rule drift",
            )
            require(expected == dict(x[k]["expected"], **extra, unique=True), "text drift")
        else:
            require(expected == x[k]["expected"], "changed expectation " + k)
        require(item == spec and x[k]["outcome"] == y[k]["outcome"], "declaration or outcome drift")
    savings = {k: round((1 - new[k] / v) * 100, 2) for k, v in old.items()}
    return {
        "runs": [before, after],
        "old": old,
        "new": new,
        "savings_pct": savings,
        "preserved": len(a),
    }


if __name__ == "__main__":
    print(json.dumps(compare(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))))
