"""Interleave baseline and candidate classifiers on identical valid synthetic evidence."""

import json
import sys
from pathlib import Path
from statistics import median
from timeit import timeit

from binding_probe import ORIGIN, Replay

from testence import oracle
from testence.engine import NetRecord

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
import baseline  # noqa: E402


def measure(n, name, **criteria):
    body = json.dumps(
        dict(
            operationName="Save", correlation_id="run-7", units={f"unit{i}": "шт" for i in range(n)}
        )
    )
    record = NetRecord("POST", ORIGIN + "/graphql", 200, 0, 1, body, '{"data":{"id":"unit-1"}}')
    methods = []

    def prepare(mod):
        request = mod.RequestExpectation("/graphql", "POST", **criteria)
        expected = mod.ExpectedState.fields("saved", {"unit": "box"}, entity_id="unit-1")

        def check():
            assert request.matches(record)

        def cycle():
            replay = Replay("cost", [body])
            observed = mod.save_and_verify_state(
                replay,
                "button",
                name="unit",
                request=request,
                read=replay.read,
                expected=expected,
                deadline_ms=0,
                claim_id="unit",
                assertion_id="persisted",
            )
            assert replay.clicks == replay.reads == len(replay.records) == 1
            assert observed.outcome == "passed" and len(replay.events) == 2
            assert replay.events[1][1]["outcome"] == "passed"

        return check, cycle

    for mod in (baseline, oracle):
        methods.append(prepare(mod))
    for phase, repeats in enumerate((100, 8)):
        times = [[], []]
        for i in range(-2, 20):
            for arm in (i % 2, 1 - i % 2):
                result = timeit(methods[arm][phase], number=repeats) * 1e6 / repeats
                if i >= 0:
                    times[arm].append(result)
        print(
            n,
            name,
            ("match", "save")[phase],
            *[round(median(t), 3) for t in times],
            "delta",
            round(median(b - a for a, b in zip(*times, strict=True)), 3),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for n in (2, 100):
        measure(n, "route")
        measure(n, "graphql", graphql_operation="Save")
        measure(n, "id", correlation_id="run-7")
