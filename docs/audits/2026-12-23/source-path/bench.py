"""Pair the original and new source lookup, with independent checks after every sample."""

import inspect
import json
import os
import sys
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

from testence import oracle
from testence.dsl.steps import Actions
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

CURRENT = oracle._source_location


def previous(depth=2):
    # _source_location as in 92b3208.
    frame = inspect.currentframe()
    try:
        for _ in range(depth):
            frame = frame.f_back if frame is not None else None
        if frame is None:
            return "unknown"
        source = Path(frame.f_code.co_filename)
        try:
            source = source.resolve().relative_to(Path.cwd().resolve())
        except (OSError, ValueError):
            source = Path(source.name)
        return f"{source.as_posix()}:{frame.f_lineno}"
    finally:
        del frame


def ledger(new, engine, count):
    with (
        tempfile.TemporaryDirectory() as output,
        patch.object(oracle, "_source_location", CURRENT if new else previous),
    ):
        ui = engine is not None
        target = Target("testid", "amount")
        start = perf_counter_ns()
        with EvidenceWriter(Path(output), worker="") as writer:
            ex = Actions(engine if ui else object(), writer, "case")
            for i in range(count):
                key = f"amount.{i}"
                if ui:
                    ex.expect_text(target, "42", assertion_id=key, claim_id="amount")
                else:
                    ex.verify(
                        "value",
                        {"amount": 42},
                        {"amount": sum((20, 22))},
                        assertion_id=key,
                        claim_id="amount",
                        oracle_kind="custom",
                    )
        elapsed = (perf_counter_ns() - start) / 1e6
        events = [json.loads(line) for line in writer.path.read_text(encoding="utf-8").splitlines()]
        results = [
            (
                e["assertion_id"],
                e["claim_id"],
                e["oracle_kind"],
                e["source"],
                e["expected"],
                e["actual"],
                e["outcome"],
            )
            for e in events
            if e["kind"] == "assertion"
        ]
        if len(results) != count or len(events) != count * (3 if ui else 2):
            raise ValueError("incomplete")
        for i, (key, claim, origin, src, expected, actual, status) in enumerate(results):
            if (key, claim, origin, status) != (
                f"amount.{i}",
                "amount",
                "ui" if ui else "custom",
                "passed",
            ):
                raise ValueError("binding changed")
            if not src.startswith("bench.py:") or not src.split(":")[1].isdigit():
                raise ValueError("source changed")
            if ui:
                if expected != {
                    "target": target.describe(),
                    "text": "42",
                    "exact": True,
                } or actual != {"target": target.describe(), "matched": True}:
                    raise ValueError("incorrect UI observation")
            elif expected != actual or actual != {"amount": 42}:
                raise ValueError("incorrect value")
        return elapsed, results


def pairs(sample, rounds):
    times = []
    for i in range(rounds):
        both = {new: sample(new) for new in ((True, False) if i % 2 else (False, True))}
        if both[False][1] != both[True][1]:
            raise ValueError("different results")
        times.append([round(both[k][0], 3) for k in (False, True)])
    med = [median(row[i] for row in times) for i in (0, 1)]
    return dict(pairs_ms=times, medians_ms=med, saving_pct=round(100 * (1 - med[1] / med[0]), 2))


def sources(run):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source-cost"))
    from measure import calls, normalized

    items = calls(run)
    if len(items) != 3167:
        raise ValueError("expected complete series 476")
    expected = [f"{Path(path).name}:{line}" for _, path, line in items]

    def sample(new):
        start = perf_counter_ns()
        if new:
            rows = [f"{oracle._source_path(path)}:{line}" for _, path, line in items]
        else:
            rows = [f"{normalized(path, 'current')}:{line}" for _, path, line in items]
        elapsed = (perf_counter_ns() - start) / 1e6
        if rows != expected:
            raise ValueError("changed historical source")
        return elapsed, rows

    return pairs(sample, 6)


def writer():
    os.chdir(Path(__file__).resolve().parent)
    samples = {}
    for new in (False, True):
        ledger(new, None, 40)
    samples["custom"] = pairs(lambda new: ledger(new, None, 1000), 8)
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=2000)
    try:
        engine.start()
        engine.native_page().set_content('<output data-testid="amount">42</output>')
        for new in (True, False):
            ledger(new, engine, 12)
        samples["ui"] = pairs(lambda new: ledger(new, engine, 80), 10)
    finally:
        engine.stop()
    return samples


if __name__ == "__main__":
    print(json.dumps(sources(Path(sys.argv[1])) if len(sys.argv) > 1 else writer()))
