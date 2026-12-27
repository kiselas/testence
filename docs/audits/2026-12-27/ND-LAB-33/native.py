"""Check unmodified engine stacks and validated fingerprints in each complete save."""

import json
import runpy
import sys
from bisect import bisect_left
from pathlib import Path
from statistics import median
from unittest.mock import patch

from pairs import HERE, capture, checks
from stack_cost import observe, phases


def native(root, label):
    table = checks.browser.rules._ORDINARY_FIELDS
    with (
        patch.object(checks.browser, "prepare", return_value=(table, table)),
        observe() as spans,
    ):
        capture.capture(root, label, 2, False, True)
    with (root / label / "spans.json").open("x", encoding="utf-8") as file:
        json.dump(spans, file)
    checks.receipts.challenge(root / label)


def validate(root, path):
    compare = runpy.run_path(str(HERE.parent / "ND-LAB-32/summarize.py"))
    proof = None
    for name in ("saveAB0Wire", "saveAB1Wire", "saveAA0Wire", "saveAA1Wire", "stackWire"):
        other, _ = compare["read"](root / name, 2, int(name.endswith("1Wire")))
        if proof is not None:
            assert proof == other
        proof = other
    log = phases.lines(path / "source/run.jsonl")
    cycles = phases.lines(path / "cycles.jsonl")
    checks.cycle.verify(path, cycles)
    checks.browser.review.check_content(cycles, log)
    checks.receipts.inspect_receipts(cycles, log)
    checks.challenge_last(path, cycles, log, 30)
    for event, expected in zip(log, proof, strict=True):
        assert {k: event[k] for k in compare["KEYS"] if k in event} == {
            k: expected[k] for k in compare["KEYS"] if k in expected
        }
        for key in ("target", "actual"):
            if key in expected:
                assert event[key] == expected[key]
    print("equal proof fields", len(log), sum(e["kind"] == "assertion" for e in log))
    return {c["case"] for c in cycles if c["i"] >= 0 and c["fault"] == "ok"}


def report(root, path):
    measured = validate(root, path)
    phases.controls(path)
    steps = phases.analyze(path)
    spans = sorted(phases.read(path / "spans.json"), key=lambda s: s[1])
    starts = [s[1] for s in spans]
    py = phases.read(path / "python.json")
    index = {(case, step, kind): (lo, hi) for case, step, kind, lo, hi in py["steps"]}
    by_id = {key: i for i, (key, *_) in enumerate(py["calls"])}
    blocks = {}
    seen = 0
    for step in steps:
        case, name = step["case"], step["step"]
        if not 4 <= int(name[1:]) <= 33:
            continue
        seen += 1
        begin = index[case, name, "step.start"][1]
        end = index[case, name, "step.end"][0]
        i = by_id[step["first"]]
        commands = py["calls"][i : i + step["calls"]]
        assert len(commands) >= 2 and [cmd[1] for cmd in commands] == ["waitForSelector"] * (
            len(commands) - 1
        ) + ["evaluateExpression"]
        prev = begin
        for _, method, s, _, t in commands:
            selected = spans[bisect_left(starts, prev) : bisect_left(starts, s)]
            prev = t
            part = {
                key: [(a, b) for k, a, b in selected if k == key]
                for key in (
                    "_capture_stack_trace",
                    "extract_stack",
                    "checkcache",
                    "_attach_api_call_information",
                )
            }
            ((x, y),) = part["extract_stack"]
            ((u, v),) = part["_capture_stack_trace"]
            ((m, n),) = part["_attach_api_call_information"]
            lookups = part["checkcache"]
            assert begin <= u <= v <= x <= y <= m <= n <= s <= t <= end
            assert all(x <= a <= b <= y for a, b in lookups)
            if case in measured:
                row = blocks.setdefault((case, method), dict(count=0, stack=0, lookups=0, lookup=0))
                row["count"] += 1
                row["stack"] += v - u + y - x + n - m
                row["lookups"] += len(lookups)
                row["lookup"] += sum(b - a for a, b in lookups)
    assert seen == 48 * 30 and len(blocks) == 80
    for op in ("waitForSelector", "evaluateExpression"):
        for field in ("count", "stack", "lookups", "lookup"):
            vals = [r[field] for (_, method), r in blocks.items() if op == method]
            print(op, field, len(vals), round(median(vals), 3), round(sum(vals), 3))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    label = "nativeWire"
    if sys.argv[2:] == ["--capture"]:
        native(root, label)
    report(root, root / label)
