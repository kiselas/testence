"""Only perturb one field on in-memory copies of framework client calls."""

import json
import sys
from pathlib import Path

from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import read_raw_run
from testence.ui_policy import ui_plan_errors_batch


def probe(root):
    data = json.loads((root / "result.json").read_bytes())
    path = root / "runs" / data["id"]
    events = read_raw_run(path)
    original = LoadedRun.from_events(events, path)
    assert not original.integrity_errors
    plan = load_plan(root / "plan.json")
    (post,) = [
        e
        for e in events
        if e["kind"] == "api.request"
        and e["method"] == "POST"
        and e["test"].endswith("[client-repair]")
    ]
    pos = events.index(post)
    active = {}
    for e in events[:pos]:
        if e["kind"] == "test.start":
            active[e["worker"]] = e
        elif e["kind"] == "test.end":
            del active[e["worker"]]
    owner = post["worker"]
    assert owner in active and post["event_id"] == f"{owner}:{post['seq']}"
    assert active[owner]["proof_id"] == post["proof_id"]
    cases = wrong = 0
    for other in active.keys() - {owner}:
        copy = list(events)
        copy[pos] = dict(post, worker=other)
        run = LoadedRun.from_events(copy, path)
        assert not run.integrity_errors and len(run.tests) == len(original.tests) == 22
        (target,) = [t for t in run.tests if t.nodeid.endswith("[client-repair]")]
        one, two = ui_plan_errors_batch(run, [plan, plan])
        assert one == two
        issues = [v for v in one if "[client-repair]" in v]
        cases += 1
        if target.assurance == "verified" and not issues:
            wrong += 1
        elif target.assurance == "unverified":
            assert any("different attempt" in e for e in target.assurance_reasons)
            assert any("a.stored" in e and "between click and fresh read" in e for e in issues)
            for a, b in zip(original.tests, run.tests, strict=True):
                if b is not target:
                    assert a == b
        else:
            raise AssertionError((target.assurance, issues))
    print(path.name, post["event_id"], cases, wrong)
    return cases, wrong


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cases = wrong = 0
    for i in range(6):
        for version in ("782f23b", "6721275"):
            a, b = probe(Path(sys.argv[1]) / f"p{i}-{version}")
            cases += a
            wrong += b
    print("mutations", cases, "wrong", wrong)
    assert cases > 0 and not wrong
