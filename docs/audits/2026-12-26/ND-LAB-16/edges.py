"""Place both ends of a local fixture POST on the Python Actions monotonic clock."""

import json
import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

import latency

from testence.dsl import Actions


def measure(path):
    stamps = {}
    click = Actions.click
    expect = Actions.expect_text

    def before(self, *args, **kw):
        stamps[self.test_id] = {"click": perf_counter_ns()}
        click(self, *args, **kw)
        stamps[self.test_id]["clicked"] = perf_counter_ns()

    def after(self, *args, **kw):
        expect(self, *args, **kw)
        if kw.get("assertion_id") == "saved":
            stamps[self.test_id]["verified"] = perf_counter_ns()

    class Server(latency.lab.LoopbackHTTPServer):
        def __init__(self, address, handler):
            class Observer(handler):
                def do_POST(self):  # noqa: N802
                    record = stamps[self.path[6:]]
                    record["received"] = perf_counter_ns()
                    super().do_POST()
                    record["sent"] = perf_counter_ns()

            super().__init__(address, Observer)

    with (
        patch.object(latency.lab, "LoopbackHTTPServer", Server),
        patch.object(Actions, "click", before),
        patch.object(Actions, "expect_text", after),
    ):
        latency.measure(path)
    rows = [json.loads(line) for line in (path / "latency.jsonl").read_text().splitlines()]
    assert len(rows) == len(stamps) == 52
    with (path / "edges.jsonl").open("x", encoding="utf-8") as stream:
        for r in rows:
            key = f"ok-{r['n']}-{r['i']}-{r['arm']}"
            t = stamps[key]
            r.update(
                arrival=(t["received"] - t["clicked"]) / 1e6,
                worker=(t["sent"] - t["received"]) / 1e6,
                remaining=(t["verified"] - t["sent"]) / 1e6,
            )
            assert abs((t["clicked"] - t["click"]) / 1e6 - r["click"]) < 2
            print(json.dumps(r), file=stream)
    for slow in (False, True):
        group = [
            r for r in rows if r["n"] == 100 and r["i"] >= 0 and (r["response"] >= 500) == slow
        ]
        if group:
            print(
                "response>=500",
                slow,
                len(group),
                {
                    k: round(median(r[k] for r in group), 2)
                    for k in ("response", "click", "arrival", "worker", "remaining", "saved")
                },
            )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    measure(Path(sys.argv[1]))
