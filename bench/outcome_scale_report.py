"""Report paired invoice runs only when the measured work and evidence agree."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from statistics import median

IDENTITY = (
    "plan",
    "test",
    "variants",
    "cases",
    "steps",
    "delays",
    "assertions",
    "fingerprints",
    "events",
    "writes",
    "server",
    "assurance",
)


def sample(row):
    run = row["id"]
    if row.get("timeline") not in (None, "observe"):
        raise ValueError(f"{run}: injected latency cannot measure speed")
    cases, steps = row["cases"], row["steps"]
    changes = cases * steps
    if (
        row["mode"] != "healthy"
        or row["pytest"] != 0
        or row["quality"] != 0
        or row["failures"] != {}
    ):
        raise ValueError(f"{run}: negative or failed runs must be inspected separately")
    if (
        row["assurance"] != {"verified": cases}
        or row["completed"] != changes
        or row["writes"] != changes
    ):
        raise ValueError(f"{run}: incomplete execution or assurance")
    if row["server"] != {"form": cases, "delete": cases, "read": changes + 2 * cases}:
        raise ValueError(f"{run}: unexpected server activity")
    required = {
        "test.start": cases,
        "test.end": cases,
        "assertion": 5 * changes,
        "persistence.write": changes,
        "oracle": changes,
        "api.request": changes + 3 * cases,
        "step.start": 7 * changes + 2 * cases,
        "step.end": 7 * changes + 2 * cases,
    }
    for key, n in required.items():
        if row["events"].get(key) != n:
            raise ValueError(f"{run}: unexpected {key} count")
    for key, n in {
        "fill": changes,
        "click": changes,
        "wait_for_outcome": changes,
        "expect_text": 4 * changes + cases,
    }.items():
        if row["ops"][key][0] != n:
            raise ValueError(f"{run}: unexpected {key} count")
    costs = row["fingerprint_cost"]
    if {k: v[0] for k, v in costs.items()} != {"testid": 4 * changes + cases, "role": 2 * changes}:
        raise ValueError(f"{run}: changed fingerprint count")
    metrics = dict(
        seconds=row["seconds"],
        with_ci_s=round(row["seconds"] + row["ci_ms"] / 1000, 4),
        p50_ms=row["p50_ms"],
        p95_ms=row["p95_ms"],
        last_worker_ms=row["last_worker_ms"],
        wait_ms=row["ops"]["wait_for_outcome"][1],
        text_ms=row["ops"]["expect_text"][1],
        click_ms=row["ops"]["click"][1],
        testid_fp_ms=costs["testid"][1],
        role_fp_ms=costs["role"][1],
        fp_ms=round(sum(ms for _, ms in costs.values()), 1),
    )
    if not all(math.isfinite(x) and x > 0 for x in (*metrics.values(), row["ci_ms"])):
        raise ValueError(f"{run}: missing or invalid durations")
    return metrics


def compare(pairs):
    """Keep process time separate from sums across concurrent workers."""
    rows = {}
    gains = []
    identity = {}
    for before, after in pairs:
        if before.get("timeline") != after.get("timeline"):
            raise ValueError("different timeline instrumentation")
        for r in (before, after):
            if r["id"] in rows:
                raise ValueError(f"duplicate run: {r['id']}")
            rows[r["id"]] = sample(r)
            for k in IDENTITY:
                if not r[k] or identity.setdefault(k, r[k]) != r[k]:
                    raise ValueError(f"{r['id']}: different or missing {k}")
        a, b = rows[before["id"]], rows[after["id"]]
        gains.append({k: 100 * (1 - b[k] / v) for k, v in a.items()})
    if not gains:
        raise ValueError("specify at least one pair")
    summary = {
        k: dict(pairs=[round(g[k], 2) for g in gains], median=round(median(g[k] for g in gains), 2))
        for k in gains[0]
    }
    return dict(identity=identity, runs=rows, gains_pct=summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pair", action="append", type=Path, nargs=2, metavar=("BEFORE", "AFTER"), required=True
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    pairs = [
        [json.loads((root / "result.json").read_text(encoding="utf-8")) for root in pair]
        for pair in args.pair
    ]
    report = compare(pairs)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    print(json.dumps(report["gains_pct"], indent=2))


if __name__ == "__main__":
    main()
