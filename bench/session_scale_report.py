"""Compare completed session_scale.py pairs, checking every binding before timing."""

import argparse
import hashlib
import json
import math
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def inspect_run(root, n, *, reuse=True, channel=None):
    result = json.loads((root / "result.json").read_text(encoding="utf-8"))
    assert result.get("channel") == channel, "use --compare-channel for channel runs"
    report = result["timing"]
    assert result["pytest"] == result["ci"] == 0
    assert result["variants"] == result["verified"] == report["attempts"] == n
    assert result["counts"] == {
        "POST /login": n,
        "GET /state": 3 * n,
        "GET /form": n,
        "POST /save": n,
        "DELETE /state": n,
    }
    workers = report["workers"]
    assert not report["issues"] and len(workers) == 4
    assert not any(w["repeated_attempts"] for w in workers)
    starts = {op["name"]: op["n"] for op in report["lifecycle"]}
    assert starts["browser.launch"] == starts["driver.start"] == (4 if reuse else n)
    assert starts["context.close"] == starts["page.create"] == (4 + n if reuse else n)
    assert starts.get("context.fresh", 0) == (n if reuse else 0)
    orders = {digest(str(i)): f"order-{i}" for i in range(n)}
    variants = {}
    seen = Counter()
    revisions = set()
    starts_ms = {}
    pages = {}
    durations = {}
    for path in (root / "runs" / result["run_id"]).glob("run-*.jsonl"):
        with path.open(encoding="utf-8") as ledger:
            for line in ledger:
                if not any(
                    token in line
                    for token in ('"assertion"', '"test.start"', '"test.end"', '"page.create"')
                ):
                    continue
                e = json.loads(line)
                if e["kind"] == "test.end":
                    assert e["status"] == "passed" and e["variant_id"] not in durations
                    durations[e["variant_id"]] = e["duration_ms"]
                if e["kind"] == "test.start":
                    assert e["variant_id"] not in starts_ms
                    starts_ms[e["variant_id"]] = round(
                        datetime.fromisoformat(e["ts"]).timestamp() * 1000
                    )
                if e.get("test") and e.get("lifecycle_phase") == "page.create":
                    assert e["variant_id"] not in pages
                    pages[e["variant_id"]] = e["duration_ms"]
                if e["kind"] != "assertion":
                    continue
                number = e["parameters"]["number"]
                order = orders[number]
                assert e["case_id"] == "save" and e["outcome"] == "passed"
                assert variants.setdefault(number, e["variant_id"]) == e["variant_id"]
                revisions.add((e["plan_digest"], e["test_digest"], e["policy_digest"]))
                if e["oracle_kind"] == "ui":
                    assert e["expected"] == {
                        "target": "testid='message'",
                        "text": "Saved",
                        "exact": True,
                    }
                    assert e["actual"] == {"target": "testid='message'", "matched": True}
                else:
                    assert e["expected"]["fields"] == e["actual"] == {"order": order}
                seen[number, e["oracle_kind"], e["claim_id"], e["assertion_id"]] += 1
    assert seen == Counter(
        (number, oracle, claim, "a." + claim)
        for number in orders
        for oracle, claim in (("ui", "visible"), ("api", "stored"))
    )
    assert len(set(variants.values())) == n and len(revisions) == 1
    assert set(variants.values()) == starts_ms.keys() == pages.keys() == durations.keys()
    # Approximate density of test starts, not exact overlap of nested page calls.
    times = sorted(starts_ms.values())
    groups = [[] for _ in workers]
    for variant, t in starts_ms.items():
        others = bisect_right(times, t + 100) - bisect_left(times, t - 100) - 1
        groups[others].append(pages[variant])
    assert digest(json.dumps(sorted(variants.values()))) == result["variant_sha256"]
    identity = {
        "bindings_sha256": digest(json.dumps(sorted(variants.items()))),
        "revisions": list(revisions.pop()),
        "counts": result["counts"],
        "assertions": sum(seen.values()),
        "verified_variants": n,
    }

    def ms(key):
        return [w[key] for w in workers]

    row = {
        "id": result["run_id"],
        "pytest_seconds": result["seconds"],
        "controller_ms": report["wall_ms"],
        "worker_attempts": ms("attempts"),
        "worker_first_ms": ms("first_decile_p50_ms"),
        "worker_last_ms": ms("last_decile_p50_ms"),
        "worker_p95_ms": ms("p95_ms"),
        "worker_total_ms": ms("attempt_ms"),
        "finish_gap_ms": max(ms("finished_before_last_ms")),
        "nearby_starts": [
            {"others": i, "n": len(g), "page_p50_ms": round(median(g), 1) if g else None}
            for i, g in enumerate(groups)
        ],
        "phases_ms": report["phases_ms"],
        "outside_attempt_ms": report["outside_attempt_ms"],
        "attempt_overhead_ms": report["attempt_overhead_ms"],
        "operations_ms": {op["name"]: op["ms"] for op in report["operations"]},
        "lifecycle_ms": {
            op["name"]: op["ms"]
            for op in report["lifecycle"]
            if op["name"]
            in (
                "page.create",
                "context.fresh",
                "auth",
                "context.close",
                "driver.start",
                "driver.stop",
                "browser.launch",
                "browser.process_close",
            )
        },
    }
    if channel:
        p95 = math.ceil(n * 0.95) - 1
        row.update(
            channel=channel,
            page_p50_ms=median(pages.values()),
            page_p95_ms=sorted(pages.values())[p95],
            page_total_ms=round(sum(pages.values()), 1),
            attempt_p95_ms=sorted(durations.values())[p95],
        )
    return identity, row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--pairs", type=int, default=3)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--compare-reuse", action="store_true", help="compare fresh and reused browsers on 40 cases"
    )
    mode.add_argument(
        "--compare-offset", action="store_true", help="compare initial worker offsets on 120 cases"
    )
    mode.add_argument(
        "--compare-channel",
        type=int,
        choices=(120, 1000),
        help="compare Chromium and Headless Shell",
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    pairs = []
    identity = None
    before, after = ("fresh", "reuse") if args.compare_reuse else ("base", "opt")
    cases = 40 if args.compare_reuse else 1000
    if args.compare_offset:
        before, after, cases = "together", "offset", 120
    channels = {}
    if args.compare_channel:
        before, after, cases = "full", "shell", args.compare_channel
        channels = {"full": "chromium", "shell": "chromium-headless-shell"}
    for i in range(1, args.pairs + 1):
        pair = {}
        for arm in (before, after):
            fingerprint, row = inspect_run(
                args.root / f"ui-{arm}-{i}", cases, reuse=arm != "fresh", channel=channels.get(arm)
            )
            if identity is None:
                identity = fingerprint
            assert fingerprint == identity
            pair[arm] = row
        pair["saving_pct"] = round(
            100 * (1 - pair[after]["pytest_seconds"] / pair[before]["pytest_seconds"]), 2
        )
        pairs.append(pair)
    data = {
        "per_run": identity,
        "pairs": pairs,
        "median_saving_pct": median(p["saving_pct"] for p in pairs),
    }
    with args.out.open("x", encoding="utf-8") as file:
        json.dump(data, file, indent=2)
        file.write("\n")


if __name__ == "__main__":
    main()
