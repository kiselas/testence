"""Paired cost of isolated element diagnostics on synthetic forms after S8-325."""

import argparse
import json
import subprocess
from collections import Counter
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from types import ModuleType
from unittest.mock import patch

from read_cost_bench import wire

from testence.engine import Target, outcome_snapshot, playwright_cdp

BASE = "f6eb4aa"
ROW = Target("css", '.row:has(strong:text-is("Item 12"))')
SAVE = Target("role", "button", name="Save")
LABEL = Target("label", "Amount")
CHOOSE = Target("role", "combobox", name="Type")


def previous():
    # Keep both versions' selectors registered in the same isolated world.
    src = subprocess.check_output(
        ["git", "show", f"{BASE}:src/testence/engine/outcome_snapshot.py"]
    ).decode()
    module = ModuleType("testence.engine.previous")
    exec(compile(src.replace("testence_scan=", "previous_scan="), BASE, "exec"), module.__dict__)
    return module


def field_costs(suite, output):
    for tag in "no":
        prefix = f"s8295-ch{tag}"
        name = f"{prefix}-pairedcss"
        records = output / prefix / name / "fingerprints-cost.json"
        events = [
            json.loads(e) for e in (suite / "runs" / name / "run.jsonl").read_bytes().splitlines()
        ]
        counts, empty, cost = Counter(), Counter(), Counter()
        for row in json.loads(records.read_bytes())["rows"]:
            e = events[row["seq"] - 1]
            assert e["seq"] == row["seq"] and e["kind"] == "step.end" and e["run_id"] == name
            op = (e.get("operation") or {}).get("method")
            if op not in ("click", "fill", "select"):
                continue
            key = op, row["selector"], row["scoped"]
            counts[key] += 1
            empty[key] += int(not row["present"])
            cost[key] += row["read"]
        assert sum(counts.values()) == 618 + 331 + 187
        for key, ns in cost.most_common():
            print(name, key, counts[key], empty[key], round(ns / 1e6, 2))


def markup(i):
    return (
        f'<article class="row"><strong>Item {i}</strong>'
        f'<label>Amount<input id="amount-{i}"></label>'
        f'<select id="type-{i}" aria-label="Type"><option>A</option><option>B</option></select>'
        f'<button id="save-{i}">Save</button></article>'
    )


def measure(engine, before, target, key, expected, pairs=16):
    ref = engine._locate(target).evaluate_all(engine._FIRST_FINGERPRINT) or {}
    assert ref.get("id") == expected
    samples = []
    for pair in range(-1, pairs):
        block = [0, 0]
        for side in (pair % 2, 1 - pair % 2):
            version = (before, outcome_snapshot)[side]
            with patch.object(playwright_cdp, "outcome_snapshot", version), wire() as calls:
                for _ in range(6):
                    start = perf_counter_ns()
                    actual = engine.element_fingerprint(target)
                    block[side] += perf_counter_ns() - start
                    assert type(actual) is dict and ref == actual
            assert calls == [("getAttribute", "inputValue")[side]] * 6
        if pair >= 0:
            samples.append(block)
    a, b = zip(*samples, strict=True)
    print(
        key,
        "medians ms",
        *(round(median(v) / 1e6, 3) for v in (a, b)),
        "paired %",
        round(median(100 * (1 - y / x) for x, y in samples), 2),
        "wins",
        sum(x > y for x, y in samples),
        flush=True,
    )
    return samples


def trial(channel):
    before = previous()
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0, browser_channel=channel)
    results = {}
    try:
        engine.start()
        engine._pw.selectors.register(
            "previous_scan",
            before.SELECTOR.replace("__CURRENT_FINGERPRINT__", engine._CURRENT_FINGERPRINT),
            content_script=True,
        )
        page = engine.native_page()
        page.set_content(markup(0))
        for key, target, expected in (
            ("role", SAVE, "save-0"),
            ("label", LABEL, "amount-0"),
            ("choose", CHOOSE, "type-0"),
        ):
            results[key] = measure(engine, before, target, key, expected)
        page.locator("button").evaluate("el=>el.remove()")
        results["absent"] = measure(engine, before, SAVE, "absent", None)
        for size in (25, 250):
            page.set_content("".join(markup(i) for i in range(size)))
            for key, target, expected in (
                ("row-button", Target("role", "button", name="Save", within=ROW), "save-12"),
                ("row-label", Target("label", "Amount", within=ROW), "amount-12"),
                ("row-choice", Target("role", "combobox", name="Type", within=ROW), "type-12"),
            ):
                name = f"{key}-{size}"
                results[name] = measure(engine, before, target, name, expected)
        return results
    finally:
        engine.stop()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("suite", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--shell-first", action="store_true")
    args = parser.parse_args()
    folder, suite, output = args.folder, args.suite, args.output
    folder.mkdir()
    field_costs(suite, output)
    channels = ("chromium", "chromium-headless-shell")
    for channel in reversed(channels) if args.shell_first else channels:
        name = channel
        print(name, flush=True)
        results = trial(channel)
        (folder / f"{name}.json").write_text(json.dumps(results), encoding="utf-8")
