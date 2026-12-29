"""Replay both measured delay distributions with matched schedules on one local tab."""

import argparse
import json
import random
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

from dish_clock import FIELD, SEEDS, DishClock, tick
from dish_controls import BASE, SET
from dish_review import collect, measurement, show
from strict_collection import select

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.metrics import load_run

MODES = ("two", "combined")
SHIFT = ("current", "extended")


def treatment(engine, arm):
    if arm in MODES:
        return select(arm)
    if arm == "current":
        return nullcontext()
    assert arm == "extended"
    original = engine._wait_for_node
    windows = []

    def probe(locator, state, timeout_ms, *, text=False):
        windows.append(timeout_ms)
        if len(windows) == 2:
            assert text and windows == [15, 85]
            timeout_ms = 95
        return original(locator, state, timeout_ms, text=text)

    return patch.object(engine, "_wait_for_node", probe)


def schedule(suite, numbers):
    result = []
    assert len(numbers) == len(set(numbers)) == 2
    for name, mode in zip(numbers, MODES, strict=True):
        run = f"nd058-{name}"
        events = load_run(suite / "runs" / run)
        path = suite / ".local" / "tmp" / (run + "-text.jsonl")
        groups = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        for row in collect(events, groups, mode).values():
            result.append(round(row[1]))
    assert len(result) == 46 and min(result) == 0 and max(result) > 50
    return result


def read(engine, page, clock, ms, arm, replace):
    # Each fresh document begins with the wrong count and a matching neighbor.
    with treatment(engine, arm):
        if ms == 0:
            page.evaluate(SET, ["ready", 0])
            page.evaluate("() => new Promise(resolve => setTimeout(resolve, 12))")
        else:
            page.evaluate(SET, ["replace" if replace else "late", ms])
        world = clock.world
        start = tick()
        engine.expect_text(FIELD, SEEDS[0], timeout_ms=1500)
        end = tick()
        receipt = clock.receipt(SEEDS[0], world, start, end)
        assert page.evaluate(
            "truth.length===1 && truth[0][1] && document.querySelector('span').innerText==='4 из 4'"
        )
        truth = page.evaluate("truth[0][0]")
        marks = clock.evaluate("dishRead(0)")["marks"]
        assert marks[-1][1] and 0 <= marks[-1][0] - truth < 15
        return measurement(receipt)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", type=Path)
    parser.add_argument("file", type=Path)
    parser.add_argument("numbers", nargs=2)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--primed", action="store_true")
    parser.add_argument("--shift", action="store_true")
    args = parser.parse_args()
    modes = SHIFT if args.shift else MODES
    times = schedule(args.suite, args.numbers)
    order = list(range(len(times)))
    random.Random(8151).shuffle(order)
    if args.reverse:
        order.reverse()
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        page = engine._require_page()
        clock = DishClock(page, synthetic=True)
        try:
            rows = []
            with args.file.open("x", encoding="utf-8") as out:
                for index in order:
                    ms = times[index]
                    for replace in (False, True):
                        arms = modes[::-1] if bool(index % 2) ^ args.reverse ^ replace else modes
                        row = dict(index=index, ms=ms, replace=replace, first=arms[0])
                        for name in arms:
                            page.goto("data:text/html," + quote(BASE))
                            if args.primed:
                                # Earlier checks in a real SPA have already used this
                                # document. Issue one unrelated visible check before
                                # scheduling the count and starting the timer.
                                engine.expect_visible(Target("css", "aside"))
                            row[name] = read(engine, page, clock, ms, name, replace)
                        rows.append(row)
                        print(json.dumps(row), file=out, flush=True)
            assert len(rows) == len({(r["index"], r["replace"]) for r in rows}) == 92
            for name in modes:
                show(name, [r[name] for r in rows])
            print("wins", sum(r[modes[0]][0] > r[modes[1]][0] for r in rows))
        finally:
            clock.close()
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
