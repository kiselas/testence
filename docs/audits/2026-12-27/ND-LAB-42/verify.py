"""Cross-check paired saves and inject transferred ownership into independent copies."""

import hashlib
import json
import statistics
import sys
from pathlib import Path

from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import read_raw_run
from testence.ui_policy import ui_plan_errors_batch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-41"))
from compare import project  # noqa: E402

BASE, NEW = "82c9ad2", "b329160"


def transfer(root):
    data = json.loads((root / "result.json").read_text())
    path = root / "runs" / data["id"]
    plan = load_plan(root / "plan.json")
    events = read_raw_run(path)
    original = LoadedRun.from_events(events, path)
    assert not original.integrity_errors
    (post,) = [
        e
        for e in events
        if e["kind"] == "api.request"
        and e["method"] == "POST"
        and e["test"].endswith("[client-repair]")
    ]
    pos = events.index(post)
    previous = [
        e for e in events[:pos] if e["kind"] == "test.end" and e["worker"] == post["worker"]
    ]
    others = [e for e in events[:pos] if e["kind"] == "test.end" and e["worker"] != post["worker"]]
    assert previous and others
    for donor in (previous[-1], others[-1]):
        changed = dict(post)
        for key in (
            "test",
            "nodeid",
            "case_id",
            "variant_id",
            "attempt_id",
            "proof_id",
            "attempt",
            "parameters",
        ):
            if key in changed and key in donor:
                changed[key] = donor[key]
        clone = list(events)
        clone[pos] = changed
        run = LoadedRun.from_events(clone, path)
        assert not run.integrity_errors and len(run.tests) == len(original.tests) == 22
        (target,) = [t for t in run.tests if t.nodeid.endswith("[client-repair]")]
        assert target.assurance == "unverified" and target.status == "passed"
        assert any("different attempt" in e for e in target.assurance_reasons)
        assert any("unverified persistence a.stored" in e for e in target.assurance_reasons)
        for a, b in zip(original.tests, run.tests, strict=True):
            if b is not target:
                assert a == b
        one, two = ui_plan_errors_batch(run, [plan, plan])
        assert one == two
        issues = [e for e in one if "[client-repair]" in e]
        assert any("different attempt" in e for e in issues)
        assert any("a.stored" in e and "between click and fresh read" in e for e in issues)
        assert any(
            e.get("event_id") == post["event_id"] and e.get("proof_id") == donor["proof_id"]
            for e in run.events
        )
    return pos


def check(root):
    times = json.loads((root / "times.json").read_text())
    expected = None
    observed = None
    for pair in range(6):
        for version in (BASE, NEW):
            path = root / f"p{pair}-{version}"
            work, count, reads, result = project(path)
            if expected is None:
                expected, observed = work, result
            assert expected == work and observed == result
            assert count == 44 and sum(work[1].values()) == 24
            print(path.name, count, reads, transfer(path), flush=True)
    print("workload", hashlib.sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest())
    a, b = times[BASE], times[NEW]
    print("median %", 100 * (statistics.median(b) / statistics.median(a) - 1))
    print("sum %", 100 * (sum(b) / sum(a) - 1))
    print("wins", sum(y < x for x, y in zip(a, b, strict=True)))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    check(Path(sys.argv[1]))
