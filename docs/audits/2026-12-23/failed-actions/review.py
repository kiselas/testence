"""Compare today's public UI diagnostics with the parent on the same ledger."""

import importlib.util
import json
import statistics
import subprocess
import tempfile
from pathlib import Path
from time import perf_counter

from testence import ui_policy
from testence.contracts import load_plan
from testence.evidence import read_serial_ledger
from testence.export import LoadedRun

CASE = "training-admin.ru.core-342"
EXPECTED = {
    37: ("click", ["form"]),
    97: ("click", ["app.result"]),
    104: ("select", ["max.available", "profile", "telegram.available"]),
    115: ("click", ["telegram.result"]),
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def parent():
    repo = Path(__file__).resolve().parents[4]
    data = subprocess.check_output(
        ["git", "-C", str(repo), "show", "3c5b11d:src/testence/ui_policy.py"]
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "parent.py"
        path.write_bytes(data)
        spec = importlib.util.spec_from_file_location("testence.parent", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


def delivery(old, number):
    source = read_serial_ledger(Path(f"runs/nd058-{number}"))
    plan = load_plan(Path("specs/academy-notifications.md"))
    run = LoadedRun.from_events(source)
    base = old.ui_plan_errors(run, plan)
    check(ui_policy.ui_plan_errors(run, plan) == base, "baseline changed")
    check(
        any(f"{CASE}.telegram.result: missing approved ui proof" in x for x in base),
        "expected failed delivery",
    )
    positions = {e["seq"]: i for i, e in enumerate(source)}
    counts = [0, 0]
    for seq, (method, keys) in EXPECTED.items():
        a = positions[seq]
        start = source[a]
        check(
            start["kind"] == "step.start" and start["operation"]["method"] == method,
            "changed action order",
        )
        (b,) = [
            i
            for i, event in enumerate(source)
            if event["kind"] == "step.end"
            and event["proof_id"] == start["proof_id"]
            and event["step"] == start["step"]
        ]
        for delta, edges in (
            ({"dispatch": "not_called"}, (b,)),
            ({"browser_context": "different"}, (a, b)),
            ({"producer": "synthetic"}, (a, b)),
        ):
            changed = source.copy()
            for edge in edges:
                row = source[edge]
                changed[edge] = {**row, "operation": {**row["operation"], **delta}}
            trial = LoadedRun.from_events(changed)
            for i, module in enumerate((old, ui_policy)):
                messages = module.ui_plan_errors(trial, plan)
                extra = [m for m in messages if m not in base]
                check([m for m in messages if m in base] == base, "lost or reordered initial error")
                if extra:
                    check(
                        len(extra) == len(keys)
                        and all(
                            any(
                                f"{CASE}.{field}: missing ordered UI action {method}" in text
                                for text in extra
                            )
                            for field in keys
                        ),
                        "unexpected extra error",
                    )
                    counts[i] += 1
    print(json.dumps({"run": number, "before_after": counts, "base": len(base)}), flush=True)
    return counts


def measure(old):
    events = read_serial_ledger(Path("runs/nd058-476"))
    run = LoadedRun.from_events(events)
    digests = {e["plan_digest"] for e in events if e["kind"] == "test.start"}
    plans = [
        p
        for f in sorted(Path(".local/oldspec-8d39669d").glob("*.md"))
        if (p := load_plan(f)).digest in digests
    ]
    check(len(run.tests) == 164 and len(plans) == len(digests) == 95, "historical set changed")
    expected = old.ui_plan_errors_batch(run, plans)
    pair = [old, ui_policy]
    samples = [[], []]
    for i in range(18):
        for j in (0, 1) if i % 2 else (1, 0):
            start = perf_counter()
            result = pair[j].ui_plan_errors_batch(run, plans)
            elapsed = (perf_counter() - start) * 1000
            if result != expected:
                print(
                    json.dumps(
                        {
                            "changed": [
                                p.id
                                for p, a, b in zip(plans, expected, result, strict=True)
                                if a != b
                            ]
                        }
                    )
                )
                raise ValueError("changed historical diagnostics")
            if i >= 2:
                samples[j].append(round(elapsed, 3))
    print(
        json.dumps(
            {
                "ms": samples,
                "median": [statistics.median(s) for s in samples],
                "messages": sum(map(len, expected)),
            }
        )
    )


if __name__ == "__main__":
    baseline = parent()
    rows = [delivery(baseline, n) for n in (512, 513, 514)]
    check(rows == [[9, 12]] * 3, "missing diagnostic")
    measure(baseline)
