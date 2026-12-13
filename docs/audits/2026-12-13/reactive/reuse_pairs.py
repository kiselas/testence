"""Measure launch reuse while grading the same ten React claims in each fresh process."""

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from bench.corpus import run  # noqa: E402
from bench.realtime_latency import percentile  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sut", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    root = args.out.resolve()
    root.mkdir(exist_ok=False, parents=True)
    run.SUT = args.sut.resolve()
    server = run.start_target(args.port)
    if server is None:
        raise RuntimeError("expected private target server")
    rows = []
    report = {"ok": False, "rows": rows}
    variants = ["healthy"] * 10 + [
        "C-10-slow-responses",
        "D-40-first-interaction-swallowed",
        "D-13-view-does-not-catch-up",
        "D-15-placeholders-persist",
    ]
    try:
        for index, name in enumerate(variants, 1):
            item = next(i for i in run.ITEMS if i.id == name)
            for mode in ("fresh", "reuse") if index % 2 else ("reuse", "fresh"):
                os.environ["PYTEST_ADDOPTS"] = "--testence-browser-reuse" if mode == "reuse" else ""
                arm = root / mode
                start = time.perf_counter()
                result = run.run_item(item, args.port, arm, index, f"{time.time_ns()}-{mode}")
                elapsed = round((time.perf_counter() - start) * 1000, 1)
                checks = run.evaluate(item, result)
                events = list(run.load_run(arm / result["run"]))
                counts = Counter(e.get("lifecycle_phase") for e in events)

                # The worker owner has no test ID. Check each test separately,
                # including teardown, and report owner overhead independently.
                def contexts(phase):
                    return Counter(
                        e["test"]
                        for e in events
                        if e.get("test") and e.get("lifecycle_phase") == phase
                    )

                created, closed = contexts("context.create"), contexts("context.close")
                if created != closed or any(n != 1 for n in created.values()):
                    raise AssertionError("each case must create and close its own context")
                if (
                    counts["context.create"] != counts["context.close"]
                    or counts["browser.launch"] != counts["browser.process_close"]
                ):
                    raise AssertionError("unbalanced context or browser lifecycle")
                row = {
                    "run": result["run"],
                    "item": name,
                    "mode": mode,
                    "ms": elapsed,
                    "launches": counts["browser.launch"],
                    "contexts": created.total(),
                    "closed": closed.total(),
                    "owner_contexts": counts["context.create"] - created.total(),
                    "owner_context_ms": round(
                        sum(
                            e.get("duration_ms", 0)
                            for e in events
                            if not e.get("test")
                            and e.get("lifecycle_phase")
                            in ("context.create", "context.configure", "context.close")
                        ),
                        1,
                    ),
                    **checks,
                }
                rows.append(row)
                print(
                    name,
                    index,
                    mode,
                    elapsed,
                    checks["observed"],
                    row["launches"],
                    row["contexts"],
                    flush=True,
                )
                if (
                    not checks["outcome_ok"]
                    or not checks.get("right_reason", True)
                    or row["contexts"] != 10
                    or row["closed"] != 10
                    or row["launches"] != (1 if mode == "reuse" else 10)
                ):
                    raise AssertionError(row)
                (root / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            if rows[-1]["failed_claims"] != rows[-2]["failed_claims"]:
                raise AssertionError("different claim sets")
        ms = {
            mode: [row["ms"] for row in rows if row["mode"] == mode and row["item"] == "healthy"]
            for mode in ("fresh", "reuse")
        }
        report["summary"] = {
            mode: {"p50_ms": percentile(v, 0.5), "p95_ms": percentile(v, 0.95)}
            for mode, v in ms.items()
        }
        gains = [1 - b / a for a, b in zip(ms["fresh"], ms["reuse"], strict=True)]
        report.update(
            ok=True,
            paired_saving_pct=round(100 * statistics.median(gains), 2),
            wins=sum(v > 0 for v in gains),
        )
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
        (root / "result.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
