"""Exercise grouped comparisons without a browser. No pytest assurance is claimed."""

import json
import tempfile
from contextlib import nullcontext
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from testence.dsl.steps import Actions, StepFailed
from testence.evidence import EvidenceWriter


def measure(*, steps, count, faults=(), interrupt=None):
    with tempfile.TemporaryDirectory() as output:
        root = Path(output)
        stopped = False
        start = perf_counter_ns()
        with EvidenceWriter(root, worker="") as writer:
            ex = Actions(object(), writer, "synthetic")
            try:
                with ex.soft("independent measurements"):
                    for i in range(count):
                        if i == interrupt:
                            raise RuntimeError("collection failed")
                        key = f"layout.{i}"
                        actual = {"width": 32 if i in faults else 44}
                        with ex.step(key, check=True) if steps else nullcontext():
                            ex.verify(
                                key,
                                {"width": 44},
                                actual,
                                oracle_kind="custom",
                                claim_id="layout",
                                assertion_id=key,
                            )
            except StepFailed as exc:
                stopped = True
                if interrupt is not None:
                    assert "collection failed" in str(exc)
        ms = (perf_counter_ns() - start) / 1e6
        journal = writer.path
        events = [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines()]
        results = [e for e in events if e["kind"] == "assertion"]
        assert stopped == bool(faults or interrupt is not None)
        reached = (
            interrupt
            if interrupt is not None
            else (min(faults) + 1 if faults and not steps else count)
        )
        assert [e["assertion_id"] for e in results] == [f"layout.{i}" for i in range(reached)]
        assert all(e["claim_id"] == "layout" and e["oracle_kind"] == "custom" for e in results)
        assert [e["outcome"] for e in results] == [
            "failed" if i in faults else "passed" for i in range(reached)
        ]
        assert sum(e.get("soft") is True for e in events if e["kind"] == "step.end") == (
            len(faults) if steps else 0
        )
        return round(ms, 2), journal.stat().st_size, len(results), len(events)


def main():
    for steps in (False, True):
        print("explicit", steps, "faults 0 and 4", measure(steps=steps, count=7, faults=(0, 4)))
        print("explicit", steps, "interrupt 2", measure(steps=steps, count=7, interrupt=2))
        measure(steps=steps, count=100)
    series = [[], []]
    for i in range(6):
        for j in (0, 1) if i % 2 == 0 else (1, 0):
            sample = measure(steps=bool(j), count=1000)
            series[j].append(sample[0])
            if i == 0:
                print("explicit", bool(j), "bytes assertions events", sample[1:])
    for values in series:
        print(values, "median ms", median(values))


if __name__ == "__main__":
    main()
