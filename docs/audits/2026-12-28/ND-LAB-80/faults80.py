"""Perturb only the two gesture records of a real, previously verified Save."""

import json
import sys
from collections import Counter
from pathlib import Path

import testence
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import read_raw_run
from testence.ui_policy import ui_plan_errors_batch

CASES = ("reference", "helper", "delayed", "stable")


def changes(start, end):
    yield "empty-end", start, dict(end, weakenings=[])
    yield "missing-start", {k: v for k, v in start.items() if k != "weakenings"}, end
    for value in (False, None, "", {}):
        yield "start-" + type(value).__name__, dict(start, weakenings=value), end
        yield "end-" + type(value).__name__, start, dict(end, weakenings=value)
    yield "end-weakened", start, dict(end, weakenings=["fast-actionability"])
    yield "missing-count", start, {k: v for k, v in end.items() if k != "children"}
    yield "false-count", start, dict(end, children=False)
    yield "positive-count", start, dict(end, children=1)


def audit(path, mode):
    metadata = json.loads((path / "result.json").read_bytes())
    folder = path / "runs" / metadata["id"]
    events = read_raw_run(folder)
    plan = load_plan(path / "plan.json")
    original = LoadedRun.from_events(events, folder)
    assert not original.integrity_errors
    results = {t.nodeid.split("[")[-1][:-1]: t.assurance for t in original.tests}
    repair = [e for e in events if str(e.get("test", "")).endswith("[client-repair]")]
    (write,) = [e for e in repair if e["kind"] == "persistence.write"]
    (click,) = [e for e in repair if e["kind"] == "step.end" and e["step"] == write["step"]]
    (post,) = [e for e in repair if e["kind"] == "api.request" and e["method"] == "POST"]
    (fresh,) = [
        e for e in repair if e["kind"] == "api.request" and e.get("write_id") == write["event_id"]
    ]
    assert fresh["method"] == "GET" and click["seq"] < post["seq"] < fresh["seq"]
    assert post["status"] == 201 and fresh["status"] == 200
    (errors,) = ui_plan_errors_batch(original, [plan])
    repairs = [e for e in errors if "[client-repair]" in e]
    if mode == "peer":
        # Separate, pinned observation of a failing control in another archive.
        # Never allow this result in either acceptance run on this branch.
        assert metadata["results"]["client-repair"] == "unverified"
        assert results == {**metadata["results"], "client-repair": "verified"}
        assert not repairs
        print("unexpected client-repair verification", path.name, post["event_id"])
    else:
        assert results == metadata["results"]
        assert any("a.stored" in e and "between click and fresh read" in e for e in repairs)
    counts = Counter()
    for name in CASES:
        suffix = f"[{name}]"
        assert metadata["results"][name] == "verified"
        (write,) = [
            e for e in events if e["kind"] == "persistence.write" and e["test"].endswith(suffix)
        ]
        i, j = [
            idx
            for idx, e in enumerate(events)
            if e.get("proof_id") == write["proof_id"]
            and e.get("step") == write["step"]
            and e["kind"] in ("step.start", "step.end")
        ]
        start, end = events[i], events[j]
        assert start["weakenings"] == [] and "weakenings" not in end and end["children"] == 0
        for label, s, t in changes(start, end):
            copy = events.copy()
            copy[i], copy[j] = s, t
            run = LoadedRun.from_events(copy, folder)
            assert not run.integrity_errors
            (test,) = [test for test in run.tests if test.nodeid.endswith(suffix)]
            assert test.status == "passed"
            for old, new in zip(original.tests, run.tests, strict=True):
                if new is not test:
                    assert old == new
            a, b = ui_plan_errors_batch(run, [plan, plan])
            assert a == b
            issues = [e for e in a if suffix in e]
            key = (
                label,
                test.assurance,
                any("a.stored" in e for e in issues),
                any("a.visible" in e for e in issues),
            )
            counts[key] += 1
            if label == "empty-end":
                assert test.assurance == "verified" and not issues
            elif mode == "fixed":
                assert test.assurance == "unverified", key
                for errors in (issues, test.assurance_reasons):
                    assert any(
                        "a.stored" in e and "missing approved browser click" in e for e in errors
                    ), errors
                assert any(
                    "a.visible" in e and "missing ordered UI action click" in e for e in issues
                ), issues
    return counts


if __name__ == "__main__":
    assert __debug__
    source, mode = sys.argv[1:3]
    assert mode in ("before", "peer", "fixed")
    src = Path("outputs/nd-lab80/peer/src" if mode == "peer" else "src").resolve()
    assert Path(testence.__file__).resolve().parent.parent == src
    total = Counter()
    for name in sys.argv[3:]:
        total.update(audit(Path(source) / name, mode))
    assert total
    for key, n in sorted(total.items()):
        print(n, *key)
    for idx in (1, 2, 3):
        print(
            ("attempt", "stored", "visible")[idx - 1],
            "accepted damaged",
            sum(
                n
                for key, n in total.items()
                if key[0] != "empty-end" and key[idx] in (False, "verified")
            ),
        )
