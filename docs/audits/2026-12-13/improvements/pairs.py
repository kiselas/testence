"""Paired timings for all ten healthy React tests, one new pytest process per arm."""

import json
import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path("bench/corpus").resolve()))
import run  # noqa: E402


def measure(port, root, i, arm):
    reuse = arm == "reuse"
    os.environ["PYTEST_ADDOPTS"] = "--testence-browser-reuse" if reuse else ""
    item = next(item for item in run.ITEMS if item.id == "healthy")
    start = time.perf_counter()
    result = run.run_item(item, port, root / arm, i, arm)
    ms = round(1000 * (time.perf_counter() - start), 1)
    events = list(run.load_run(root / arm / result["run"]))
    launches, closes = (
        sum(e.get("lifecycle_phase") == phase for e in events)
        for phase in ("browser.launch", "browser.process_close")
    )
    accepted = run.evaluate(item, result)["outcome_ok"] and launches == closes == (
        1 if reuse else 10
    )
    return dict(
        ms=ms,
        launches=launches,
        closes=closes,
        valid=accepted,
        run=result["run"],
        exit_code=result["exit_code"],
        failed=result["failed_claims"],
    )


def main(port, target, root):
    root = root.resolve()
    root.mkdir()
    run.SUT = target.resolve()
    server = run.start_target(port)
    if server is None:
        raise RuntimeError("port in use")
    try:
        pairs = []
        for i in range(1, 11):
            order = ("fresh", "reuse") if i % 2 else ("reuse", "fresh")
            pair = {arm: measure(port, root, i, arm) for arm in order}
            print(i, pair, flush=True)
            pairs.append(pair)
    finally:
        server.terminate()
        server.wait(timeout=10)
    p50 = {k: statistics.median(p[k]["ms"] for p in pairs) for k in ("fresh", "reuse")}
    report = dict(
        p50_ms=p50,
        saved_pct=round(100 * (1 - p50["reuse"] / p50["fresh"]), 1),
        faster=sum(p["fresh"]["ms"] > p["reuse"]["ms"] for p in pairs),
        valid=sum(r["valid"] for p in pairs for r in p.values()),
        pairs=pairs,
    )
    (root / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print({k: v for k, v in report.items() if k != "pairs"})
    return int(report["valid"] != 20 or report["saved_pct"] < 25)


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])))
