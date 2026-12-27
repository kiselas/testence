"""Warm-read cost by locator. Sample the renderer clock outside each timed batch."""

import json
import math
import os
import statistics
import sys
import time
from pathlib import Path
from unittest.mock import patch

from repeat import CSS, MODES, SIZES, PlaywrightCdpEngine, Target, expected, instrument, snapshot

READS = 10
PAIRS = 20


def task_ms(cdp):
    values = cdp.send("Performance.getMetrics")["metrics"]
    (seconds,) = [d["value"] for d in values if d["name"] == "TaskDuration"]
    return seconds * 1000


def block(engine, cdp, size, mode, css, faults, i):
    wanted = expected("choice", str(size))
    target = Target("css", css)
    receipts = []
    measure = instrument(mode, receipts)

    def observe(*args, **kwargs):
        try:
            return measure(*args, **kwargs)
        except Exception as exc:
            receipts.append((css, repr(exc)))
            raise

    with patch.object(snapshot, "fingerprint", observe):
        first = engine.element_fingerprint(target)
        ticks = task_ms(cdp)
        t = time.perf_counter_ns()
        results = [engine.element_fingerprint(target) for _ in range(READS)]
        elapsed = (time.perf_counter_ns() - t) / 1e6
        work = task_ms(cdp) - ticks
    values = [first, *results]
    if len(receipts) != len(values):
        faults.append(
            dict(size=size, mode=mode, css=css, i=i, receipts=len(receipts), values=len(values))
        )
    else:
        for index, (actual, receipt) in enumerate(zip(values, receipts, strict=True)):
            if actual != wanted or receipt != (css, wanted):
                faults.append(
                    dict(
                        size=size,
                        mode=mode,
                        css=css,
                        i=i,
                        index=index,
                        actual=actual,
                        receipt=receipt,
                        wanted=wanted,
                    )
                )
    assert math.isfinite(work) and work > 0
    return dict(task=work / READS, wall=elapsed / READS)


def main(root, label):
    faults = []
    path = root / (label + ".jsonl")
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.defer_render_probe = True
    with path.open("x") as out:
        try:
            engine.start()
            page = engine.native_page()
            cdp = page.context.new_cdp_session(page)
            cdp.send("Performance.enable", {"timeDomain": "threadTicks"})
            for i in range(PAIRS):
                for size in SIZES[:: (-1 if i % 2 else 1)]:
                    page.goto((root / "repeat" / f"{size}.html").as_uri())
                    for css in CSS[i % 3 :] + CSS[: i % 3]:
                        reverse = (i // 2 + CSS.index(css) + (size == 3)) % 2
                        pair = {
                            mode: block(engine, cdp, size, mode, css, faults, i)
                            for mode in MODES[:: (-1 if reverse else 1)]
                        }
                        print(
                            json.dumps(dict(size=size, i=i, css=css, arms=pair)),
                            file=out,
                            flush=True,
                        )
        finally:
            engine.stop()
    (root / (label + "-faults.json")).write_text(json.dumps(faults, indent=2))
    assert not faults, (len(faults), faults[:1])
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(rows) == len(SIZES) * len(CSS) * PAIRS
    for size in SIZES:
        for index, css in enumerate(CSS):
            group = [r["arms"] for r in rows if r["size"] == size and r["css"] == css]
            assert len(group) == PAIRS
            for key in ("wall", "task"):
                a, b = [[r[mode][key] for r in group] for mode in MODES]
                d = [x - y for x, y in zip(a, b, strict=True)]
                print(
                    size,
                    index,
                    key,
                    *(round(statistics.median(v), 4) for v in (a, b, d)),
                    sum(t > 0 for t in d),
                )


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    main(Path(sys.argv[1]).resolve(), sys.argv[2])
