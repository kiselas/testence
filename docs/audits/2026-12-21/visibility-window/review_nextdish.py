"""Audit the two long-wait cases against ND-058 run 214 without printing target data."""

import argparse
import copy
import json
from collections import Counter
from pathlib import Path

from testence.assurance import ui_steps
from testence.metrics import load_run

CASES = {
    "training-admin.ru.core-266": (
        49,
        dict(ui=14, api=12, custom=11),
        {"s23": "xlsxready", "s33": "csvready", "s42": "pdfready"},
    ),
    "banquets.ru.core-443": (56, dict(ui=7, api=2, custom=9), {"s47": "first", "s50": "both"}),
}


def snapshot(rows):
    results = {}
    for case, (count, oracles, critical) in CASES.items():
        events = [e for e in rows if e.get("case_id") == case]
        assert len({(e["variant_id"], e["attempt_id"], e["proof_id"]) for e in events}) == 1
        (end,) = [e for e in events if e["kind"] == "test.end"]
        assert (
            end["status"] == "passed"
            and end["assurance"] == "verified"
            and not end.get("weakenings")
        )
        assert (
            end["observed_required_assertions"]
            == end["required_assertions"]
            == sum(oracles.values())
        )
        starts = [e for e in events if e["kind"] == "step.start"]
        ends = [e for e in events if e["kind"] == "step.end"]
        assert len(starts) == len(ends) == count
        before = {e["step"]: e for e in starts}
        after = {e["step"]: e for e in ends}
        assert len(before) == len(after) == count and before.keys() == after.keys()
        assert all(before[s]["seq"] < e["seq"] and e["status"] == "ok" for s, e in after.items())
        checks = [e for e in events if e["kind"] == "assertion"]
        assert Counter(e["oracle_kind"] for e in checks) == oracles
        assert all(e["outcome"] == "passed" for e in checks)
        assert set(ui_steps(events)) == {
            e["assertion_id"] for e in checks if e["oracle_kind"] == "ui"
        }
        assertions = {
            e["assertion_id"]: (
                e["claim_id"],
                e["oracle_kind"],
                e.get("step"),
                e["outcome"],
                json.dumps(e["expected"], sort_keys=True, ensure_ascii=False),
            )
            for e in checks
        }
        assert len(assertions) == len(checks)
        for step, suffix in critical.items():
            assert assertions[case + "." + suffix][1:3] == ("ui", step)
            expected = "expect_text" if suffix.endswith("ready") else "expect_visible"
            assert before[step]["operation"]["method"] == expected
        contract = (
            end["variant_id"],
            end["plan_digest"],
            end["test_digest"],
            end["policy_digest"],
            [(s, e.get("operation", {}).get("method")) for s, e in before.items()],
        )
        results[case] = (contract, assertions, {s: after[s]["duration_ms"] for s in critical})
    return results


def compare(reference, rows, *, report=False):
    current = snapshot(rows)
    changed = []
    for case, (contract, assertions, timings) in reference.items():
        other, obs, now = current[case]
        if report:
            print(
                case,
                "step ms",
                timings,
                now,
                "checks",
                len(obs),
                "changed assertion IDs",
                sorted(
                    k for k in assertions.keys() | obs.keys() if assertions.get(k) != obs.get(k)
                ),
            )
        assert contract == other, "variant, digests or step sequence changed"
        if assertions != obs:
            changed.append(case)
    assert not changed, f"bound results or expectations changed in {changed}"


def controls(reference, rows):
    for kind in (
        "missing",
        "duplicate",
        "different proof",
        "different oracle",
        "wrong expected",
        "wrong step",
    ):
        faulty = copy.deepcopy(rows)
        target = next(
            e
            for e in faulty
            if e.get("assertion_id") == "banquets.ru.core-443.both" and e["kind"] == "assertion"
        )
        if kind == "missing":
            faulty.remove(target)
        elif kind == "duplicate":
            faulty.append(target)
        elif kind == "different proof":
            target["proof_id"] = "unrelated"
        elif kind == "different oracle":
            target["oracle_kind"] = "api"
        elif kind == "wrong expected":
            target["expected"] = "synthetic mismatch"
        else:
            target["step"] = "s47"
        try:
            compare(reference, faulty)
        except AssertionError:
            print("rejected", kind)
        else:
            raise AssertionError(kind)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("current", type=Path, nargs="?")
    args = parser.parse_args()
    base = load_run(args.baseline)
    assert base[-1]["run_status"] == "failed" and not base[-1].get("integrity_errors")
    selected = [e for e in base if e.get("case_id") in CASES]
    reference = snapshot(selected)
    compare(reference, selected)
    controls(reference, selected)
    if args.current:
        rows = load_run(args.current)
        assert rows[-1]["run_status"] == "passed" and not rows[-1].get("integrity_errors")
        assert Counter(e["case_id"] for e in rows if e["kind"] == "test.end") == Counter(
            CASES.keys()
        )
        compare(reference, rows, report=True)
        print("matched both cases")


if __name__ == "__main__":
    main()
