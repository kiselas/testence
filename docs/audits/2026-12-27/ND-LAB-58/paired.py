"""Run two Git snapshots against the 22-case persistence matrix and compare every verdict."""

import os
import statistics
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ND-LAB-53"))
import run  # noqa: E402
from contract import declarations, encode  # noqa: E402
from persistence_proof import PLAN  # noqa: E402
from verify_matrix import load_plan, probe  # noqa: E402

from testence.persistence import persistence_rules  # noqa: E402

REVISIONS = {"base": "f1ed718", "new": "798e1c0"}


def review(root):
    times = run.read(root / "times.json")
    assert set(times) == set(REVISIONS) and all(len(v) == 6 and min(v) > 0 for v in times.values())
    signature = None
    faults = []
    calls = 0
    variants = 0
    for i in range(6):
        pair = []
        for label in REVISIONS:
            directory = root / f"p{i}-{label}"
            data = run.check(directory, "full")
            _, timing, work = run.inspect(directory, run.NEW, mixed=True)
            pair.append(timing)
            details, _ = run.review(directory, data)
            events = run.read_raw_run(directory / "runs" / data["id"])
            plan = directory / "plan.json"
            assert run.read(plan) == PLAN
            expected = [dict(a, required=True) for a in PLAN["assertions"]]
            expected[1]["persistence"] = persistence_rules(load_plan(plan))[
                "a.stored"
            ].declaration()
            bindings = declarations(events, encode(expected))
            identity = (
                bindings,
                work,
                details,
                plan.read_bytes(),
                (directory / "test_save.py").read_bytes(),
            )
            if signature is None:
                signature = identity
            assert signature == identity
            checked, accepted = probe(directory)
            assert accepted == 0
            variants += checked
            for event in events:
                if "fingerprint_issue" in event:
                    faults.append((directory.name, event["step"], event["fingerprint_issue"]))
                if (
                    event["kind"] == "step.end"
                    and (event.get("operation") or {}).get("method") == "click"
                ):
                    assert (
                        event["fingerprint"]["text"] == "Save"
                        and event["fingerprint"]["role"] == "button"
                    )
                    calls += 1
        doc = run.compare(*pair)["workload"]
        assert doc["wall_change_pct"] is None and set(doc["differences"]) <= {"polling"}
        for side in ("before", "after"):
            assert set(doc[side]["issues"]) == {
                "assurance_gap",
                "nonpassing_test",
                "unsuccessful_run",
            }
        print(i, doc["differences"])
    a, b = times["base"], times["new"]
    delta = [y - x for x, y in zip(a, b, strict=True)]
    print("median", statistics.median(a), statistics.median(b), "sum", sum(a), sum(b))
    print("paired", statistics.median(delta), "wins", sum(d < 0 for d in delta), delta)
    print("fingerprints", calls, "corruptions", variants, "issues", faults)
    assert calls == 264 and not faults


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if sys.argv[2:] == ["review"]:
        review(folder)
    else:
        assert len(sys.argv) == 2
        with patch.object(run, "REVISIONS", REVISIONS):
            run.capture(folder)
