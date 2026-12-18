"""Synthetic cost of writing evidence across a long run, with fixed parallelism."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from urllib.parse import quote


def worker(source: Path, out: Path, worker_id: int, mode: str, cases: int, steps: int):
    sys.path.insert(0, str(source))
    from testence.evidence.writer import EvidenceWriter

    writer = EvidenceWriter(out, run_id="scale", project_id="scale", worker=f"gw{worker_id}")
    times = []
    for i in range(cases):
        started = time.perf_counter()
        test = f"test_scale.py::test_order[{worker_id}-{i}]"
        secret = f"SYNTH-{worker_id}-{i if mode == 'rotating' else 0:05}-&/值"
        if mode != "none":
            writer.remember_secret(secret)
        writer.bind_test(
            test,
            identity={
                "project_id": "scale",
                "case_id": f"order-{worker_id}-{i}",
                "variant_id": "default",
                "attempt_id": "attempt-1",
                "proof_id": f"proof-{worker_id}-{i}",
            },
            plan={"id": "orders", "digest": "sha256:" + "a" * 64},
            claims=["order.saved"],
            assertions=[
                {"id": "a.save", "claim_id": "order.saved", "oracle": "ui", "required": True}
            ],
            test_digest="sha256:" + "b" * 64,
            policy_digest="sha256:" + "c" * 64,
            plan_digest="sha256:" + "a" * 64,
        )
        writer.emit("test.start", test=test, nodeid=test)
        for k in range(steps):
            writer.emit(
                "step.start",
                test=test,
                step=f"s{k}",
                intent="Open the order",
                target="role='button' name='Open'",
            )
            writer.emit("step.end", test=test, step=f"s{k}", status="ok", duration_ms=42.5)
        if mode != "none":
            writer.emit("note", test=test, text=f"checked {quote(secret, safe='')} and {secret}")
        writer.emit("test.end", test=test, nodeid=test, status="passed", duration_ms=1000)
        writer.unbind_test(test)
        times.append(1000 * (time.perf_counter() - started))
    writer.close()
    return times


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("src"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=["none", "shared", "rotating"], required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--cases", type=int, default=1000)
    parser.add_argument("--steps", type=int, default=10)
    args = parser.parse_args()
    if args.workers < 1 or args.cases < args.workers or args.cases % args.workers or args.steps < 1:
        parser.error("Use positive counts and an equal number of cases per worker")
    out = args.out.resolve()
    out.mkdir(exist_ok=False, parents=True)
    count = args.cases // args.workers
    start = time.perf_counter()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [
            pool.submit(worker, args.source.resolve(), out, i, args.mode, count, args.steps)
            for i in range(args.workers)
        ]
        times = [job.result() for job in futures]
    elapsed = time.perf_counter() - start
    # Compare complete event payloads between revisions, ignoring wall clock timestamps.
    digest = hashlib.sha256()
    n = 0
    for ledger in sorted((out / "scale").glob("run-*.jsonl")):
        with ledger.open(encoding="utf-8") as lines:
            for line in lines:
                event = json.loads(line)
                event.pop("ts", None)
                if event["kind"] == "note":
                    assert event["text"] == "checked <redacted> and <redacted>"
                digest.update(json.dumps(event, sort_keys=True).encode() + b"\n")
                n += 1
    assert n == args.cases * (2 * args.steps + 2 + int(args.mode != "none"))
    size = max(1, count // 10)
    result = {
        "mode": args.mode,
        "cases": args.cases,
        "steps": args.steps,
        "workers": args.workers,
        "seconds": round(elapsed, 3),
        "first_decile_ms": round(
            statistics.median(t for series in times for t in series[:size]), 3
        ),
        "last_decile_ms": round(
            statistics.median(t for series in times for t in series[-size:]), 3
        ),
        "events": n,
        "sha256": digest.hexdigest(),
    }
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
