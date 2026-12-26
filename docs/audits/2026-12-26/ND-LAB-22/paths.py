"""Compare caller attribution and complete fresh checks with the local baseline."""

import os
import sys
from pathlib import Path
from statistics import median, quantiles
from timeit import timeit
from types import SimpleNamespace

from testence import oracle
from testence.api import Response


def compare_paths(root, baseline):
    # All actual files and both directory aliases are below the worktree.
    names = ("actual/case.py", "linked/case.py", "away/case.py", "generated/case.py")
    wanted = ("actual/case.py", "actual/case.py", "case.py", "generated/case.py")
    project = root / "root"
    assert (project / "linked").resolve() == project / "actual"
    assert (project / "away").resolve() == root / "outside"
    assert (root / "alias").resolve() == project
    start = Path.cwd()
    checked = 0
    try:
        for work in (project, root / "alias", project):
            os.chdir(work)
            for name, expected in zip(names, wanted, strict=True):
                for location in (name, str(project / name), str(root / "alias" / name)):
                    ns = {}
                    exec(compile("def source(f):\n    return f(1)", location, "exec"), ns)
                    for mod in (baseline, oracle):
                        result = ns["source"](mod._source_location)
                        assert result == expected + ":2", (name, result, expected)
                    checked += 1
    finally:
        os.chdir(start)
    print("path pairs", checked)


def costs(baseline):
    lines = []

    def emit(kind, **fields):
        lines.append((kind, fields))

    writer = SimpleNamespace(emit=emit)
    reads = 0

    def read():
        nonlocal reads
        reads += 1
        return Response(200, [], '{"id":' + str(reads) + ',"unit":"box"}')

    def variant(mod, bound):
        expected = mod.ExpectedState.fields("unit", {"unit": "box"})
        bindings = dict(claim_id="unit", assertion_id="persisted") if bound else {}

        def check():
            lines.clear()
            before = reads
            observed = mod.verify_expected_state(
                writer, "case", "stored", read, expected, deadline_ms=0, **bindings
            )
            assert observed.attempts == 1 and observed.outcome == "passed"
            assert reads == before + 1 and observed.actual["id"] == reads
            assert lines[0][0] == "oracle" and lines[0][1]["ok"]
            assert len(lines) == 1 + bound
            if bound:
                assert lines[1][0] == "assertion" and lines[1][1]["outcome"] == "passed"
                assert lines[1][1]["source"] == source

        return check

    def locate(mod):
        return mod._source_location(1)

    index = Path(__file__).read_text(encoding="utf-8").splitlines()
    number = next(
        i
        for i, s in enumerate(index, 1)
        if s.strip().startswith("observed = mod.verify_expected_state")
    )
    source = f"{Path(__file__).resolve().relative_to(Path.cwd().resolve()).as_posix()}:{number}"
    assert locate(baseline) == locate(oracle)
    for name in ("source", "bound", "unbound"):
        funcs = [
            (lambda mod=mod: locate(mod)) if name == "source" else variant(mod, name == "bound")
            for mod in (baseline, oracle)
        ]
        times = [[], []]
        for i in range(-2, 20):
            for arm in (i % 2, 1 - i % 2):
                elapsed = timeit(funcs[arm], number=30) * 1e6 / 30
                if i >= 0:
                    times[arm].append(elapsed)
        a, b = times
        print(
            name,
            "p50/p95 us",
            [
                [round(t, 2) for t in (median(v), quantiles(v, n=20, method="inclusive")[-1])]
                for v in times
            ],
            "total %",
            round(100 * (sum(b) / sum(a) - 1), 2),
            "faster",
            sum(y < x for x, y in zip(a, b, strict=True)),
        )
    assert reads == 2 * 2 * 22 * 30
    print("changing reads", reads)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(root))
    import baseline

    compare_paths(root / "links", baseline)
    costs(baseline)
