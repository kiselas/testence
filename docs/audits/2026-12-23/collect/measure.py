"""Paired timings with a real writer, independent of browser and network."""

import json
import tempfile
from contextlib import nullcontext
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from testence.contracts import PlanSpec
from testence.dsl.steps import Actions, SoftAssertionsFailed, StepFailed
from testence.evidence import EvidenceWriter

COUNT = 20
PLAN = PlanSpec.from_dict(
    {
        "schema": "testence/planspec/2",
        "project_id": "audit",
        "id": "layout",
        "title": "Review measurements",
        "scenarios": [dict(id="one", title="Review", claims=["layout"])],
        "claims": [dict(id="layout", statement="Dimensions", oracles=["custom"])],
        "assertions": [
            dict(id=f"size.{i}", claim_id="layout", oracle="custom", expected="44")
            for i in range(COUNT)
        ],
    }
)


def measure(collect, faults, groups):
    with tempfile.TemporaryDirectory() as output:
        start = perf_counter_ns()
        with EvidenceWriter(Path(output), worker="") as writer:
            for n in range(groups):
                ex = Actions(object(), writer, f"case-{n}", plan=PLAN)
                try:
                    with ex.soft("Independent measurements"):
                        for i in range(COUNT):
                            key = f"size.{i}"
                            actual = {"width": 42 if i in faults else 44}
                            with nullcontext() if collect else ex.step(key, check=True):
                                ex.verify(
                                    key,
                                    {"width": 44},
                                    actual,
                                    oracle_kind="custom",
                                    assertion_id=key,
                                    claim_id="layout",
                                    collect=collect,
                                )
                except StepFailed as exc:
                    if not faults or not isinstance(exc.cause, SoftAssertionsFailed):
                        raise
                    if [f.intent for f in exc.cause.failures] != [f"size.{i}" for i in faults]:
                        raise ValueError("lost failures")
                else:
                    if faults:
                        raise ValueError("unexpected pass")
        ms = (perf_counter_ns() - start) / 1e6
        events = [json.loads(line) for line in writer.path.read_text(encoding="utf-8").splitlines()]
        results = [
            (
                e["test"],
                e["assertion_id"],
                e["claim_id"],
                e["oracle_kind"],
                e["outcome"],
                e["expected"],
                e["actual"],
                e["source"],
            )
            for e in events
            if e["kind"] == "assertion"
        ]
        if len(results) != groups * COUNT or any("measure.py:" not in r[-1] for r in results):
            raise ValueError("incomplete")
        for j, row in enumerate(results):
            n, i = divmod(j, COUNT)
            if row[:-1] != (
                f"case-{n}",
                f"size.{i}",
                "layout",
                "custom",
                "failed" if i in faults else "passed",
                {"width": 44},
                {"width": 42 if i in faults else 44},
            ):
                raise ValueError("misbound")
        return [round(ms, 3), writer.path.stat().st_size, len(events)], results


def main():
    report = {}
    for faults in ((), (0, 14)):
        pairs = []
        for i in range(9):
            arms = {
                collect: measure(collect, faults, 50 if i else 3)
                for collect in ((True, False) if i % 2 == 0 else (False, True))
            }
            if arms[False][1] != arms[True][1]:
                raise ValueError("different results")
            if i:
                pairs.append([arms[k][0] for k in (False, True)])
        ms = [median(row[k][0] for row in pairs) for k in (0, 1)]
        report["failed" if faults else "passed"] = {
            "pairs_ms_bytes_events": pairs,
            "medians_ms": ms,
            "saving_pct": round(100 * (1 - ms[1] / ms[0]), 2),
        }
    print(json.dumps(report))


if __name__ == "__main__":
    main()
