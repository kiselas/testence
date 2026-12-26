"""Separate Python locator assembly, native waits and fresh snapshots in a full save."""

import json
import sys
from contextlib import ExitStack
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter_ns
from unittest.mock import patch

from playwright.sync_api import Locator, Page

from testence.engine import playwright_cdp as driver
from testence.engine.playwright_wait import _driver_version

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-26"))
import compare  # noqa: E402
import receipts  # noqa: E402

browser = compare.browser
cycle = browser.cycle
original = driver.text_collection


def direct(scope, target, candidates, text, exact):
    if (
        _driver_version == "1.62.0"
        and type(scope) is Page
        and type(candidates) is Locator
        and target.kind == "css"
        and target.within is None
        and target.nth is None
        and "internal:control" not in target.value
    ):
        impl = getattr(candidates, "_impl_obj", None)
        selector = getattr(impl, "_selector", None)
        if (
            isinstance(selector, str)
            and getattr(impl, "_frame", None) is scope.main_frame._impl_obj
        ):
            mode = "x" if exact else "s"
            finish = f"testence_rendered=f{mode}{json.dumps(text, ensure_ascii=False)}"
            add = json.dumps(selector + " >> testence_rendered=add")
            return scope.locator(
                f"testence_rendered=start >> internal:or={add} >> internal:or={json.dumps(finish)}"
            )
    return original(scope, target, candidates, text, exact)


def measure(root, size, reverse):
    run = cycle.run

    def timed(context, direction, i, arm, fault):
        engine = context[0]
        index = arm ^ reverse
        collect = (original, direct)[index]
        expect = engine.expect_text
        read = engine.element_fingerprint
        samples = []
        current = None

        def meter(name, fn):
            def call(*args, **kwargs):
                if current is None:
                    return fn(*args, **kwargs)
                start = perf_counter_ns()
                try:
                    return fn(*args, **kwargs)
                finally:
                    current[name].append((perf_counter_ns() - start) / 1e6)

            return call

        def assertion(target, *args, **kwargs):
            nonlocal current
            assert current is None and target.kind == "css"
            item = {name: [] for name in ("locate", "filter", "collect", "wait", "probe")}
            samples.append(item)
            current = item
            item["key"] = target.value
            start = perf_counter_ns()
            try:
                return expect(target, *args, **kwargs)
            finally:
                item["expect"] = (perf_counter_ns() - start) / 1e6
                current = None

        def snapshot(target):
            start = perf_counter_ns()
            result = read(target)
            elapsed = (perf_counter_ns() - start) / 1e6
            if target.kind == "css":
                item = samples[-1]
                assert item["key"] == target.value and "snapshot" not in item
                item["snapshot"] = elapsed
                item["result"] = result
            return result

        with ExitStack() as stack:
            for obj, name, fn in (
                (engine, "expect_text", assertion),
                (engine, "element_fingerprint", snapshot),
                (engine, "_locate", meter("locate", engine._locate)),
                (Locator, "filter", meter("filter", Locator.filter)),
                (driver, "text_collection", meter("collect", collect)),
                (engine, "_wait_for_visibility", meter("wait", engine._wait_for_visibility)),
                (engine, "_wait_for_node", meter("probe", engine._wait_for_node)),
            ):
                stack.enter_context(patch.object(obj, name, fn))
            row = run(context, direction, i, arm, fault)

        assert [s["key"] for s in samples] == [
            "#unit",
            *[f"#preview{k}" for k in range(30)],
            "#result",
        ]
        for k, item in enumerate(samples[1:-1]):
            assert item["result"] == compare.preview(k, f"{k} box {direction} {i + 1} {fault}")
        for item in samples:
            item.pop("result", None)
            for name in ("locate", "filter", "collect", "wait"):
                (value,) = item[name]
                item[name] = value
            assert item["probe"]
            item["build"] = item["locate"] + item["filter"] + item["collect"]
            item["rest"] = item["expect"] - item["build"] - item["wait"]
            assert item["rest"] >= 0
        row.update(variant=index, samples=samples)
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
            for key in ("collect", "build", "checks", "cycle"):
                compare.stats(
                    f"{size}-{reverse}/{key}", [(metric(a, key), metric(b, key)) for a, b in batch]
                )
        for key in (
            "locate",
            "filter",
            "collect",
            "build",
            "rest",
            "wait",
            "expect",
            "snapshot",
            "checks",
            "cycle",
        ):
            compare.stats(f"{size}/{key}", [(metric(a, key), metric(b, key)) for a, b in pairs])
        for index, arm in enumerate(zip(*pairs, strict=True)):
            for label, sl in (
                ("unit", slice(0, 1)),
                ("preview", slice(1, 31)),
                ("saved", slice(31, 32)),
            ):
                samples = [s for r in arm for s in r["samples"][sl]]
                print(
                    size,
                    index,
                    label,
                    len(samples),
                    sum(len(s["probe"]) for s in samples),
                    {
                        k: [round(fn([s[k] for s in samples]), 4) for fn in (median, p95, max)]
                        for k in ("build", "collect", "wait", "snapshot")
                    },
                )
            for row in arm:
                for s in row["samples"]:
                    if s["key"] != "#result" and s["expect"] + s["snapshot"] >= 100:
                        print("slow", size, index, row["case"], s)


def p95(values):
    return quantiles(values, n=20, method="inclusive")[-1]


def metric(row, key):
    if key in ("cycle", "checks"):
        return row[key]
    return sum(s[key] for s in row["samples"][1:-1])


if __name__ == "__main__":
    if not __debug__ or _driver_version != "1.62.0":
        raise RuntimeError("Run with assertions enabled and Playwright 1.62.0")
    root = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        report(root)
    else:
        size, reverse = map(int, sys.argv[2:])
        assert size in (2, 100) and reverse in (0, 1)
        measure(root, size, reverse)
