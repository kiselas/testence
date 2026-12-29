"""Report both field cohorts, including all close outliers and test failures."""

import sys
from pathlib import Path

from bundle_compare import load
from close_compare import field
from module_replay import TRIALS

from testence.evidence import read_serial_ledger


def cohort(output, suite, browser_only):
    field(output, suite, browser_only=browser_only)
    data = []
    for trial in TRIALS:
        folder = output / (output.name + "-" + trial)
        events = list(read_serial_ledger(suite / "runs" / folder.name))

        def one(phase):
            (row,) = [e for e in events if e.get("lifecycle_phase") == phase]
            assert row["ok"] is True
            return row

        ready = one("browser.worker_start")["duration_ms"] + one("context.fresh")["duration_ms"]
        close = one("browser.process_close")
        wall = load(folder / "timing.json")["ms"]
        data.append((ready, close["duration_ms"], wall))
        print("arm", folder.name, "seq", close["seq"], "ready/close/wall", *data[-1])
    totals = [sum(col) for col in zip(*data, strict=True)]
    print(
        "totals",
        output.name,
        *totals,
        "stand",
        int((output / "stand-ms.txt").read_text(encoding="utf-8-sig")),
    )
    return data


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    suite, before, after = [Path(p).resolve() for p in sys.argv[1:]]
    prior = cohort(before, suite, False)
    current = cohort(after, suite, True)
    for i, key in enumerate(("ready", "close", "command")):
        old = sum(t[i] for t in prior)
        new = sum(t[i] for t in current)
        print(
            "delta",
            key,
            round(new - old, 2),
            round(100 * (new / old - 1), 2),
            sum(a[i] > b[i] for a, b in zip(prior, current, strict=True)),
        )
