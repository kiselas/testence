"""Interleave real saves of both sizes. Record only validated diagnostic command IDs."""

import json
import sys
from bisect import bisect_left
from functools import partial
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-38"))
from submit import OBSERVE, cycle, measure, witness  # noqa: E402

browser = witness.controls.checks.browser
phases = witness.phases


def schedule(pattern, reverse):
    assert pattern in ("alternate", "blocks", "shifted") and reverse in (0, 1)
    warmup = (2, 100, 2, 100)
    width = 1 if pattern == "alternate" else 4
    offset = int(pattern == "shifted")
    main = tuple((2, 100)[((i + offset) // width) % 2] for i in range(40))
    return tuple(102 - n if reverse else n for n in warmup + main + warmup)


def require(params, expression):
    assert params == {"expression": expression, "arg": {"value": {"v": "null"}, "handles": []}}


def inspect(path, raw):
    py = phases.read(path / "python.json")
    starts = [r[2] for r in py["calls"]]
    result = []
    tests = 0
    for end in py["steps"][69::70]:
        assert end[1:3] == ["s35", "step.end"]
        i = bisect_left(starts, end[4])
        keys = []
        for (rid, method, *_), expr in zip(
            py["calls"][i : i + 2], ("window.audit", OBSERVE), strict=True
        ):
            assert method == "evaluateExpression"
            params = raw[rid]
            require(params, expr)
            if not result:
                for changed in (
                    dict(params, expression="() => fetch('/synthetic')"),
                    dict(params, expression="window.audit" if expr == OBSERVE else OBSERVE),
                    dict(params, arg={"value": {"s": "old"}, "handles": []}),
                    dict(params, trial=True),
                ):
                    try:
                        require(changed, expr)
                    except AssertionError:
                        tests += 1
                    else:
                        raise AssertionError("accepted changed diagnostic")
            keys.append(rid)
        result.append([end[0], keys])
    assert len(result) == 48 and tests == 8
    print("diagnostics", len(result) * 2, "rejected", tests)
    with (path / "diagnostics.json").open("x", encoding="utf-8") as file:
        json.dump(result, file)


def run(root, pattern, reverse, *, document=None):
    directory = root / pattern
    mode = "html" if document is not None else "base"
    target = directory / mode / f"aa100-{reverse}Wire"
    sizes = (100,) * 48 if document is not None else schedule(pattern, reverse)
    original = cycle.run
    review = browser.review.review
    base_inspect = witness.inspect
    timers = []

    def observed(context, direction, i, arm, fault):
        chosen = (*context[:-1], sizes[len(timers)])
        result = original(chosen, direction, i, arm, fault)
        timing = context[0].native_page().evaluate(OBSERVE)
        assert timing["name"] == result["case"]
        timers.append(timing)
        return result

    def audit(path, raw, mode, rev):
        base_inspect(path, raw, mode, rev)
        inspect(path, raw)

    with (
        patch.object(cycle, "run", observed),
        patch.object(browser.review, "review", partial(review, sizes=sizes)),
        patch.object(witness, "inspect", audit),
    ):
        measure(directory, mode, 100, reverse, document)
    assert len(timers) == 48
    with (target / "timer.json").open("x", encoding="utf-8") as file:
        json.dump(timers, file)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root, pattern, reverse = sys.argv[1:]
    run(Path(root).resolve(), pattern, int(reverse))
