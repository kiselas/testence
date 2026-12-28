"""Receipt parity and cost of browser GET counters on archived and synthetic traffic."""

import importlib.util
import json
import sys
from copy import deepcopy
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from testence import timing, timing_aggregate


def previous(folder, name):
    key = "testence._prior_" + name
    spec = importlib.util.spec_from_file_location(key, folder / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[key] = module
    spec.loader.exec_module(module)
    return module


def measure(label, loaders, source, details):
    durations = [[], []]
    for i in range(-1, 8):
        output = [None, None]
        for side in (i % 2, 1 - i % 2):
            data = deepcopy(source)
            start = perf_counter_ns()
            output[side] = loaders[side](data)
            duration = (perf_counter_ns() - start) / 1e6
            if i >= 0:
                durations[side].append(round(duration, 3))
        before, after = output
        total = after.pop("browser_reads")
        assert total["invalid"] == 0 and total["at_limit"] == 0
        parts = [r.pop("browser_reads") for r in after[details]]
        for k in ("gets", "groups", "additional_gets", "digests", "repeated_groups"):
            assert sum(r[k] for r in parts) == total[k]
        assert before == after
    print(
        label,
        total,
        "median",
        *[round(median(v), 2) for v in durations],
        "total delta pct",
        round(100 * (sum(durations[1]) / sum(durations[0]) - 1), 2),
    )
    print("ms", durations)


def run(folder, suite):
    sys.path.insert(0, str(Path.cwd()))
    from tests.test_timing_aggregate import parallel

    prior = previous(folder, "timing")
    old = previous(folder, "timing_aggregate")
    target = suite / "runs/s8295-chh-pairedcss"
    measure("module load", (prior.load, timing.load), target, "by_test")
    measure(
        "module aggregate", (old.load_aggregate, timing_aggregate.load_aggregate), target, "workers"
    )
    events = []
    for e in parallel():
        if e["kind"] == "test.waits":
            reads = [dict(method="GET", path=f"/synthetic/{i}", n=2 + i % 2) for i in range(12)]
            events.append({**e, "kind": "net", "reads": reads})
        events.append(e)
    snapshot = json.dumps(events, sort_keys=True)
    measure("1000 with net", (old.aggregate, timing_aggregate.aggregate), events, "workers")
    assert json.dumps(events, sort_keys=True) == snapshot


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    run(Path(sys.argv[1]), Path(sys.argv[2]))
