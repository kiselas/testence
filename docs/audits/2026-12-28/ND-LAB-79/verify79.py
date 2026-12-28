"""Audit the explanation independently of the verdict on the synthetic Saved step."""

import json
import sys
from pathlib import Path


def check(folder):
    run = folder / "hidden"
    tests = (run / "pytest.log").read_text(encoding="utf-8")
    hint = "1 element matches, no visible box"
    assert hint in tests and "showing 'Saved'" not in tests
    seen = set()
    for log in sorted((run / "runs" / "session-hidden").glob("run-gw*.jsonl")):
        events = list(map(json.loads, log.read_bytes().splitlines()))
        (step,) = [e for e in events if e["kind"] == "step.end" and e["step"] == "s5"]
        (check,) = [e for e in events if e["kind"] == "assertion"]
        assert step["proof_id"] == check["proof_id"] and step["proof_id"] not in seen
        assert step["status"] == "fail" and check["outcome"] == "failed"
        assert check["claim_id"] == "visible" and check["assertion_id"] == "a.visible"
        assert step["error"] == f"AssertionError: {check['actual']['error']} [{hint}]"
        seen.add(step["proof_id"])
        print(step["test"], step["worker"], step["duration_ms"], step["error"])
    assert len(seen) == 4


if __name__ == "__main__":
    assert __debug__
    check(Path(sys.argv[1]).resolve())
