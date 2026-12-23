"""Offline diagnosis for local serial runs. No evidence or plan writes."""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from testence.export import LoadedRun
from testence.metrics import load_run

START = {"loyalty.ru.core-295": 1, "loyalty.ru.core-314": 1, "loyalty.ru.core-297": 1}
END = {"loyalty.ru.core-301": 2, "loyalty.ru.core-299": 1, "loyalty.ru.core-322": 2}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def stamp(e):
    return datetime.fromisoformat(e["ts"].replace("Z", "+00:00"))


def windows(bounds, log):
    ids = [start["case_id"] for start, _ in bounds]
    counts = []
    for group, keys in ((START, ids[: len(START)]), (END, ids[-len(END) :])):
        require(set(keys) == group.keys(), "unexpected group order")
        remaining = sum(group.values())
        for key in keys:
            require(ids.count(key) == 1, "repeated scheduled case")
            counts.append(remaining)
            remaining -= group[key]
    entries = [
        tuple(map(int, m.groups()))
        for line in log.splitlines()
        if (m := re.fullmatch(r"[.Fs]*OTP budget (\d+), wait (\d+) ms, elapsed (\d+) ms", line))
    ]
    require([n for n, _, _ in entries] == counts, "unconfirmed window probes")
    require(
        all(delay <= 900001 and elapsed + 2 >= delay for _, delay, elapsed in entries),
        "inconsistent wait",
    )
    duration = stamp(bounds[-len(END)][0]) - stamp(bounds[len(START) - 1][1])
    middle = bounds[len(START) : -len(END)]
    return {
        "charges": counts,
        "wait_ms": sum(r[1] for r in entries),
        "gate_ms": sum(r[2] for r in entries),
        "between_s": round(duration.total_seconds(), 3),
        "other_cases": len(middle),
        "other_test_s": round(sum(e["duration_ms"] for _, e in middle) / 1000, 3),
    }


def login_slack(ledger, bounds, *, move_ms=240_000):
    """Optimistic ceiling for moving work from the second window into CORE-266."""
    ids = [start["case_id"] for start, _ in bounds]
    expiry, last, gate = (
        "training-admin.ru.core-266",
        "banquets.ru.core-454",
        "table-service.ru.core-339",
    )
    require(all(ids.count(key) == 1 for key in (expiry, last, gate)), "unexpected login anchors")
    i, j = ids.index(last), ids.index(gate)
    require(ids.index(expiry) < i and j - i == 96, "unexpected login interval")
    start, boundary = bounds[i][0], bounds[j][0]
    segment = [e for e in ledger if start["seq"] <= e["seq"] < boundary["seq"]]
    clicks = [
        e
        for e in segment
        if e["kind"] == "step.start" and e.get("target") == "role='button' name='Войти'"
    ]
    logins = [
        (e, m["status"])
        for e in segment
        if e["kind"] == "net"
        for m in e["mutations"]
        if m["method"] == "POST" and m["path"] == "/api/auth/login"
    ]
    require(len(clicks) == len(logins) == 1, "unexpected login activity")
    click, (response, status) = clicks[0], logins[0]
    require(
        status == 204
        and click["operation"]["method"] == "click"
        and click["seq"] < response["seq"] < bounds[i][1]["seq"]
        and all(
            start[k] == click[k] == response[k]
            for k in ("case_id", "variant_id", "attempt_id", "worker", "test")
        ),
        "unconfirmed final banquet login",
    )
    # The server sees the login after the click starts. The gate runs inside
    # pytest_runtest_setup, so use setup completion as its latest possible time.
    completed = [
        e
        for e in ledger
        if e["kind"] == "test.phase"
        and e["phase"] == "setup"
        and boundary["seq"] < e["seq"] < bounds[j][1]["seq"]
    ]
    require(len(completed) == 1 and completed[0]["case_id"] == gate, "missing setup boundary")
    gap = round((stamp(completed[0]) - stamp(click)).total_seconds() * 1000)
    available = round(sum(b["duration_ms"] for _, b in bounds[i + 1 : j]))
    require(gap >= available >= move_ms > 0, "impossible move")
    slack = max(0, gap - 300_000)
    return {
        "between_tests": j - i - 1,
        "work_ms": available,
        "click_to_setup_end_ms": gap,
        "move_ms": move_ms,
        "net_saving_ceiling_ms": min(slack, move_ms),
        "replacement_wait_floor_ms": max(0, move_ms - slack),
    }


def analyze(suite, number, *, proofs=None):
    name = f"nd058-{number}"
    ledger = load_run(suite / "runs" / name)
    run = LoadedRun.from_events(ledger)
    require(
        not run.integrity_errors and all(e.get("run_id") == name for e in ledger), "invalid ledger"
    )
    end = ledger[-1]
    require(
        end["kind"] == "run.end"
        and not any(
            end[k]
            for k in (
                "collection_errors",
                "deselected",
                "broken",
                "skipped",
                "aborted",
                "not_run",
                "reruns",
            )
        ),
        "unfinished series",
    )
    bounds = []
    opened = None
    seen = set()
    missing = {}
    groups = []
    required = Counter()
    outcomes = Counter()
    phases = Counter()
    waits = Counter()
    calls = Counter()
    wait_samples = set()
    bad = Counter()
    for e in ledger:
        kind = e["kind"]
        if kind == "test.start":
            require(opened is None and (not bounds or stamp(bounds[-1][1]) <= stamp(e)), "overlap")
            opened = e
            declared = {
                (a["claim_id"], a["id"], a["oracle"])
                for a in e["assertions"]
                if a.get("required", True)
            }
            require(declared, "empty case")
            if proofs is not None:
                scope = (e["case_id"], e["variant_id"], e["plan_digest"], e["policy_digest"])
                for key in declared:
                    require((*scope, *key) not in proofs, "repeated declaration")
                    proofs[(*scope, *key)] = "unreached"
            required.update(a[2] for a in declared)
            seen = set()
        elif kind in {"assertion", "test.end", "test.phase", "test.waits"}:
            require(
                opened
                and all(
                    opened.get(k) == e.get(k)
                    for k in ("proof_id", "case_id", "variant_id", "worker", "attempt_id")
                ),
                "mixed attempt",
            )
            if kind == "assertion":
                key = e["claim_id"], e["assertion_id"], e["oracle_kind"]
                require(key not in seen, "duplicate observation")
                seen.add(key)
                if key in declared:
                    outcomes[e["outcome"]] += 1
                    if proofs is not None:
                        proofs[(*scope, *key)] = e["outcome"]
            elif kind == "test.phase":
                phases[e["phase"]] += e["duration_ms"]
            elif kind == "test.waits":
                require(e["proof_id"] not in wait_samples, "duplicate wait sample")
                wait_samples.add(e["proof_id"])
                for op, row in e["by_op"].items():
                    if not re.fullmatch(r"[a-z_]+", op):
                        op = "other"
                    waits[op] += row["ms"]
                    calls[op] += row["n"]
                    bad[op] += sum(
                        stat["ms"] for key, stat in row.get("outcomes", {}).items() if key != "ok"
                    )
            else:
                bounds.append((opened, e))
                if declared - seen:
                    missing[e["case_id"]] = len(declared - seen)
                if (
                    e.get("error_kind") == "test_code"
                    and "ExceptionGroup" in (e.get("error") or "")
                    and "OracleFailed" in (e.get("error_trace") or "")
                ):
                    groups.append(e["case_id"])
                opened = None
    require(
        not opened and len(run.tests) == len(bounds) == end["passed"] + end["failed"], "test count"
    )
    require(
        len({a["worker"] for a, _ in bounds}) == 1
        and len({(a["case_id"], a["variant_id"]) for a, _ in bounds}) == len(bounds),
        "not a serial inventory",
    )
    require(
        sum(outcomes.values()) + sum(missing.values()) == sum(required.values()),
        "missing proof accounting",
    )
    result = {
        "diagnostic_only": True,
        "run": name,
        "tests": len(bounds),
        "ms": end["duration_ms"],
        "required": dict(required),
        "observed": dict(outcomes),
        "missing": missing,
        "group_candidates": groups,
        "phase_ms": {k: round(v, 1) for k, v in phases.items()},
        "wait_samples": len(wait_samples),
        "wait_top": [
            [op, calls[op], round(ms, 1), round(bad[op], 1)] for op, ms in waits.most_common(9)
        ],
        "slowest": [
            [e["case_id"], e["duration_ms"]]
            for _, e in sorted(bounds, key=lambda pair: -pair[1]["duration_ms"])[:6]
        ],
    }
    if number in {461, 463, 470, 476}:
        log = (suite / ".local" / f"{name}.log").read_text(encoding="utf-8-sig")
        result["windows"] = windows(bounds, log)
        # Diagnostic categories for these synthetic stand receipts only. The
        # framework must classify exceptions from objects at capture time.
        interrupted = Counter()
        for start, stop in bounds:
            case = start["case_id"]
            if case in missing:
                message = stop.get("error") or ""
                category = "other"
                if "Offline QR reader failed" in message:
                    category = "reader"
                elif "Browser login" in message and "429" in message:
                    category = "login"
                interrupted[category] += missing[case]
        result["missing_by_symptom"] = dict(interrupted)
        if number in {463, 470, 476}:
            entries = re.findall(r"Login window ([\w.-]+), wait (\d+) ms, elapsed (\d+) ms", log)
            require(
                [e[0] for e in entries]
                == ["training-admin.ru.core-253", "table-service.ru.core-339"]
                and all(int(w) <= 300001 and int(t) + 2 >= int(w) for _, w, t in entries),
                "unconfirmed login boundaries",
            )
            result["login_gates_ms"] = [[int(w), int(t)] for _, w, t in entries]
            require(not any(int(w) for _, w, _ in entries), "existing login wait")
            result["move_from_second_window"] = login_slack(ledger, bounds)
    return result


def recovery(suite):
    """Compare two complete serial inventories by identity. No cross-run verdicts."""
    before, after = {}, {}
    analyze(suite, 461, proofs=before)
    analyze(suite, 463, proofs=after)
    require(before.keys() == after.keys(), "different obligation or plan")
    totals = Counter()
    failed = Counter()
    for key, old in before.items():
        new = after[key]
        if old == "unreached":
            area = "banquets" if key[0].startswith("banquets.") else "other"
            totals[f"{area}_{new}"] += 1
            if new == "failed":
                failed[key[0]] += 1
        else:
            totals["unchanged_outcome" if new == old else "changed_outcome"] += 1
    return {
        "diagnostic_only": True,
        "counts": dict(totals),
        "newly_observed_failures": dict(failed),
    }


if __name__ == "__main__":
    root = Path(sys.argv[1])
    print(
        json.dumps(recovery(root) if sys.argv[2] == "compare" else analyze(root, int(sys.argv[2])))
    )
