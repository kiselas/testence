"""Exercise the same polling interval via each scheduler on four isolated workers."""

import os
import sys
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-66"))
import scoped  # noqa: E402

TIMERS = {"old": "driver", "new": "loop"}


def customize(bench):
    scoped.customize(bench)
    assert bench.TEST.count("result = wait(page, gap)") == 1
    bench.TEST = (
        bench.TEST.replace(
            "    reads, pauses, outcomes, gaps =",
            """    import asyncio
    import os
    timer=os.environ["ND_TIMER"]
    assert timer in ("driver","loop") and not ex.engine._tracing
    reads, pauses, outcomes, gaps =""",
        )
        .replace(
            "result = wait(page, gap)",
            "result = wait(page, gap) if timer=='driver' else page._sync(asyncio.sleep(gap/1000))",
        )
        .replace("states=outcomes, gaps_us=gaps)", "states=outcomes, gaps_us=gaps, timer=timer)")
    )


def verify(root):
    scoped.report(root)
    base = scoped.base
    rows = base.read(root / "summary.json")["rows"]
    for rev, timer in TIMERS.items():
        durations = []
        for i in range(scoped.PAIRS):
            name = f"p{i}-{rev}"
            for events in base.attempts(root / name / "runs" / ("session-" + name)):
                (sample,) = [e for e in events if "reads_us" in e]
                assert sample["timer"] == timer and "hidden" not in sample["states"]
                assert sample["gaps_us"] == [15000] * (len(sample["reads_us"]) - 1)
                durations.extend(sample["pauses_us"])
        assert len(durations) == sum(r["pauses"] for r in rows[rev])
        print(
            timer,
            "pauses",
            len(durations),
            "median us",
            median(durations),
            "early",
            sum(d < 15000 for d in durations),
        )
        for delay in base.DELAYS:
            subset = [r for r in rows[rev] if r["delay"] == delay]
            print(
                timer,
                delay,
                base.describe(subset),
                "five or more",
                sum(r["reads"] >= 5 for r in subset),
            )


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        scoped.compare(folder, script=__file__)
    elif sys.argv[2] == "report":
        verify(folder)
    else:
        rev, name, n, fault = sys.argv[2:]
        os.environ["ND_TIMER"] = TIMERS[rev]
        scoped.orders.run(
            folder, scoped.orders.trial.ROOT, name, int(n), False, fault, customize=customize
        )
