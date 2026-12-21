"""Print only reviewed ND-058 run 214 aggregates, never page data."""

import argparse
from collections import Counter
from pathlib import Path

from testence.metrics import load_run

KEY = ("case_id", "variant_id", "attempt_id", "proof_id")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    rows = load_run(parser.parse_args().run)
    assert rows[-1]["run_status"] == "failed" and not rows[-1].get("integrity_errors")
    counts = Counter()
    durations = Counter()
    seen = set()
    for e in rows:
        if e["kind"] != "test.waits":
            continue
        key = tuple(e[k] for k in KEY)
        assert key not in seen
        seen.add(key)
        for op, record in e["by_op"].items():
            for outcome, data in record["outcomes"].items():
                counts[op, outcome] += data["n"]
                durations[op, outcome] += data["ms"]
        bad = e["by_op"].get("expect_text", {}).get("outcomes", {}).get("failed")
        if not bad:
            continue
        events = [r for r in rows if tuple(r.get(k) for k in KEY) == key]
        failed = {
            r["step"]
            for r in events
            if r["kind"] == "assertion" and r["outcome"] == "failed" and r["oracle_kind"] == "ui"
        }
        steps = [r for r in events if r["kind"] == "step.start"]
        indices = [i for i, r in enumerate(steps) if r["step"] in failed]
        assert len(indices) == len(failed) == bad["n"]
        assert all(steps[i]["operation"]["method"] == "expect_text" for i in indices)
        span = steps[indices[0] : indices[-1] + 1]
        print(key[0], [(r["step"], r.get("operation", {}).get("method")) for r in span])
    assert len(seen) == 134
    for op, ms in durations.most_common(6):
        print(op, counts[op], round(ms, 1))
    for op in ("expect_text", "expect_visible"):
        top = sorted(
            (r["ms"], e["case_id"])
            for e in rows
            if e["kind"] == "test.waits"
            for r in e["top"]
            if r["op"] == op and r["ok"]
        )
        print(op, "top subset", len(top), round(sum(d for d, _ in top), 1), top[-6:])


if __name__ == "__main__":
    main()
