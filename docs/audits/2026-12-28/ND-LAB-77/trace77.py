"""Join the four clocks per order. Treat unmeasured CDP work as a residual."""

import json
import sys
from itertools import pairwise
from pathlib import Path

from series77 import ARMS, base, cell

from phases import combine, results71  # isort: skip
from tails76 import tails  # isort: skip


def gap(ticks, a, b):
    # The longest part of [a,b] without a callback. Clip at both ends.
    assert ticks == sorted(ticks) and a <= b
    return max(y - x for x, y in pairwise([a, *(t for t in ticks if a < t < b), b]))


class Trace:
    def __init__(self, path, worker):
        self.calls, self.rpc, self.commands = combine(path, worker)
        self.lo = max(x - self.rpc[i][2] for i, m, x, s, y in self.calls)
        self.hi = min(y - self.rpc[i][3] for i, m, x, s, y in self.calls)
        assert self.lo <= self.hi
        data = base.read(path / f"node-{worker}.json.ticks")
        self.probes = {i: (a, b) for i, a, b in data["probes"]}
        self.ticks = data["ticks"]
        assert self.ticks and len(self.probes) == len(data["probes"])

    def find(self, spans, index, method, tag):
        start, stop = [
            [r[1] / 1e6 for r in spans if r[0] == key][index] for key in ("step.start", "step.end")
        ]
        (hit,) = [r for r in self.calls if r[1] == method and start <= r[2] <= stop]
        k, _, s, _, t = hit
        _, _, a, b = self.rpc[k]
        assert s <= t <= stop and b - a <= t - s + 0.001
        (part,) = [r for r in self.commands if a <= r[2] < b and r[4] == tag]
        _, _, x, y, _, error = part
        assert not error and x <= y <= b
        return (
            k,
            a,
            b,
            x,
            y,
            dict(
                rpc=t - s,
                node=b - a,
                outside=t - s - (b - a),
                cdp=y - x,
                tick=gap(self.ticks, a, b),
                id=k,
            ),
        )

    def match(self, marks, spans):
        page = marks["page"]
        assert page["trusted"] and page["visible"] and page["click"] >= page["input"]
        low = max(a for a, b in marks["bounds"]) - self.hi - 0.1
        high = min(b for a, b in marks["bounds"]) - self.lo + 0.1
        assert low <= high
        k, a, b, x, y, click = self.find(spans, 3, "click", "checkElementStates")
        assert low + page["click"] <= b and high + page["click"] >= a
        (query,) = [r for r in self.commands if a <= r[2] < b and r[4] == "querySelectorAll"]
        assert not query[5] and query[3] <= x
        assert [
            r[4] for r in self.commands if a <= r[2] < b and r[1] == "Input.dispatchMouseEvent"
        ] == ["mouseMoved", "mousePressed", "mouseReleased"]
        _, op, f1, f2 = self.rpc[k + 1]
        assert op in ("getAttribute", "evalOnSelectorAll") and f1 >= b
        (fingerprint,) = [
            r for r in self.commands if f1 <= r[2] < f2 and r[4] == "querySelectorAll"
        ]
        assert not fingerprint[5] and fingerprint[3] <= f2
        click.update(
            isolated=int(op == "getAttribute"),
            query=query[3] - query[2],
            diagnostic=f2 - f1,
            second=fingerprint[3] - fingerprint[2],
            frame=gap(page["frames"], page["input"], page["click"]),
            timer=gap(page["ticks"], page["input"], page["click"]),
            frames=len(page["frames"]),
            span=page["click"] - page["input"],
        )
        k, a, b, x, y, scan = self.find(spans, 5, "getAttribute", "querySelectorAll")
        s, t = self.probes.pop(k)
        assert a <= s <= t <= x
        ((i, j),) = marks["scan"]
        assert page["click"] <= i <= j
        # The synchronous list query is inside the tagged CDP call. Bound both
        # edges with the calibration and causality, without assuming symmetry.
        left = max(low, x - i - 0.1)
        right = min(high, y - j + 0.1)
        assert left <= right, (low, high, x - i, y - j)
        scan.update(
            js=j - i,
            residual=y - x - (j - i),
            pause=t - s,
            lead=x - a,
            tail=b - y,
            before=[max(0, i + left - x - 0.1), i + right - x + 0.1],
            after=[max(0, y - j - right - 0.1), y - j - left + 0.1],
            uncertainty=high - low,
        )
        return click, scan


def orders(folder, name, identity):
    stamp, clock, steps = cell(folder, name)
    assert stamp == identity and len(steps) == 32
    path = folder / name
    quality = base.read(path / "ci.json")["quality"]
    assert quality["mode"] == "assurance" and quality["ui_plan"]["id"] == "session.scale"
    assert not quality["errors"] and quality["exit_code"] == 0
    assert base.read(path / "result.json")["counts"] == {
        "POST /login": 32,
        "GET /form": 32,
        "POST /save": 32,
        "GET /state": 96,
        "DELETE /state": 32,
    }
    traces = (
        {}
        if folder.name.startswith("stock")
        else {f"gw{i}": Trace(path, f"gw{i}") for i in range(4)}
    )
    for rows in base.attempts(path / "runs" / f"session-{name}"):
        worker = rows[0]["worker"]
        n = base.NUMBERS[rows[0]["parameters"]["number"]]
        ends = [e for e in rows if e["kind"] == "step.end"]
        assert [ends[i]["fingerprint"]["text"] for i in (1, 4)] == ["Pending", "Saved"]
        row = dict(
            name=name,
            n=n,
            worker=worker,
            attempt=rows[-1]["duration_ms"],
            steps=[r["duration_ms"] for r in ends],
        )
        if traces:
            marks = base.read(path / f"marks-{n}.json")
            spans = base.read(path / f"spans-{n}.json")
            row["click"], row["scan"] = traces[worker].match(marks, spans)
        yield row
    assert all(not t.probes for t in traces.values())


def stats(values):
    return [round(v, 3) for v in results71.stats(values)]


def report(rows, label):
    print(label, len(rows))
    for j in range(6):
        print("s" + str(j + 1), stats([r["steps"][j] for r in rows]))
    if "scan" not in rows[0]:
        return
    for part in ("click", "scan"):
        for key in rows[0][part]:
            if key not in ("id", "before", "after"):
                print(part, key, stats([r[part][key] for r in rows]))
        print("worst", max(rows, key=lambda r: r[part]["rpc"]))
    if label == "node":
        assert all(r["scan"]["pause"] >= 79 and r["scan"]["tick"] >= 79 for r in rows)
    if label == "browser":
        assert all(r["scan"]["js"] >= 79 and r["scan"]["pause"] < 1 for r in rows)


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1]).resolve()
    ref = cell(root / "controls", "node")[0]
    for folder in sys.argv[2:]:
        data = []
        if folder == "controls":
            for name in ("node", "browser"):
                rows = list(orders(root / folder, name, ref))
                report(rows, name)
                data.extend(rows)
        else:
            times = base.read(root / folder / "times.json")
            assert times["identity"] == ref
            for arm in ARMS:
                names = [n for n in times["results"] if n.endswith("-" + arm)]
                print("times", [(n, times["results"][n]) for n in names])
                rows = [r for n in names for r in orders(root / folder, n, ref)]
                report(rows, folder + "/" + arm)
                data.extend(rows)
            if folder != "stock":
                tails(root / folder)
        (root / folder / "rows.json").write_text(json.dumps(data))
