"""Exercise S8-137 against local, sanitized NextDish recordings. No browser or DB."""

import json
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

from testence.comparison import ComparisonError, compare_runs
from testence.metrics import load_run


def main(root: Path) -> None:
    a, b = root / "nd058-214", root / "nd058-212"

    def observations(path):
        # Independent serial ledger cross-check. The selected recordings are single-attempt.
        with (path / "run.jsonl").open(encoding="utf-8") as lines:
            return {
                (e["case_id"], e["variant_id"], e["claim_id"], e["assertion_id"], e["oracle_kind"])
                for e in map(json.loads, lines)
                if e["kind"] == "assertion"
            }

    def changed(report, reason, side):
        return {
            (r["case_id"], r["variant_id"], c["claim_id"], c["assertion_id"], c[side]["oracle"])
            for r in report["changes"]
            for c in r.get("assertions", [])
            if reason in c["reasons"]
        }

    aa, bb = observations(a), observations(b)
    assert len(aa) == 1798 and len(bb) == 1773 and bb < aa
    assert Counter(key[-1] for key in aa - bb) == {"ui": 20, "api": 3, "custom": 2}
    for left, right in ((a, b), (b, a), (a, a), (b, b), (root / "nd058-203", a)):
        report = compare_runs(left, right)
        print(left.name, right.name, report["counts"])
        if left == right:
            assert not report["changes"] and not report["counts"]
        elif {left, right} == {a, b}:
            loss = left == a
            reason = "lost_required" if loss else "restored_required"
            assert report["counts"] == {
                reason: 25,
                "expected_changed": 59,
                "outcome_changed": 1,
                "first_failure_changed": 1,
            }
            assert changed(report, reason, "before" if loss else "after") == aa - bb
            (first,) = [r["first_failure"] for r in report["changes"] if "first_failure" in r]
            assert first["before" if loss else "after"]["event_id"] == "controller:1432"
            assert first["after" if loss else "before"]["event_id"] == "controller:1338"
        else:
            assert (
                report["counts"]["variant_added"] == 1
                and report["counts"]["expected_changed"] == 59
            )
    try:
        compare_runs(root / "nd058-210", root / "nd058-211")
    except ComparisonError as e:
        assert "control" in str(e), e
        print("control refused")
    else:
        raise AssertionError

    def read_pair():
        for path in (a, b):
            assert not load_run(path)[-1].get("integrity_errors")

    def compare_pair():
        json.dumps(compare_runs(a, b), separators=(",", ":"))

    samples = {"read_pair": [], "compare_pair": []}
    for n in range(5):
        ops = (read_pair, compare_pair)
        for op in ops if n % 2 == 0 else ops[::-1]:
            start = time.perf_counter()
            op()
            samples[op.__name__].append(round(1000 * (time.perf_counter() - start), 1))
    for k, v in samples.items():
        print(k, v, "median ms", statistics.median(v))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
