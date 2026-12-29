"""Audit CORE-443 proof equivalence and partition the manager's monotonic clock."""

import json
import math
import sys
from collections import Counter
from pathlib import Path

from bundle_compare import load
from bundle_plugin import routes
from bundle_processes import verify
from module_replay import INVITATION, TRIALS, inventory

from testence.controls import Control

CID = "banquets.ru.core-443"
KEY = CID, "default"
DEFECTS = {"drop", "late", "missing"}
PHASES = {
    "begin",
    "passed",
    "failed",
    "blocked",
    "released",
    "visible",
    "heartbeat",
    "session.ready",
    "dropped",
}


def timeline(data, trial):
    assert set(data) == {"events", "calls"} and len(data["calls"]) == 2
    rows = data["events"]
    last = 0
    for kind, stage, ms in rows:
        assert kind in PHASES and type(stage) is int and stage in (0, 1, 2)
        assert type(ms) in (float, int) and math.isfinite(ms) and last <= ms
        last = ms

    def times(kind, stage):
        return [ms for k, s, ms in rows if (k, s) == (kind, stage)]

    def one(kind, stage):
        (ms,) = times(kind, stage)
        return ms

    assert times("session.ready", 0)
    assert [s for k, s, _ in rows if k == "begin"] == [1, 2]
    assert [s for k, s, _ in rows if k in {"passed", "failed"}] == [1, 2]
    assert [k for k, _, _ in rows if k in {"passed", "failed"}] == [
        "passed",
        "failed" if trial in DEFECTS else "passed",
    ]
    assert bool(times("blocked", 2)) == bool(times("released", 2)) == (trial == "late")
    assert bool(times("dropped", 2)) == (trial == "drop")
    assert one("passed", 1) <= one("begin", 2)
    result = []
    for stage, (entry, elapsed, exit_ns) in enumerate(data["calls"], 1):
        assert all(type(v) is int and v > 0 for v in (entry, elapsed, exit_ns))
        negative = stage == 2 and trial in DEFECTS
        start = one("begin", stage)
        stop = one("failed" if negative else "passed", stage)
        assert elapsed / 1e6 - 2 <= stop - start <= (entry + elapsed + exit_ns) / 1e6 + 2
        arrival = times("heartbeat", stage)[0]
        if negative:
            assert elapsed >= 10_000_000_000
            if trial == "drop":
                assert start <= arrival <= one("dropped", stage) <= stop and not times(
                    "visible", stage
                )
            elif trial == "late":
                assert (
                    one("blocked", stage)
                    <= start
                    <= arrival
                    <= stop
                    < one("released", stage)
                    <= one("visible", stage)
                )
            else:
                assert arrival <= one("visible", stage) <= start
                assert any(one("visible", stage) <= t <= start for t in times("visible", 1))
            continue
        assert elapsed <= 10_000_000_000
        shown = times("visible", stage)[0]
        assert start <= arrival <= shown <= stop
        result.append(
            (arrival - start, shown - arrival, stop - shown, elapsed / 1e6, (entry + exit_ns) / 1e6)
        )
    return result


def check_clock_guards(data):
    """Negative receipts never supply a duration for a successful trial."""
    for kind in ("heartbeat", "visible", "begin", "passed"):
        for stage in (1, 2):
            events = [row for row in data["events"] if row[:2] != [kind, stage]]
            try:
                timeline({**data, "events": events}, "observe")
            except (AssertionError, ValueError, IndexError):
                continue
            raise AssertionError("Missing signal went undetected")
    calls = [row.copy() for row in data["calls"]]
    calls[0][1] = 1
    try:
        timeline({**data, "calls": calls}, "observe")
    except AssertionError:
        return
    raise AssertionError("Unrelated engine interval went undetected")


def receipts(events):
    return {
        e["assertion_id"]: json.dumps(e["actual"], sort_keys=True, allow_nan=False)
        for e in events
        if e["kind"] == "assertion" and e["case_id"] == CID
    }


def methods(events):
    return [
        e["operation"]["method"]
        for e in events
        if e["kind"] == "step.end" and e["case_id"] == CID and e.get("operation")
    ]


def audit(suite, output):
    import preflight
    from stand import compare

    plans = inventory(suite)
    spec = "banquet-invitation.md"
    cid, plan = plans[spec]
    assert cid == CID
    config = load(suite / "testence.json")
    injected = "missing-organizer"
    control = Control.from_json({"name": injected, **config["controls"][injected]})
    statuses = load(output / "completed.json")
    assert list(statuses) == list(TRIALS)
    assert [s for _, k, s in routes(output / "15158.jsonl", 15158) if k == "login"] == [204] * len(
        TRIALS
    )
    reference, old = compare.serial_cases(suite / "runs/s8295-f-pairedcss")
    original = reference[KEY]
    assert original.plan == plan.digest and original.status == "passed"
    prior = receipts(old)
    assert len(prior) == len(original.required) == 18 and len(methods(old)) == 42
    baseline = None
    profile = []
    writes = None
    for trial in TRIALS:
        name = output.name + "-" + trial
        folder = output / name
        failed = trial in DEFECTS
        validation = load(folder / "plans" / (spec + "-validate.json"))
        readiness = load(folder / "plans" / (spec + "-prepare.json"))
        assert (
            preflight.check_pair(
                spec, {CID}, validation, readiness, preflight.readiness_config(suite)
            )
            == plan.digest
        )
        info = load(folder / "inspection.json")
        timing = load(folder / "timing.json")
        assert info["tests"] == 1 and info["run_id"] == name and not info["integrity_errors"]
        assert info["execution"] == ({"failed": 1} if failed else {"passed": 1})
        assert info["assurance"] == ({"violated": 1} if failed else {"verified": 1})
        assert statuses[trial] == timing["code"] == int(failed)
        verify(load(folder / "api.json"), "paired")
        traffic = Counter(
            (k, s) for _, k, s in routes(folder / "15166.jsonl", 15166) if k != "other"
        )
        if writes is None:
            writes = traffic
        assert writes == traffic and traffic["template", 200] == 1
        cases, events = compare.serial_cases(
            suite / "runs" / name, control if trial == "missing" else None
        )
        assert set(cases) == {KEY}
        case = cases[KEY]
        assert case.plan == plan.digest and case.status == ("failed" if failed else "passed")
        assert case.source == original.source and case.policy == original.policy
        assert case.required == case.observations.keys() == original.required
        assert case.expected == original.expected and case.declared == original.declared
        assert methods(events) == methods(old)
        (end,) = [e for e in events if e["kind"] == "test.end"]
        assert end["nodeid"] == INVITATION
        assert all(
            oracle == case.declared[k] and status in {"passed", "failed"}
            for k, (oracle, status) in case.observations.items()
        )
        bad = {k[1] for k, (_, s) in case.observations.items() if s == "failed"}
        assert bad == ({CID + ".both"} if failed else set())
        measured = receipts(events)
        assert set(measured) == set(prior)
        assert all(measured[k] == prior[k] for k in prior if k not in bad)
        if trial == "plain":
            baseline = cases
            assert not (folder / "presence.json").exists()
        if trial == "missing":
            (change,) = compare.control_delta(baseline, cases, control)["variants"]
            assert change["new_failures"] == [CID + ".both"] and not change["already_failed"]
        durations = []
        for suffix in ("first", "both"):
            (record,) = [
                e
                for e in events
                if e["kind"] == "assertion" and e["assertion_id"] == CID + "." + suffix
            ]
            (step,) = [e for e in events if e["kind"] == "step.end" and e["step"] == record["step"]]
            assert step["operation"]["method"] == "expect_visible"
            durations.append((record["seq"], step["duration_ms"]))
        print(name, timing["ms"], durations, sorted(bad))
        if trial != "plain":
            data = load(folder / "presence.json")
            details = timeline(data, trial)
            if not failed:
                check_clock_guards(data)
                profile.extend(details)
                print(
                    "wait/DOM/tail/engine/clock ms",
                    [[round(t, 2) for t in part] for part in details],
                )
    assert len(profile) == 4
    return profile


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) < 3:
        raise SystemExit("Require assertions, suite and at least one series")
    suite = Path(sys.argv[1]).resolve()
    sys.path.append(str(suite))
    outputs = [Path(arg).resolve() for arg in sys.argv[2:]]
    assert len(set(outputs)) == len(outputs)
    results = [row for output in outputs for row in audit(suite, output)]
    totals = [sum(col) for col in zip(*results, strict=True)]
    print(
        "verified",
        len(results),
        [round(t, 2) for t in totals],
        "arrival %",
        round(100 * totals[0] / sum(totals[:3]), 2),
    )
