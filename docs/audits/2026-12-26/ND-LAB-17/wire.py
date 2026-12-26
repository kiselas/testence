"""Locate delayed form submissions on one Python clock, with unmodified UI checks."""

import argparse
import json
import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns as tick
from unittest.mock import patch

from testence.dsl import Actions

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-16"))
import latency  # noqa: E402
from report import check_timings, lines  # noqa: E402


def measure(path, padding):
    records = {}
    connections = {}
    click = Actions.click
    render = latency.lab.form

    def markup(*args):
        page = render(*args)
        if not padding:
            return page
        body = b"JSON.stringify(Object.fromEntries(new FormData(form)))"
        assert page.count(body) == 1
        return page.replace(body, body + b'+" ".repeat(' + str(padding).encode() + b")")

    def timed_click(self, *args, **kwargs):
        record = records[self.test_id] = {"click": tick()}
        click(self, *args, **kwargs)
        record["returned"] = tick()

    class Server(latency.lab.LoopbackHTTPServer):
        def get_request(self):
            request, addr = super().get_request()
            connections[request] = tick()
            return request, addr

        def __init__(self, address, handler):
            class Observer(handler):
                def setup(self):
                    self.worker_start = tick()
                    self.accepted = connections.pop(self.request)
                    super().setup()

                def handle_one_request(self):
                    self.reading = tick()
                    super().handle_one_request()

                def parse_request(self):
                    self.line = tick()
                    valid = super().parse_request()
                    self.parsed = tick()
                    return valid

                def do_POST(self):  # noqa: N802
                    entry = tick()
                    key = self.path[6:]
                    record = records[key]
                    assert "entry" not in record
                    record.update(
                        accepted=self.accepted,
                        worker_start=self.worker_start,
                        reading=self.reading,
                        line=self.line,
                        parsed=self.parsed,
                        entry=entry,
                        length=int(self.headers["Content-Length"]),
                    )
                    super().do_POST()
                    record["sent"] = tick()

            super().__init__(address, Observer)

    with (
        patch.object(latency.lab, "LoopbackHTTPServer", Server),
        patch.object(Actions, "click", timed_click),
        patch.object(latency.lab, "form", markup),
    ):
        latency.measure(path)
    (path / "stamps.json").write_text(json.dumps(records), encoding="utf-8")
    check_timings(path)
    rows = lines(path / "latency.jsonl")
    assert len(records) == len(rows)
    with (path / "wire.jsonl").open("x", encoding="utf-8") as out:
        for row in rows:
            case = f"ok-{row['n']}-{row['i']}-{row['arm']}"
            t = records[case]
            assert t["click"] <= t["returned"]
            names = ("accepted", "worker_start", "reading", "line", "parsed", "entry", "sent")
            assert [t[k] for k in names] == sorted(t[k] for k in names)
            assert t["length"] > padding
            offsets = {k: (t[k] - t["returned"]) / 1e6 for k in names}
            print(json.dumps(dict(**row, **offsets, length=t["length"], pad=padding)), file=out)
    summarize(path)


def summarize(path):
    rows = lines(path / "wire.jsonl")
    for n in (2, 100):
        for slow in (False, True):
            subset = [
                r for r in rows if r["i"] >= 0 and r["n"] == n and (r["response"] >= 500) == slow
            ]
            if subset:
                print(
                    path.name,
                    n,
                    slow,
                    len(subset),
                    {
                        k: round(median(r[k] for r in subset), 2)
                        for k in (
                            "length",
                            "accepted",
                            "worker_start",
                            "reading",
                            "line",
                            "parsed",
                            "entry",
                            "sent",
                            "response",
                            "cycle",
                        )
                    },
                    flush=True,
                )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--pad", type=int, choices=(0, 4096), default=0)
    args = p.parse_args()
    measure(args.out.resolve(), args.pad)
