"""Time the persistence check on identical positive evidence and test damaged identities."""

import importlib.util
import statistics
import sys
import timeit
from copy import deepcopy
from pathlib import Path

from pairs import BASE, NEW

from testence import persistence
from testence.assurance import ui_steps
from testence.metrics import load_run


def module(root, version):
    name = "testence._audit_" + version
    spec = importlib.util.spec_from_file_location(
        name, root / version / "src/testence/persistence.py"
    )
    assert spec and spec.loader
    target = importlib.util.module_from_spec(spec)
    sys.modules[name] = target
    spec.loader.exec_module(target)
    return target


def inputs(events):
    (start,) = (e for e in events if e["kind"] == "test.start")
    rules = {a["id"]: a["persistence"] for a in start["assertions"] if "persistence" in a}
    assert list(rules) == ["a.stored"]
    return events, rules, ui_steps(events)


def bench(root, archive):
    old = module(root, BASE)
    current = module(root, NEW)
    assert Path(current.__file__).read_bytes().replace(b"\r\n", b"\n") == Path(
        persistence.__file__
    ).read_bytes().replace(b"\r\n", b"\n")
    all_events = load_run(archive)
    starts = [e for e in all_events if e["kind"] == "test.start"]
    batch = [inputs([e for e in all_events if e.get("proof_id") == s["proof_id"]]) for s in starts]
    assert len(batch) == 4
    cases = 0
    for args in batch:
        assert old.persistence_errors(*args) == persistence.persistence_errors(*args) == {}
        for pos, event in enumerate(args[0]):
            if event["kind"] not in (
                "test.start",
                "step.start",
                "step.end",
                "persistence.write",
                "api.request",
                "oracle",
                "assertion",
            ):
                continue
            for key in old._IDENTITY:
                for value in (None, False, [], "mismatched"):
                    modified = deepcopy(args[0])
                    if value is None:
                        del modified[pos][key]
                    else:
                        modified[pos][key] = value
                    check = inputs(modified)
                    assert old.persistence_errors(*check) == persistence.persistence_errors(*check)
                    cases += 1
    print("identity equivalence", cases, "events", sum(len(rows) for rows, _, _ in batch))
    repetitions = 500
    samples = {"base": [], "candidate": []}

    def inspect(fn):
        for args in batch:
            fn(*args)

    for i in range(12):
        order = [("base", old.persistence_errors), ("candidate", persistence.persistence_errors)]
        for label, fn in order[:: (-1 if i % 2 else 1)]:
            elapsed = timeit.timeit(lambda: inspect(fn), number=repetitions)
            samples[label].append(elapsed * 1e6 / (repetitions * len(batch)))
    for label, group in samples.items():
        print(label, "microseconds per attempt", statistics.median(group), group)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    bench(*map(Path, sys.argv[1:]))
