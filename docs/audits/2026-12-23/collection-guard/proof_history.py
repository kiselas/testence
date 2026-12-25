"""Compare old/new run projections without exposing test names or evidence."""

import argparse
from collections import Counter
from pathlib import Path

from proof_cost import build, version

from testence.evidence.reader import read_run_ledgers
from testence.export import LoadedRun
from testence.identity import adapt_event


def check(previous, events, path):
    before = build(previous, events, path)
    after = LoadedRun.from_events(events, path)
    assert before == after and before.events == after.events
    assert before.tests == after.tests and before.tests and not after.integrity_errors
    print(
        "equal",
        path.name,
        len(events),
        len(after.tests),
        after.run_status,
        sorted(Counter(t.assurance for t in after.tests).items()),
        flush=True,
    )
    return after


def main(baseline, roots):
    previous = version(baseline)
    old = [
        adapt_event(
            dict(
                v="testence/1",
                run="legacy",
                worker="controller",
                seq=i,
                kind=kind,
                **({"test": "synthetic"} if kind.startswith("test.") else {}),
                **({"status": "passed"} if kind == "test.end" else {}),
                **({"run_status": "passed"} if kind == "run.end" else {}),
            )
        )
        for i, kind in enumerate(("run.start", "test.start", "test.end", "run.end"), 1)
    ]
    assert check(previous, old, Path("legacy")).tests[0].assurance == "unverified"
    for path in roots:
        check(previous, read_run_ledgers(path), path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("roots", nargs="+", type=Path)
    args = parser.parse_args()
    main(args.baseline, args.roots)
