"""Audit order identities and both proof sources independently of the timing report."""

import hashlib
import json
import math
import sys
from copy import deepcopy
from pathlib import Path
from statistics import median

from cycle import FIELDS, REVS, scoped, trial

base = scoped.base
sys.path.insert(0, str(trial.ROOT / "src"))
from testence.contracts import load_plan  # noqa: E402
from testence.export import LoadedRun  # noqa: E402
from testence.ui_policy import ui_plan_errors  # noqa: E402


def verify(events, url, units):
    first = events[0]
    params = first["parameters"]
    number = base.NUMBERS[params["number"]]
    if units:
        payload = ('"' + chr(0xD800 + number) + '"').encode("utf-8", "surrogatepass")
        assert params["sample"] == hashlib.sha256(payload).hexdigest()
    assert len(params) == 1 + units
    assert events[-1]["status"] == "passed"
    for e in events:
        assert e["kind"] != "native.used" and e["case_id"] == "save"
        for key in (
            "run_id",
            "worker",
            "attempt_id",
            "proof_id",
            "variant_id",
            "test",
            "parameters",
            "plan_digest",
            "test_digest",
            "policy_digest",
        ):
            assert first[key] and e[key] == first[key]
    starts, ends, checks, api, oracles = [
        [e for e in events if e["kind"] == kind]
        for kind in ("step.start", "step.end", "assertion", "api.request", "oracle")
    ]
    assert len(starts) == 6
    context = ends[-1]["operation"]["browser_context"]
    for i, (start, end) in enumerate(zip(starts, ends, strict=True), 1):
        assert start["step"] == end["step"] == f"s{i}" and end["status"] == "ok"
        assert start["weakenings"] == []
        if i >= 3:
            method = ("fill", "click", "expect_text", "expect_together")[i - 3]
            op = end["operation"]
            assert (
                op["method"] == method
                and op["dispatch"] == "returned"
                and op["browser_context"] == context
            )
            assert op["producer"] == f"testence.dsl.steps.Actions.{method}"
            assert op["engine_type"] == "testence.engine.playwright_cdp.PlaywrightCdpEngine"
            assert start["operation"] == dict(op, dispatch="not_called")
    assert [
        (e["claim_id"], e["assertion_id"], e["oracle_kind"], e.get("step")) for e in checks
    ] == [
        ("visible", "a.visible", "ui", "s5"),
        *(("listing", key, "ui", "s6") for key in FIELDS),
        ("stored", "a.stored", "api", None),
    ]
    assert all(c["outcome"] == "passed" for c in checks)
    assert checks[0]["expected"]["text"] == "Saved" and checks[0]["actual"]["matched"] is True
    for c, (key, (css, value)) in zip(checks[1:-1], FIELDS.items(), strict=True):
        target = f"css='{css}'"
        if key == "count":
            assert (
                c["expected"]
                == c["actual"]
                == dict(
                    together="summary", check="expect_count", target=target, count=1, visible=True
                )
            )
            assert type(c["actual"]["count"]) is int
        else:
            assert c["expected"] == dict(
                together="summary",
                check="expect_text",
                target=target,
                text=value,
                exact=True,
                unique=True,
            )
            assert c["actual"] == dict(target=target, matched=True, unique=True)
    assert all(e["url"] == url + "/state" for e in api)
    assert [(e["method"], e["status"]) for e in api] == [
        ("GET", 200),
        ("GET", 200),
        ("DELETE", 204),
        ("GET", 200),
    ]
    assert api[0]["response"]["body"] == api[-1]["response"]["body"] == {"order": None}
    (oracle,) = oracles
    assert oracle["ok"] and oracle["observation"]["attempts"] == 1
    assert (
        api[1]["response"]["body"]
        == oracle["actual"]
        == checks[-1]["actual"]
        == checks[-1]["expected"]["fields"]
        == {"order": f"order-{number}"}
    )
    (form,) = [e for e in events if "form_integrity" in e]
    assert form["form_integrity"] == "ok"
    seq = [api[0]]
    for i, (start, end) in enumerate(zip(starts, ends, strict=True)):
        seq.append(start)
        if i == 4:
            seq.append(checks[0])
        if i == 5:
            seq.extend(checks[1:-1])
        seq.append(end)
    seq.extend([api[1], oracle, checks[-1], *api[2:], form])
    assert all(a["seq"] < b["seq"] for a, b in zip(seq, seq[1:]))
    return number, first["variant_id"], first["worker"], ends[-1]["duration_ms"]


def mutate(events, plan):
    assert not ui_plan_errors(LoadedRun.from_events(events), plan)
    for fault in ("omit", "api", "inside", "replace"):
        copy = deepcopy(events)
        count = next(
            e for e in copy if e.get("assertion_id") == "count" and e["kind"] == "assertion"
        )
        if fault == "omit":
            copy.remove(count)
        elif fault == "api":
            count["oracle_kind"] = "api"
        else:
            write = deepcopy(
                next(e for e in copy if e["kind"] == "api.request" and e["method"] == "DELETE")
            )
            write.update(method="POST", status=201, url=write["url"].replace("/state", "/save"))
            if fault == "inside":
                copy.insert(copy.index(count), write)
            else:
                index = next(
                    i for i, e in enumerate(copy) if e["kind"] == "step.start" and e["step"] == "s4"
                )
                assert copy[index + 1]["kind"] == "step.end"
                copy[index : index + 2] = [write]
            for i, e in enumerate(copy, copy[0]["seq"]):
                e["seq"] = i
        errors = ui_plan_errors(LoadedRun.from_events(copy), plan)
        assert errors, fault
        print(fault, str(errors)[:180])


def cell(root, name):
    folder = root / name
    data = base.read(folder / "result.json")
    assert data["channel"] == trial.CHANNEL and data["run_id"] == "session-" + name
    pre = json.loads((root / (name + ".log")).read_text(encoding="utf-8-sig").splitlines()[0])
    assert pre["channel"] == trial.CHANNEL and pre["status"] == "ok"
    assert data["ci"] == data["pytest"] == base.read(folder / "ci.json")["final_exit"] == 0
    assert data["verified"] == data["variants"] == data["form_checks"] == trial.CASES
    url = base.read(folder / "testence.json")["base_url"]
    runs = list(base.attempts(folder / "runs" / data["run_id"]))
    rows = sorted(verify(events, url, name == "units") for events in runs)
    assert [r[0] for r in rows] == list(range(trial.CASES)) and len({r[2] for r in rows}) == 4
    assert len({r[1] for r in rows}) == trial.CASES
    assert len({events[0]["proof_id"] for events in runs}) == trial.CASES
    if name == "units":
        log = folder / "runs" / data["run_id"] / "run-gw0.jsonl"
        mutate(
            list(map(json.loads, log.read_bytes().splitlines())), load_plan(folder / "plan.json")
        )
    identity = [data[k] for k in ("test_sha256", "plan_sha256", "variant_sha256")] + [
        r[1] for r in rows
    ]
    return identity, data["clock"], [r[-1] for r in rows]


def stats(values):
    return [
        round(median(values), 3),
        sorted(values)[math.ceil(0.95 * len(values)) - 1],
        max(values),
    ]


def report(root):
    print("units", stats(cell(root, "units")[2]))
    receipt = base.read(root / "duplicate/ci.json")
    assert receipt["final_exit"] and receipt["quality"]["exit_code"] == 10
    failed = list(base.attempts(root / "duplicate/runs/session-duplicate"))
    assert len(failed) == 4
    for events in failed:
        assert events[-1]["status"] == "failed"
        checks = [e for e in events if e["kind"] == "assertion"]
        assert [e["assertion_id"] for e in checks] == ["a.visible", *FIELDS]
        assert [e["assertion_id"] for e in checks if e["outcome"] == "failed"] == ["state"]
        assert all(e["outcome"] == "passed" for e in checks if e["assertion_id"] != "state")
        assert not any(e["kind"] == "oracle" for e in events)
    print("duplicate", len(failed), receipt["final_exit"])
    if not (root / "times.json").is_file():
        return
    times = base.read(root / "times.json")
    assert len(times) == 2 * scoped.PAIRS
    baseline = None
    all_steps = {r: [] for r in REVS}
    delta = []
    for i in range(scoped.PAIRS):
        pair = []
        for rev in REVS:
            name = f"p{i}-{rev}"
            identity, clock, steps = cell(root, name)
            if baseline is None:
                baseline = identity
            assert baseline == identity
            all_steps[rev].extend(steps)
            pair.append(
                [
                    round(times[name] * 1000, 3),
                    clock["pytest_ms"],
                    clock["through_ci_ms"],
                    *stats(steps),
                ]
            )
        diff = [round(b - a, 3) for a, b in zip(*pair, strict=True)]
        delta.append(diff)
        print(i, *pair, diff)
    print("median delta", [round(median(v), 3) for v in zip(*delta, strict=True)])
    for rev, steps in all_steps.items():
        print(rev, len(steps), stats(steps))
    (root / "summary.json").write_text(
        json.dumps(dict(identity=baseline, changes=delta, steps=all_steps))
    )


if __name__ == "__main__":
    assert __debug__
    report(Path(sys.argv[1]).resolve())
