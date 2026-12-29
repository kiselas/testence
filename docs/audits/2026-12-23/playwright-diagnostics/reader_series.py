"""Report non-overlapping host time and stand time separately. Run only on audited receipts."""

import json
import sys
from pathlib import Path
from statistics import median

from reader_check import run
from step_clock_check import ms

from testence.evidence import read_serial_ledger
from testence.export import LoadedRun

PROFILES = (
    ("y", "fresh", "normal"),
    ("z", "session", "normal"),
    ("aa", "session", "early"),
    ("ab", "fresh", "early"),
    ("ac", "session", "early"),
    ("ad", "fresh", "normal"),
)


def summary(suite, z, tag):
    root = z / f"s8295-ch{tag}"
    name = root.name + "-pairedcss"
    folder = root / name
    events = list(read_serial_ledger(suite / "runs" / name))
    tests = LoadedRun.from_events(events)
    assert not tests.integrity_errors and tests.run_status == "failed"
    assert len(tests.tests) == 24
    assert {t.case_id for t in tests.tests if t.assurance == "violated"} == {
        "banquets.ru.core-" + n for n in ("455", "463", "458", "464")
    }
    assert sum(t.status == "passed" and t.assurance == "verified" for t in tests.tests) == 20
    assert sum(e["kind"] == "assertion" for e in events) == 1063
    assert sum(e["kind"] == "step.end" for e in events) == 2450
    data = json.loads((folder / "reader-clock.json").read_bytes())
    timing = json.loads((folder / "timing.json").read_bytes())
    assert timing["code"] == 1
    setup, first, rest, close = [], [], [], []
    for row in data["readers"]:
        setup.append(row["seed"] + row["offset"] + row["start"])
        first.append(row["calls"][0][1])
        rest.append(sum(t for _, t in row["calls"][1:]))
        close.append(row["stop"])
    qr = [v for v, _ in data["qr"]]
    qr[-1] += data["stop"]
    return (
        dict(
            stand=int((root / "stand-ms.txt").read_text(encoding="utf-8-sig")),
            pytest=timing["ms"],
            setup=ms(sum(setup)),
            first=ms(sum(first)),
            rest=ms(sum(rest)),
            close=ms(sum(close)),
            startup=ms(sum(setup) + sum(first)),
            reader=ms(sum(setup) + sum(first) + sum(rest) + sum(close)),
            qr=ms(sum(qr)),
        ),
        [a + b for a, b in zip(setup, first, strict=True)],
        qr,
    )


def main(suite, z):
    samples = {}
    counts = None
    for tag, mode, start in PROFILES:
        current = run(suite, z, tag, mode, start)
        if counts is None:
            counts = current
        assert current == counts
        samples[tag] = summary(suite, z, tag)
    print("measurements ms")
    for tag, (values, _, _) in samples.items():
        print(tag, values)
    for a, b in (("y", "z"), ("ab", "aa"), ("y", "ab"), ("z", "aa"), ("y", "aa"), ("ad", "ac")):
        old, left, qr1 = samples[a]
        new, right, qr2 = samples[b]
        print(
            a,
            b,
            {k: round(old[k] - new[k], 3) for k in ("startup", "reader", "qr", "pytest", "stand")},
            "pytest %",
            round(100 * (1 - new["pytest"] / old["pytest"]), 2),
            "stand %",
            round(100 * (1 - new["stand"] / old["stand"]), 2),
        )
        for label, src, dst in (("start", left, right), ("qr", qr1, qr2)):
            delta = [x - y for x, y in zip(src, dst, strict=True)]
            print(label, "wins", sum(d > 0 for d in delta), "median diff ms", ms(median(delta)))
    for key in ("stand", "pytest", "reader", "qr"):
        before = sum(samples[tag][0][key] for tag in ("y", "ad"))
        after = sum(samples[tag][0][key] for tag in ("aa", "ac"))
        print(
            "combined",
            key,
            "means ms",
            round(before / 2, 3),
            round(after / 2, 3),
            "saving %",
            round(100 * (1 - after / before), 2),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
