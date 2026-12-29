"""Time individual strict waits on ready rows and record unfinished CDP requests."""

import argparse
import json
import os
from pathlib import Path
from unittest.mock import patch

from meter import Meter, clock, prior
from waits import schedule

from testence.engine.playwright_cdp import PlaywrightCdpEngine


class WaitMeter(Meter):
    method = "waitForSelector"

    def record(self, method, rows):
        def measured(locator, state, ms, *, text):
            if not text:
                return method(locator, state, ms, text=text)
            row = dict(name="wait", gc=0, budget=ms)
            self.active = row
            begin = clock()
            try:
                return method(locator, state, ms, text=text)
            finally:
                end = clock()
                self.active = None
                row.update(
                    wall=(end - begin) / 1e6,
                    python=(end - row.pop("received") + row.pop("sent") - begin) / 1e6,
                )
                rows.append(row)

        return measured


def main(root, n):
    root.mkdir(exist_ok=False)
    driver = root / "driver.json"
    meter = Path(__file__).with_name("meter.cjs").resolve().as_posix()
    env = dict(
        NODE_OPTIONS=os.getenv("NODE_OPTIONS", "") + f' --require="{meter}"',
        LAB_METER=str(driver),
        LAB_WAIT="1",
    )
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    rows = []
    try:
        with patch.dict(os.environ, env):
            engine.start()
        page = engine.native_page()
        with WaitMeter(page, True) as trace:
            for size in (1, 1000):
                path = root / f"{size}.html"
                path.write_text(
                    "<!doctype html><meta charset=utf-8>" + prior["markup"]("report", size),
                    encoding="utf-8",
                )
                for i in range(n):
                    for arm in (i % 2, 1 - i % 2):
                        engine.goto(path.as_uri())
                        probes = []
                        with (
                            schedule(engine, arm) as windows,
                            patch.object(
                                engine,
                                "_wait_for_node",
                                trace.record(engine._wait_for_node, probes),
                            ),
                        ):
                            before = trace.task()
                            start = clock()
                            engine.expect_text(prior["TARGETS"]["report"], "Order")
                            wall = (clock() - start) / 1e6
                            task = trace.task() - before
                        assert len(windows) == len(probes) and windows[-1][1] == "ok"
                        for window, probe in zip(windows, probes, strict=True):
                            probe["outcome"] = window[1]
                        rows.append(
                            dict(size=size, i=i, arm=arm, wall=wall, task=task, probes=probes)
                        )
    finally:
        engine.stop()
    samples = {r[0]: r[1:] for r in json.loads(driver.read_text())}
    with (root / "waits.jsonl").open("x", encoding="utf-8") as stream:
        for row in rows:
            for probe in row["probes"]:
                node, cdp, calls, pending, unfinished = samples[probe["id"]]
                probe.update(
                    pipe=probe["wall"] - probe["python"] - node,
                    node=node - cdp,
                    browser=cdp,
                    calls=calls,
                    pending=pending,
                    unfinished=unfinished,
                )
            print(json.dumps(row), file=stream)
    for size in (1, 1000):
        for arm in (0, 1):
            cases = [r for r in rows if r["size"] == size and r["arm"] == arm]
            probes = [p for r in cases for p in r["probes"]]
            print(
                size,
                arm,
                len(probes),
                sum(p["pending"] > 0 for p in probes),
                {key: round(sum(r[key] for r in cases), 2) for key in ("wall", "task")},
                {
                    key: round(sum(p[key] for p in probes), 2)
                    for key in ("python", "pipe", "node", "browser")
                },
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=int, default=16)
    args = parser.parse_args()
    main(args.out.resolve(), args.pairs)
