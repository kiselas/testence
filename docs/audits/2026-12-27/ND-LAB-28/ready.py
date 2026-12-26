"""Bound the potential gain on already updated previews. Never recover a failed assertion."""

import sys
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

from pilot import assertion, wait_text_candidate

from testence.engine import playwright_cdp as driver

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-26"))
import compare  # noqa: E402
import receipts  # noqa: E402

browser = compare.browser
cycle = browser.cycle


def measure(root, size, reverse):
    run = cycle.run

    def timed(context, direction, i, arm, fault):
        engine = context[0]
        index = arm ^ reverse
        fn = (wait_text_candidate, assertion)[index]
        expect = engine.expect_text
        read = engine.element_fingerprint
        samples = []
        current = None

        def check(target, *args, **kwargs):
            nonlocal current
            assert current is None
            if target.value.startswith("#preview"):
                current = {"key": target.value, "calls": []}
                samples.append(current)
            try:
                return expect(target, *args, **kwargs)
            finally:
                current = None

        def probe(locator, ms):
            if current is None:
                return wait_text_candidate(locator, ms)
            start = perf_counter_ns()
            try:
                return fn(locator, ms)
            finally:
                current["calls"].append([ms, (perf_counter_ns() - start) / 1e6])

        def snapshot(target):
            result = read(target)
            if target.value.startswith("#preview"):
                item = samples[-1]
                assert item["key"] == target.value and "result" not in item
                item["result"] = result
            return result

        with (
            patch.object(engine, "expect_text", check),
            patch.object(engine, "element_fingerprint", snapshot),
            patch.object(driver, "wait_text_candidate", probe),
        ):
            row = run(context, direction, i, arm, fault)

        assert len(samples) == 30
        for k, item in enumerate(samples):
            assert item["key"] == f"#preview{k}"
            assert item.pop("result") == compare.preview(k, f"{k} box {direction} {i + 1} {fault}")
            assert item["calls"][0][0] == 15
            if index:
                assert len(item["calls"]) == 1
        calls = [call for item in samples for call in item["calls"]]
        row.update(variant=index, samples=samples, wait=sum(t for ms, t in calls))
        return row

    path = root / f"{size}-{reverse}"
    with patch.object(cycle, "run", timed):
        browser.measure(path, (browser.rules._ORDINARY_FIELDS,) * 2, size, False)
    receipts.challenge(path)


def report(root):
    for size in (2, 100):
        pairs = []
        for reverse in (0, 1):
            rows = cycle.lines(root / f"{size}-{reverse}" / "cycles.jsonl")
            assert len(rows) == 48
            arms = [
                [r for r in rows if r["fault"] == "ok" and r["i"] >= 0 and r["variant"] == v]
                for v in (0, 1)
            ]
            batch = list(zip(*arms, strict=True))
            assert len(batch) == 20
            for a, b in batch:
                assert a["arm"] == reverse and b["arm"] != reverse
                assert (a["direction"], a["i"]) == (b["direction"], b["i"])
            pairs.extend(batch)
            for key in ("wait", "checks", "cycle"):
                compare.stats(f"{size}-{reverse}/{key}", [(a[key], b[key]) for a, b in batch])
        for key in ("wait", "checks", "cycle"):
            compare.stats(f"{size}/{key}", [(a[key], b[key]) for a, b in pairs])
        for index, arm in enumerate(zip(*pairs, strict=True)):
            calls = [entry for row in arm for item in row["samples"] for entry in item["calls"]]
            print(
                size, index, len(calls), sum(t > ms for ms, t in calls), max(t for ms, t in calls)
            )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        report(root)
    else:
        size, reverse = map(int, sys.argv[2:])
        assert size in (2, 100) and reverse in (0, 1)
        measure(root, size, reverse)
