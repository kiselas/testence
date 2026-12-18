"""Summarize measured UI revisions. Keep process and per-change costs separate."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median


def summarize(path):
    data = json.loads((path / "result.json").read_text(encoding="utf-8"))
    report = data["timing"]
    operations = {o["name"]: o for o in report["operations"]}
    lifecycle = {o["name"]: o for o in report["lifecycle"]}
    samples = []
    failures = []
    delays = data["delay"] if isinstance(data["delay"], list) else []
    by_delay = defaultdict(list)
    badge = data.get("badge")
    method = "expect_visible" if badge else "expect_text"
    if badge in ("enabled", "disabled"):
        method = f"expect_{badge}"
    claim_prefix = "receipt." if badge else "visible."
    numbers = {hashlib.sha256(str(i).encode()).hexdigest(): i for i in range(data["cases"])}
    for shard in (path / "runs" / data["id"]).glob("run-*.jsonl"):
        started = None
        pending = {}
        with shard.open(encoding="utf-8") as file:
            for line in file:
                if '"step.start"' not in line and '"assertion"' not in line and method not in line:
                    continue
                e = json.loads(line)
                if e["kind"] == "step.start" and (e.get("operation") or {}).get("method") == "fill":
                    assert started is None
                    started = (e["variant_id"], datetime.fromisoformat(e["ts"]))
                elif (
                    delays
                    and e["kind"] == "step.end"
                    and (e.get("operation") or {}).get("method") == method
                ):
                    delay = pending.pop((e["variant_id"], e["step"]))
                    by_delay[delay].append(e["duration_ms"])
                elif e["kind"] == "assertion":
                    assert started is not None and started[0] == e["variant_id"]
                    if delays and e["claim_id"].startswith(claim_prefix):
                        number = numbers[e["parameters"]["number"]]
                        revision = int(e["claim_id"].split(".")[-1])
                        delay = delays[(revision - 1 + number) % len(delays)]
                        pending[e["variant_id"], e["step"]] = delay
                    if e["outcome"] == "failed":
                        failures.append(e["assertion_id"])
                        started = None
                    elif e["oracle_kind"] == "api":
                        elapsed = (
                            datetime.fromisoformat(e["ts"]) - started[1]
                        ).total_seconds() * 1000
                        assert elapsed >= 0
                        samples.append(round(elapsed, 2))
                        started = None
        assert started is None and not pending
    end = data["steps"]
    receipt_failed = data["mode"] in ("hidden", "stuck", "vanish")
    if data["mode"] in ("lost", "stale") or receipt_failed:
        end = data["at"]
        claim = (
            "receipt" if receipt_failed else {"lost": "stored", "stale": "visible"}[data["mode"]]
        )
        assert failures == [f"a.{claim}.{end}"] * data["cases"]
    assert len(samples) + len(failures) == data["writes"] == data["cases"] * end
    assert operations["click"]["n"] == operations["fill"]["n"] == data["writes"]
    if badge:
        assert operations[method]["n"] == data["writes"]
    if data.get("pending"):
        assert (
            operations["expect_hidden"]["n"] == operations["expect_visible"]["n"] == data["writes"]
        )
    if data.get("revision_check"):
        assert operations["expect_" + data["revision_check"]]["n"] == data["writes"]
    if data.get("attribute"):
        assert operations["expect_attribute"]["n"] == data["writes"]
    if data.get("field") == "value":
        assert operations["expect_value"]["n"] == data["writes"]
    if data.get("field") == "checkbox":
        assert operations["expect_checked"]["n"] == data["cases"] * ((end + 1) // 2)
        assert operations.get("expect_unchecked", {}).get("n", 0) == data["cases"] * (end // 2)
    assert operations["expect_text"]["n"] == data["writes"] + (
        0 if receipt_failed else data["cases"]
    )
    if delays:
        assert sum(len(g) for g in by_delay.values()) == data["writes"]
    return {
        "id": data["id"],
        **({"channel": data["channel"]} if "channel" in data else {}),
        "mode": data["mode"],
        "shared": data["shared"],
        "cases": data["cases"],
        "steps": data["steps"],
        "delay_ms": data["delay"],
        "stale_reads": data.get("stale_reads", 0),
        **(
            {"readiness": data["readiness"], "save_delays_ms": data["save_delays_ms"]}
            if "readiness" in data
            else {}
        ),
        **({"polling": report["polling"]} if "polling" in report else {}),
        "seconds": data["seconds"],
        "pytest": data["pytest"],
        "quality": data["quality"],
        "complete_changes": len(samples),
        "failed": len(failures),
        "failed_id": failures[0] if failures else None,
        "change_p50_ms": median(samples) if samples else None,
        "change_p95_ms": sorted(samples)[math.ceil(len(samples) * 0.95) - 1] if samples else None,
        **({"badge": badge} if badge else {}),
        **({"pending": True} if data.get("pending") else {}),
        **({"revision_check": data["revision_check"]} if data.get("revision_check") else {}),
        **({"attribute": True} if data.get("attribute") else {}),
        **({"field": data["field"]} if data.get("field") else {}),
        ("receipt_step_p50_ms_by_delay" if badge else "text_step_p50_ms_by_delay"): {
            str(k): round(median(v), 1) for k, v in sorted(by_delay.items())
        },
        "max_worker_ms": max(w["attempt_ms"] for w in report["workers"]),
        "browser_close_ms": lifecycle["browser.process_close"]["ms"],
        "operation_ms": {k: op["ms"] for k, op in operations.items() if op["ms"]},
        "api_ms": sum(op["ms"] for op in report["api"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    identities = {}
    for path in args.paths:
        data = json.loads((path / "result.json").read_text(encoding="utf-8"))
        key = f"{data['cases']}x{data['steps']}"
        if "channel" in data:
            key += "-channel"
        if "readiness" in data:
            key += "-timed"
        if data.get("badge"):
            key += "-" + data["badge"]
        if data.get("pending"):
            key += "-pending"
        if data.get("revision_check"):
            key += "-" + data["revision_check"]
        if data.get("attribute"):
            key += "-attribute"
        if data.get("field"):
            key += "-" + data["field"]
        identity = {k: data[k] for k in ("variants", "plan_sha256", "test_sha256")}
        assert identities.setdefault(key, identity) == identity
        row = summarize(path)
        rows.append(row)
        print(
            row["id"],
            row["seconds"],
            row["change_p50_ms"],
            row["change_p95_ms"],
            row["browser_close_ms"],
        )
    with args.out.open("x", encoding="utf-8") as f:
        json.dump({"identities": identities, "runs": rows}, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
