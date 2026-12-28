"""Audit module outcomes and readiness independently, without granting credit for known failures."""

import json
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path

from bundle_plugin import routes
from bundle_processes import verify
from module_replay import CASES, MODULE, inventory
from row_time import profile


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def values(events):
    observed = {}
    for row in events:
        if row["kind"] == "assertion" and row["case_id"] in CASES:
            key = tuple(row[k] for k in ("case_id", "variant_id", "claim_id", "assertion_id"))
            assert key not in observed
            observed[key] = json.dumps(row["actual"], sort_keys=True, allow_nan=False)
    assert len(observed) == 1063
    return observed


def changed_values(left, right):
    assert left.keys() == right.keys()
    return {k for k in left if left[k] != right[k]}


def ledger(suite, name, plans, *, historical=False):
    from stand import compare

    all_cases, events = compare.serial_cases(suite / "runs" / name)
    selected = [
        (e["case_id"], e["variant_id"])
        for e in events
        if e["kind"] == "test.end" and e["nodeid"].startswith(MODULE + "::")
    ]
    assert len(selected) == len(CASES) and set(selected) == {(key, "default") for key in CASES}
    if not historical:
        assert set(selected) == all_cases.keys()
    cases = {key: all_cases[key] for key in selected}
    by_id = {key: plan for key, plan in plans.values()}
    for (cid, _), case in cases.items():
        plan = by_id[cid]
        required = {(a.claim_id, a.id): a.oracle for a in plan.assertions if a.required}
        assert case.plan == plan.digest and case.declared == required
        assert case.required == case.observations.keys() == required.keys() == case.expected.keys()
        failed = any(status == "failed" for _, status in case.observations.values())
        assert case.status == ("failed" if failed else "passed")
    assert sum(len(c.required) for c in cases.values()) == 1063
    return cases, events


def same(left, right, *, historical=False):
    from stand import compare

    assert list(left) == list(right)
    for key, case in left.items():
        assert case.status == right[key].status
        if not historical:
            assert case.source == right[key].source and case.policy == right[key].policy
    review = compare.expectations(left, right)
    if review["changes"]:
        for row in review["changes"][:30]:
            print("difference", row["assertion"], row["reasons"])
    assert review["same_proof"] == 1063 and not review["changes"]


def controls(cases, observed):
    from stand import compare

    other = deepcopy(cases)
    checks = 0
    for case in other.values():
        for key, (oracle, status) in case.observations.items():
            case.observations[key] = (oracle, "failed" if status == "passed" else "passed")
            checks += 1
    assert len(compare.expectations(cases, other)["changes"]) == checks == 1063
    # Keep case and assertion failure counts unchanged. Move each violation
    # to a different check under the same case, and check its exact identity.
    other = deepcopy(cases)
    swapped = 0
    for case in other.values():
        outcomes = case.observations
        bad = [k for k, (_, s) in outcomes.items() if s == "failed"]
        good = [k for k, (_, s) in outcomes.items() if s == "passed"]
        assert len(bad) <= len(good)
        for x, y in zip(bad, good[: len(bad)], strict=True):
            outcomes[x] = (outcomes[x][0], "passed")
            outcomes[y] = (outcomes[y][0], "failed")
            swapped += 1
    assert swapped and len(compare.expectations(cases, other)["changes"]) == 2 * swapped
    # A different measured value can leave a failed check failed.
    altered = {key: "[" + value + "]" for key, value in observed.items()}
    assert changed_values(observed, altered) == observed.keys()
    print("mutations", checks, "moved", swapped, "values", len(altered))


def operations(events, *, typed_hidden=False):
    steps = [
        (e["case_id"], e["step"], e["operation"]["method"], e["status"])
        for e in events
        if e["kind"] == "step.end" and e.get("operation")
    ]
    assert len(steps) == (1833 if typed_hidden else 1783)
    return steps


def different_steps(left, right):
    return [i for i, (a, b) in enumerate(zip(left, right, strict=True)) if a != b]


def audit(suite, output, plans, mode, *, typed_hidden=False):
    import preflight

    logins = Counter(s for _, k, s in routes(output / "15158.jsonl", 15158) if k == "login")
    assert logins == {204: len(CASES)}, (output.name, "login", logins)
    assert set(load(output / "completed.json")) == {mode}
    name = output.name + "-" + mode
    folder = output / name
    timing = load(folder / "timing.json")
    info = load(folder / "inspection.json")
    config = preflight.readiness_config(suite)
    for path, (cid, plan) in plans.items():
        validation = load(folder / "plans" / (path + "-validate.json"))
        readiness = load(folder / "plans" / (path + "-prepare.json"))
        assert preflight.check_pair(path, {cid}, validation, readiness, config) == plan.digest
    cases, events = ledger(suite, name, plans)
    outcomes = Counter(v.status for v in cases.values())
    assert info["run_id"] == name and info["tests"] == len(cases) and not info["integrity_errors"]
    assert info["execution"] == dict(outcomes)
    assert info["assurance"] == dict(
        Counter("verified" if v.status == "passed" else "violated" for v in cases.values())
    )
    assert timing["code"] == int(bool(outcomes["failed"])) == load(output / "completed.json")[mode]
    windows = verify(load(folder / "api.json"), "serial" if mode == "serial" else "paired")
    build = int((output / "build-ms.txt").read_text(encoding="utf-8-sig"))
    assert build > 0
    if mode == "pairedcss":
        extra = load(output / "private-ms.json")
        assert type(extra) is int and extra > 0
        private, login = load(output / "private.json"), load(output / "bundle.json")
        assert private["profile"] == login["profile"] and private["nonce"] == login["nonce"]
        assert private["directory"] != login["directory"] and private["files"] != login["files"]
        build += extra
    writes = Counter()
    for port in (15166, 15167):
        traffic = routes(folder / f"{port}.jsonl", port)
        writes.update((port, k, s) for _, k, s in traffic if k != "other")
        passed = Counter(k for _, k, s in traffic if 200 <= s < 300 and k != "other")
        assert passed == ({"command": 106, "template": 25} if port == 15166 else {"command": 3})
        print(name, port, dict(passed))
    if typed_hidden:
        from hidden_contract import verify as verify_hidden

        verify_hidden(events, typed=True)
    steps = operations(events, typed_hidden=typed_hidden)
    phase_rows = [e for e in events if e["kind"] == "test.phase"]
    assert Counter((e["case_id"], e["phase"]) for e in phase_rows) == {
        (cid, p): 1 for cid in CASES for p in ("setup", "call", "teardown")
    }
    calls = Counter({e["case_id"]: e["duration_ms"] for e in phase_rows if e["phase"] == "call"})
    phases = {
        p: round(
            sum(e["duration_ms"] for e in phase_rows if e["phase"] == p),
            1,
        )
        for p in ("setup", "call", "teardown")
    }
    for fixture, count in (("_banquet_processes", 1), ("banquet_manager", 24)):
        (row,) = [r for r in events[-1]["fixture_timing"] if r["name"] == fixture]
        assert row["setups"] == row["teardowns"] == count
        phases[fixture] = round((row["setup_ns"] + row["teardown_ns"]) / 1e6, 1)
    print(
        name, dict(outcomes), timing, phases, round(windows["start"], 1), round(windows["stop"], 1)
    )
    phases.update(api_start=windows["start"], api_stop=windows["stop"])
    phases["with_build"] = timing["ms"] + build
    prep = folder / "prepare-time.json"
    total = output / "stand-ms.txt"
    if prep.exists() or total.exists():
        assert prep.exists() and total.exists()
        clock = load(prep)
        assert type(clock["workers"]) is int and clock["workers"] in (1, 2)
        assert type(clock["ns"]) is int and clock["ns"] > 0
        print("readiness workers", name, clock["workers"])
        phases["prepare"] = clock["ns"] / 1e6
        phases["with_preparation"] = phases["with_build"] + phases["prepare"]
        phases["stand"] = int(total.read_text(encoding="utf-8-sig"))
        assert phases["stand"] >= phases["with_preparation"]
    count, groups = profile(events)
    links = groups["click", "ok", "banquets"]
    assert count == len(CASES) and len(links) == 25
    phases["banquet_links"] = sum(ms for ms, _ in links)
    guests = {
        (e["proof_id"], e["step"])
        for e in events
        if e["kind"] == "assertion"
        and e["assertion_id"] in {"banquets.ru.core-443.first", "banquets.ru.core-443.both"}
    }
    assert len(guests) == 2
    for core, method, status in ((443, "expect_visible", "ok"), (463, "expect_together", "fail")):
        rows = [
            (e["seq"], e["duration_ms"])
            for e in events
            if e["kind"] == "step.end"
            and e["case_id"] == f"banquets.ru.core-{core}"
            and (e.get("operation") or {}).get("method") == method
            and e["status"] == status
            and (core != 443 or (e["proof_id"], e["step"]) in guests)
        ]
        assert len(rows) == 2, (core, rows)
        phases[f"{core}_{method}"] = sum(ms for _, ms in rows)
        print(core, rows)
    return cases, {"wall": timing["ms"], **phases}, calls, writes, steps, values(events)


def report(left, right):
    for key in left:
        print(
            key,
            round(left[key], 1),
            round(right[key], 1),
            round(100 * (1 - right[key] / left[key]), 2),
        )


def main(suite, outputs):
    if not __debug__:
        raise RuntimeError("The audit requires Python assertions")
    sys.path.append(str(suite))
    plans = inventory(suite)
    before, earlier = ledger(suite, "nd058-470", plans, historical=True)
    reference, later = ledger(suite, "nd058-476", plans, historical=True)
    same(before, reference, historical=True)
    known = values(later)
    assert not changed_values(values(earlier), known)
    controls(reference, known)
    print("reference", len(reference), 1063, Counter(c.status for c in reference.values()))
    assert len(set(outputs)) == len(outputs) and len(outputs) % 2 == 0
    totals = Counter(), Counter()
    calls = Counter(), Counter()
    first = None
    candidate_mode = None
    for serial, paired in zip(outputs[::2], outputs[1::2], strict=True):
        baseline, x, a, w, ops, initial = audit(suite, serial, plans, "serial")
        if candidate_mode is None:
            (candidate_mode,) = load(paired / "completed.json")
            assert candidate_mode in {"paired", "paireddev", "pairedcss"}
        candidate, y, b, v, actual, measured = audit(suite, paired, plans, candidate_mode)
        assert x.keys() == y.keys() and (not totals[0] or totals[0].keys() == x.keys())
        if "prepare" in x:
            import preflight
            from preparation_compare import period

            config = preflight.readiness_config(suite)
            assert period(serial / (serial.name + "-serial"), plans, config) == period(
                paired / (paired.name + "-" + candidate_mode), plans, config
            )
        assert w == v, (w - v, v - w)
        changed_steps = different_steps(ops, actual)
        assert not changed_steps, changed_steps[:20]
        if first is None:
            swapped = ops.copy()
            swapped[0], swapped[1] = ops[1], ops[0]
            assert Counter(swapped) == Counter(ops)
            assert different_steps(ops, swapped) == [0, 1]
            first = (baseline, w, ops)
        else:
            same(first[0], baseline)
            assert first[1:] == (w, ops)
        same(reference, baseline, historical=True)
        assert not changed_values(known, initial)
        differences = changed_values(initial, measured)
        for key in sorted(differences)[:30]:
            print("actual changed", key[-1])
        same(baseline, candidate)
        assert not differences
        for i, (times, per_case) in enumerate(((x, a), (y, b))):
            totals[i].update(times)
            calls[i].update(per_case)
        report(x, y)
        print(
            "failures",
            [
                (k[0], sum(s == "failed" for _, s in v.observations.values()))
                for k, v in candidate.items()
                if v.status == "failed"
            ],
        )
        print("matched", len(candidate), 1063)
    if outputs:
        print("total ms", len(outputs) // 2, "pairs")
        report(*totals)
        print("call ms")
        report(*calls)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), [Path(p).resolve() for p in sys.argv[2:]])
