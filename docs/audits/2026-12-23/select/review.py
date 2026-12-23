"""Compare the ordered diagnostics and elapsed time on the same local ledger."""

import importlib.util
import json
import statistics
import subprocess
import tempfile
from pathlib import Path
from time import perf_counter

from testence import ui_policy
from testence.contracts import load_plan
from testence.evidence import read_serial_ledger
from testence.export import LoadedRun


def baseline():
    # Fixed local parent, never run code from the target application or ledger.
    root = Path(__file__).resolve().parents[4]
    data = subprocess.check_output(
        ["git", "-C", str(root), "show", "158483a:src/testence/ui_policy.py"]
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "baseline.py"
        path.write_bytes(data)
        spec = importlib.util.spec_from_file_location("testence.baseline", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod


def main():
    old = baseline()
    events = read_serial_ledger(Path("runs/nd058-476"))
    starts = [event for event in events if event["kind"] == "test.start"]
    digests = {event["plan_digest"] for event in starts}
    parsed = [load_plan(f) for f in sorted(Path(".local/oldspec-8d39669d").glob("*.md"))]
    plans = [plan for plan in parsed if plan.digest in digests]
    if len(starts) != 164 or len(plans) != len(digests) or {p.digest for p in plans} != digests:
        raise ValueError("Incomplete historical plan set")
    run = LoadedRun.from_events(events)
    expected = old.ui_plan_errors_batch(run, plans)
    samples = {"old": [], "new": []}
    pair = [("old", old), ("new", ui_policy)]
    for i in range(14):
        for label, module in pair if i % 2 else reversed(pair):
            start = perf_counter()
            result = module.ui_plan_errors_batch(run, plans)
            elapsed = (perf_counter() - start) * 1000
            if result != expected:
                raise ValueError("Changed historical diagnostics")
            if i >= 2:
                samples[label].append(round(elapsed, 3))
    print(
        json.dumps(
            {
                "tests": len(starts),
                "plans": len(plans),
                "diagnostics": sum(map(len, expected)),
                "ms": samples,
                "medians": {k: statistics.median(v) for k, v in samples.items()},
            }
        )
    )


if __name__ == "__main__":
    main()
