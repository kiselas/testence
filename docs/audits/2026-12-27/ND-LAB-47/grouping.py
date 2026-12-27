"""Paired cost of only the grouping pass on one identical event stream."""

import importlib.util
import json
import statistics
import sys
import timeit
from pathlib import Path

from cycle import VERSIONS

from testence.metrics import read_raw_run


def implementation(root, version):
    module = importlib.util.spec_from_file_location(
        "group_" + version, root / version / "src/testence/evidence/reconcile.py"
    )
    assert module is not None and module.loader is not None
    target = importlib.util.module_from_spec(module)
    module.loader.exec_module(target)
    return target.RequestOwners


def measure(root):
    version = VERSIONS[0]
    rows = read_raw_run(root / f"p0-{version}/runs/fresh-p0-{version}")
    assert not any(e["kind"] == "ledger.damage" for e in rows)
    implementations = [implementation(root, v) for v in VERSIONS]

    def project(kind):
        owner = kind().owner
        return [owner(e) for e in rows]

    before, after = map(project, implementations)
    assert all(a is b for a, b in zip(before, after, strict=True))
    samples = {v: [] for v in VERSIONS}
    for i in range(16):
        for j in (1, 0) if i % 2 else (0, 1):

            def visit(kind=implementations[j]):
                owner = kind().owner
                for event in rows:
                    owner(event)

            samples[VERSIONS[j]].append(timeit.timeit(visit, number=1000) * 1000)
    (root / "grouping.json").write_text(json.dumps(samples, indent=2))
    print("events", len(rows), "requests", sum(e["kind"] == "api.request" for e in rows))
    a, b = samples.values()
    print("pass us", statistics.median(a), statistics.median(b))
    delta = [y - x for x, y in zip(a, b, strict=True)]
    print("paired delta us", statistics.median(delta), "range", min(delta), max(delta))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    measure(Path(sys.argv[1]).resolve())
