"""Separate Python, the Python/Node round trip, driver work and browser requests."""

import argparse
import gc
import json
import os
import runpy
import time
from pathlib import Path
from statistics import median
from unittest.mock import patch

from testence.engine import outcome_snapshot as scan
from testence.engine.playwright_cdp import PlaywrightCdpEngine

prior = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "2026-12-23/ND-LAB-10/repeated.py")
)
clock = time.perf_counter_ns


class Meter:
    method = "getAttribute"

    def __init__(self, page, metrics):
        self.transport = page._impl_obj._connection._transport
        self.send = self.transport.send
        self.receive = self.transport.on_message
        self.cdp = page.context.new_cdp_session(page) if metrics else None
        if self.cdp:
            self.cdp.send("Performance.enable", {"timeDomain": "threadTicks"})
        self.active = None

    def observe_send(self, message):
        if self.active is not None and message["method"] == self.method:
            assert "id" not in self.active
            self.active.update(id=message["id"], sent=clock())
            if self.active["name"] == "pipe":
                time.sleep(0.060)
        self.send(message)

    def observe_reply(self, message):
        if self.active is not None and self.active.get("id", -1) == message.get("id"):
            self.active["received"] = clock()
        self.receive(message)

    def collect(self, phase, info):
        if self.active is None:
            return
        if phase == "start":
            self.gc_start = clock()
        elif hasattr(self, "gc_start"):
            self.active["gc"] += (clock() - self.gc_start) / 1e6
            del self.gc_start

    def task(self):
        if self.cdp:
            return (
                next(
                    m["value"]
                    for m in self.cdp.send("Performance.getMetrics")["metrics"]
                    if m["name"] == "TaskDuration"
                )
                * 1000
            )
        return 0

    def measure(self, engine, target, name, size, i):
        before = self.task()
        row = dict(name=name, size=size, i=i, gc=0)
        self.active = row
        start = clock()
        if name == "python":
            time.sleep(0.060)
        result = engine.element_fingerprint(target)
        end = clock()
        self.active = None
        assert result.get("id") == "picked" and result["text"] == "Order", (name, size, i, result)
        if self.cdp:
            row["task"] = self.task() - before
        row.update(
            wall=(end - start) / 1e6,
            pre=(row.pop("sent") - start) / 1e6,
            post=(end - row.pop("received")) / 1e6,
        )
        return row

    def __enter__(self):
        gc.callbacks.append(self.collect)
        self.transport.send = self.observe_send
        self.transport.on_message = self.observe_reply
        return self

    def __exit__(self, *args):
        gc.callbacks.remove(self.collect)
        self.transport.send = self.send
        self.transport.on_message = self.receive


def main(root, n, metrics, reverse, alternate):
    root.mkdir(exist_ok=False)
    driver = root / "driver.json"
    meter = Path(__file__).with_name("meter.cjs").resolve().as_posix()
    env = dict(
        NODE_OPTIONS=os.getenv("NODE_OPTIONS", "") + f' --require="{meter}"',
        LAB_METER=str(driver),
        LAB_CONTROL="1",
    )
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.defer_render_probe = True
    control = """if (token === 'capture' && root.hasAttribute('data-delay')) {
        const until = performance.now() + 60;
        while (performance.now() < until) {}
    }
    """
    instrumented = scan.SELECTOR.replace(
        "if (token === 'capture' ||", control + "if (token === 'capture' ||"
    )
    rows = []
    if alternate:
        previous = runpy.run_path(str(Path(__file__).resolve().parents[1] / "ND-LAB-12/paired.py"))[
            "previous"
        ]
        live = scan.fingerprint
    try:
        with patch.dict(os.environ, env), patch.object(scan, "SELECTOR", instrumented):
            engine.start()
        page = engine.native_page()
        print(page.context.browser.version, flush=True)
        with Meter(page, metrics) as profiler:
            for size in (1000, 50, 1) if reverse else (1, 50, 1000):
                for name, target in prior["TARGETS"].items():
                    path = root / f"{size}-{name}.html"
                    path.write_text(
                        "<!doctype html><meta charset=utf-8>" + prior["markup"](name, size),
                        encoding="utf-8",
                    )
                    engine.goto(path.as_uri())
                    engine.expect_text(target, "Order")
                    if not rows:
                        for label in ("python", "pipe", "node", "browser"):
                            if label == "browser":
                                page.evaluate(
                                    "document.getElementById('picked').setAttribute('data-delay','')"
                                )
                            rows.append(profiler.measure(engine, target, label, size, -1))
                        page.evaluate(
                            "document.getElementById('picked').removeAttribute('data-delay')"
                        )
                    for i in range(n):
                        if not alternate:
                            rows.append(profiler.measure(engine, target, name, size, i))
                            continue
                        first = (i + reverse) % 2
                        for arm in (first, 1 - first):
                            with patch.object(scan, "fingerprint", (previous, live)[arm]):
                                row = profiler.measure(engine, target, name, size, i)
                            rows.append({**row, "arm": arm})
                    print(size, name, len(rows), flush=True)
    finally:
        engine.stop()
    samples = {r[0]: r[1:] for r in json.loads(driver.read_text())}
    assert len(samples) == len(rows), (len(samples), len(rows))
    with (root / "samples.jsonl").open("x", encoding="utf-8") as stream:
        for row in rows:
            node, cdp, calls, open_count = samples[row["id"]]
            assert calls and not open_count, (row, calls, open_count)
            row.update(
                python=row["pre"] + row["post"],
                pipe=row["wall"] - row["pre"] - row["post"] - node,
                node=node - cdp,
                browser=cdp,
                calls=calls,
            )
            print(json.dumps(row), file=stream)
            if row["i"] < 0:
                print(
                    row["name"],
                    {
                        k: round(row[k], 2)
                        for k in ("python", "pipe", "node", "browser", "task")
                        if k in row
                    },
                )
                assert row[row["name"]] > 50
    for size in (1, 50, 1000):
        group = [r for r in rows if r["size"] == size and r["i"] >= 0]
        print(
            size,
            {
                k: round(median(r[k] for r in group), 3)
                for k in ("wall", "python", "pipe", "node", "browser", "task")
                if k in group[0]
            },
            sum(r["wall"] > 100 for r in group),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--reads", type=int, default=300)
    parser.add_argument("--metrics", action="store_true")
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--alternate", action="store_true")
    args = parser.parse_args()
    main(args.out.resolve(), args.reads, args.metrics, args.reverse, args.alternate)
