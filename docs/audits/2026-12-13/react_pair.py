"""Two archived source trees, a single local SUT, fresh processes in AB/BA pairs."""

import importlib.util
import json
import os
import sys
from pathlib import Path


def load(root):
    path = root / "bench" / "react_latency.py"
    spec = importlib.util.spec_from_file_location(root.name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    root = Path(sys.argv[1]).resolve()
    port = int(sys.argv[2])
    os.environ["TESTENCE_DEBUG_PORT"] = "0"
    drivers = {key: load(root / key) for key in ("old", "new")}
    a, b = drivers.values()
    if a.SPEC.read_bytes() != b.SPEC.read_bytes():
        raise ValueError("the timed scenarios differ")
    output = root / "paired"
    output.mkdir()
    target = b.start_target(port)
    if target is None:
        raise RuntimeError("port occupied")
    results = {"old": [], "new": []}
    try:
        for i in range(1, 11):
            for key in ("old", "new") if i % 2 else ("new", "old"):
                print(i, key, flush=True)
                results[key].append(drivers[key].run_once(port, i, output / key))
    finally:
        target.terminate()
        target.wait(timeout=10)
        (output / "samples.json").write_text(json.dumps(results), encoding="utf-8")
    budget = json.loads(b.DEFAULT_BUDGET.read_text(encoding="utf-8"))
    report = {}
    for key, samples in results.items():
        data = b.aggregate(samples)
        data["violations"] = b.evaluate_budget(data, budget)
        data["wall_ms"] = [round(x["fresh_process_ms"], 2) for x in samples]
        report[key] = data
    (output / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return int(any(r["violations"] for r in report.values()))


if __name__ == "__main__":
    sys.exit(main())
