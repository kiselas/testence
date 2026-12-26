"""Replay synthetic proof reads. Default checks 6ec31c5, --strict checks the fix."""

import argparse

from testence.api import Response
from testence.oracle import ExpectedState, observe_expected_state

# Raw input preserves member order and escaped spellings until the actual read.
# Keep the expected unit and minimum revision independent of the response.
CASES = (
    # name, HTTP 200 body, outcome on 6ec31c5, required outcome
    ("match", '{"unit":"box","revision":2}', "passed", "passed"),
    ("mismatch", '{"unit":"bag","revision":2}', "failed", "failed"),
    ("stale", '{"unit":"box","revision":1}', "failed", "failed"),
    (
        "scoped",
        r'{"\u0075nit":"box","revision":2e0,"rows":[{"unit":"bag"},{"unit":"box"}]}',
        "passed",
        "passed",
    ),
    (
        "quoted",
        '{"unit":"box","revision":2,"note":"NaN Infinity -Infinity 1e999"}',
        "passed",
        "passed",
    ),
    ("last-match", '{"unit":"bag","unit":"box","revision":2}', "passed", "inconclusive"),
    ("first-match", '{"unit":"box","unit":"bag","revision":2}', "failed", "inconclusive"),
    ("identical", '{"unit":"box","unit":"box","revision":2}', "passed", "inconclusive"),
    ("escaped", r'{"unit":"bag","\u0075nit":"box","revision":2}', "passed", "inconclusive"),
    ("nested", '{"unit":"box","revision":2,"rows":[{"id":1,"id":2}]}', "passed", "inconclusive"),
    ("nan", '{"unit":"box","revision":2,"qty":NaN}', "passed", "inconclusive"),
    ("infinity", '{"unit":"box","revision":Infinity}', "passed", "inconclusive"),
    ("negative", '{"unit":"box","revision":-Infinity}', "failed", "inconclusive"),
    ("overflow", '{"unit":"box","revision":1e999}', "passed", "inconclusive"),
)


def run(strict):
    expected = ExpectedState.fields("unit persisted", {"unit": "box"}, minimum_revision=2)
    errors = []
    for name, body, before, after in CASES:
        response = Response(200, [("Content-Type", "application/json")], body)
        result = observe_expected_state(lambda r=response: r, expected, deadline_ms=0)
        wanted = after if strict else before
        print(name, result.outcome, result.attempts)
        if result.outcome != wanted or result.attempts != 1:
            errors.append(name)
        elif wanted == "inconclusive" and result.actual is not None:
            errors.append(name)
    if errors:
        raise SystemExit("Unexpected observations for " + ", ".join(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true")
    run(parser.parse_args().strict)
