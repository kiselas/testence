"""Replay mutation selection on f610649, or enforce unambiguous binding with --strict."""

import argparse

from testence.api import Response
from testence.engine import NetRecord
from testence.oracle import (
    ExpectedState,
    OracleFailed,
    OracleInconclusive,
    RequestExpectation,
    save_and_verify_state,
)

ORIGIN = "https://app.example"
SAVE = '{"operationName":"Save"}'
OTHER = '{"operationName":"Preview"}'
RUN = '{"variables":{"correlation_id":"run-7"}}'
ELSEWHERE = '{"variables":{"correlation_id":"run-8"}}'
GRAPH = RequestExpectation("/graphql", "POST", origin=ORIGIN, graphql_operation="Save")
CORRELATED = RequestExpectation("/graphql", "POST", origin=ORIGIN, correlation_id="run-7")


def cases():
    # The last column identifies ambiguous inputs. The outcome is for f610649.
    yield "single", GRAPH, [SAVE], "passed", False
    yield "distinct", GRAPH, [OTHER, SAVE], "passed", False
    yield "repeated", GRAPH, [SAVE, SAVE], "failed", False
    yield "distinct-id", CORRELATED, [RUN, ELSEWHERE], "passed", False
    yield "repeated-id", CORRELATED, [RUN, RUN], "failed", False

    for name, request, valid, last, first in (
        (
            "operation",
            GRAPH,
            SAVE,
            '{"operationName":"Preview","operationName":"Save"}',
            '{"operationName":"Save","operationName":"Preview"}',
        ),
        (
            "correlation",
            CORRELATED,
            RUN,
            '{"variables":{"correlation_id":"run-8","correlation_id":"run-7"}}',
            '{"variables":{"correlation_id":"run-7","correlation_id":"run-8"}}',
        ),
    ):
        yield name + "-last", request, [last], "passed", True
        yield name + "-first", request, [first], "failed", True
        yield name + "-repeat-last", request, [valid, last], "failed", True
        yield name + "-repeat-first", request, [valid, first], "passed", True
        yield name + "-both-orders", request, [last, first], "passed", True


class Replay:
    """One simulated click emits all records after the mark. No browser or network."""

    def __init__(self, case, bodies):
        self.test_id = case
        self.engine = self.writer = self
        self.bodies = bodies
        self.records = []
        self.events = []
        self.clicks = self.reads = 0

    def net_mark(self):
        return len(self.records)

    def click(self, target, *, intent):
        assert target == "button" and intent == "save unit"
        self.clicks += 1
        for body in self.bodies:
            self.records.append(
                NetRecord(
                    "POST",
                    ORIGIN + "/graphql",
                    200,
                    0.0,
                    1.0,
                    request_body=body,
                    response_body='{"data":{"id":"unit-1"}}',
                )
            )

    def network_log(self):
        return self.records

    def wait_for_response(self, path, *, method, since, timeout_ms, predicate):
        assert (path, method, since) == ("/graphql", "POST", 0)
        return next((r for r in self.records[since:] if r.status and predicate(r)), None)

    def emit(self, kind, **event):
        self.events.append((kind, event))

    def read(self):
        self.reads += 1
        return Response(200, [], '{"id":"unit-1","unit":"box"}')

    def check(self, request):
        try:
            result = save_and_verify_state(
                self,
                "button",
                name="unit",
                request=request,
                read=self.read,
                expected=ExpectedState.fields("saved unit", {"unit": "box"}, entity_id="unit-1"),
                deadline_ms=0,
                claim_id="unit",
                assertion_id="persisted",
            )
        except OracleFailed:
            outcome = "failed"
        except OracleInconclusive:
            outcome = "inconclusive"
        else:
            assert result.outcome == "passed"
            outcome = "passed"

        assert self.clicks == 1 and len(self.records) == len(self.bodies)
        assert [kind for kind, _ in self.events] == ["oracle", "assertion"]
        oracle, assertion = [event for _, event in self.events]
        assert oracle["observation"]["attempts"] == self.reads
        assert oracle["ok"] == (outcome == "passed")
        assert oracle["observation"]["outcome"] == assertion["outcome"] == outcome
        assert assertion["claim_id"] == "unit" and assertion["assertion_id"] == "persisted"
        assert assertion["oracle_kind"] == "api"
        assert assertion["test"] == oracle["test"] == self.test_id
        return outcome


def main(strict):
    errors = []
    print("case requests clicks reads outcome")
    for name, request, bodies, baseline, ambiguous in cases():
        replay = Replay(name, bodies)
        outcome = replay.check(request)
        print(name, len(replay.records), replay.clicks, replay.reads, outcome)
        if strict and ambiguous:
            ok = outcome in ("failed", "inconclusive") and replay.reads == 0
        else:
            ok = outcome == baseline and replay.reads == int(baseline == "passed")
        if not ok:
            errors.append(name)
    if errors:
        raise SystemExit("Unexpected observations for " + ", ".join(errors))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true")
    main(parser.parse_args().strict)
