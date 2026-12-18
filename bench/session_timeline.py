"""Audit completed session_scale runs. Never include report generation in cycle times."""

import argparse
import json
import math
from datetime import datetime
from pathlib import Path
from statistics import median

if __package__:
    from .session_scale_report import inspect_run
else:
    from session_scale_report import inspect_run

PHASES = ("setup", "call", "teardown")
LIFECYCLE = (
    "context.fresh",
    "context.create",
    "page.create",
    "page.emulation",
    "page.observers",
    "motion.script",
    "auth",
    "context.close",
)
OPS = {"goto": 1, "expect_text": 2, "fill": 1, "click": 1}
READS = [("GET", 200), ("GET", 200), ("DELETE", 204), ("GET", 200)]


def utc_ms(event):
    stamp = datetime.fromisoformat(event["ts"])
    assert stamp.tzinfo is not None
    return round(stamp.timestamp() * 1000)


def edges(clock, controller, workers):
    start, end = controller
    first = min(a for a, _ in workers)
    last = max(b for _, b in workers)
    launch = clock["start_utc_ns"] / 1e6
    exit_time = clock["exit_utc_ns"] / 1e6
    drift = exit_time - launch - clock["pytest_ms"]
    # Ledger timestamps have millisecond resolution. Don't infer negative intervals.
    assert abs(drift) <= 5, "wall clock moved relative to monotonic clock"
    assert launch - 1 <= start and end <= exit_time + 1
    assert all(start <= a <= b <= end for a, b in workers)
    gap = clock["through_ci_ms"] - clock["pytest_ms"] - clock["evaluate_ci_ms"]
    assert gap >= -0.002
    return {
        "clock_delta_ms": round(drift, 3),
        "launch_to_controller_ms": round(max(0, start - launch), 1),
        "controller_to_workers_ms": first - start,
        "workers_ms": last - first,
        "worker_finish_spread_ms": last - min(b for _, b in workers),
        "workers_to_controller_end_ms": end - last,
        "controller_end_to_exit_ms": round(max(0, exit_time - end), 1),
        "last_worker_to_ci_start_ms": round(max(0, exit_time - last + gap), 1),
        **{k: clock[k] for k in ("pytest_ms", "evaluate_ci_ms", "through_ci_ms")},
    }


def samples(events):
    """One local row per attempt, with separate, possibly nested timings."""
    rows = {}
    active = None
    for e in events:
        kind = e["kind"]
        if not e.get("test"):
            continue  # Worker startup/shutdown has no test even inside setup/teardown.
        if kind == "test.start":
            assert active is None and e["variant_id"] not in rows
            active = e["variant_id"]
            row = {}
            reads = []
            actions = []
            steps = []
            phases = []
        assert active and active == e["variant_id"]
        if kind == "test.end":
            assert phases == list(PHASES) and reads == READS
            assert actions == [None, None, "fill", "click", "expect_text"]
            assert set(row) == {*PHASES, *LIFECYCLE, *OPS, "api"}
            # Only this fixed scenario has five sequential, non-nested UI steps.
            # Includes fingerprint collection, unlike the inner test.waits times.
            row["ui_steps"] = sum(steps)
            row["outside_steps_and_api"] = round(row["call"] - sum(steps) - row["api"], 2)
            assert row["outside_steps_and_api"] >= -0.5  # 10 measurements rounded to 0.1 ms
            row["before_save_check"] = steps[1]
            row["after_save_check"] = steps[4]
            row["attempt"] = duration(e)
            rows[active] = row
            active = None
        elif kind == "step.end":
            assert e["status"] == "ok"
            operation = e.get("operation")
            if operation:
                assert operation["dispatch"] == "returned"
            actions.append(operation["method"] if operation else None)
            steps.append(duration(e))
        elif kind == "api.request":
            reads.append((e["method"], e["status"]))
            row["api"] = row.get("api", 0) + duration(e)
        elif kind == "test.phase":
            phases.append(e["phase"])
            assert e["status"] == "passed"
            row[e["phase"]] = duration(e)
        elif kind == "note" and e.get("lifecycle_phase") in LIFECYCLE:
            key = e["lifecycle_phase"]
            assert key not in row
            row[key] = duration(e)
        elif kind == "test.waits":
            for key, n in OPS.items():
                values = e["by_op"][key]
                assert key not in row and values["n"] == n
                row[key] = duration(values, "ms")
    assert active is None
    return rows


def duration(e, key="duration_ms"):
    value = e[key]
    assert math.isfinite(value) and value >= 0
    return value


def distribution(rows):
    result = {}
    for key in sorted(rows[0]):
        values = sorted(r[key] for r in rows)
        result[key] = {
            "p50": round(median(values), 2),
            "p95": round(values[math.ceil(0.95 * len(values)) - 1], 2),
            "max": round(values[-1], 2),
            "total": round(sum(values), 2),
        }
    return {"n": len(rows), "ms": result}


def windows(shards):
    # Exclude first and last for growth comparisons only. Never trim full-cycle data.
    early, late, workers = [], [], []
    for rows in shards:
        assert len(rows) >= 4
        size = max(1, (len(rows) - 2) // 10)
        left, right = rows[1 : 1 + size], rows[-1 - size : -1]
        early.extend(left)
        late.extend(right)
        workers.append(
            {"attempts": len(rows), "early": distribution(left), "late": distribution(right)}
        )
    return {
        "workers": workers,
        "early": distribution(early),
        "late": distribution(late),
        "all": distribution([row for rows in shards for row in rows]),
    }


def analyze(root, cases):
    result = json.loads((root / "result.json").read_text(encoding="utf-8"))
    identity, summary = inspect_run(root, cases, channel=result.get("channel"))
    identity.update(
        test=result["test_sha256"], plan=result["plan_sha256"], channel=result.get("channel")
    )
    path = root / "runs" / summary["id"]
    bounds = []
    shards = []
    seen = set()
    for worker in ("gw0", "gw1", "gw2", "gw3", None):
        with (path / (f"run-{worker}.jsonl" if worker else "run.jsonl")).open(
            encoding="utf-8"
        ) as f:
            events = list(map(json.loads, f))
        assert events[0]["kind"] == "run.start" and events[-1]["kind"] == "run.end"
        bounds.append((utc_ms(events[0]), utc_ms(events[-1])))
        if worker:
            assert all(e.get("worker") == worker for e in events)
            rows = samples(events)
            assert seen.isdisjoint(rows)
            seen.update(rows)
            shards.append(list(rows.values()))
    assert len(seen) == cases
    return identity, {
        "run_id": summary["id"],
        "edges": edges(result["clock"], bounds[-1], bounds[:-1]),
        **windows(shards),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", type=Path, nargs="+")
    parser.add_argument("--cases", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    runs = []
    identity = None
    for root in args.roots:
        fingerprint, row = analyze(root, args.cases)
        if identity is None:
            identity = fingerprint
        assert fingerprint == identity
        assert not any(previous["run_id"] == row["run_id"] for previous in runs)
        runs.append(row)
        print(row["run_id"], row["edges"])
    with args.out.open("x", encoding="utf-8") as f:
        json.dump({"identity": identity, "runs": runs}, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
