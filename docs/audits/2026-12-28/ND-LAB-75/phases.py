"""Join the worker, driver and CDP windows. No comparison of absolute clocks."""

import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median

from run import cycle

import results71  # isort: skip

base, cell = results71.base, results71.cell

assert cycle.trial.CASES == 32


def span(row):
    return (row[2] - row[1]) / 1e6


def union(parts):
    total = edge = 0
    for a, b in sorted(parts):
        total += max(0, b - max(edge, a))
        edge = max(edge, b)
    return total


def combine(path, worker):
    node = base.read(path / f"node-{worker}.json")
    calls = base.read(path / f"python-{worker}.json")["calls"]
    assert [r[:2] for r in calls] == [r[:2] for r in node["calls"]]
    return calls, {r[0]: r for r in node["calls"]}, node["cdp"]


def measure(spans, trace, start, stop):
    calls, node, cdp = trace
    check = spans[start]
    assert check[0] == "expect_text" and check[3]
    rows = spans[start + 1 : stop]
    waits = [r for r in rows if r[0] == "wait_text_candidate"]
    assert waits and waits[-1][3] and not any(w[3] for w in waits[:-1])
    (fp,) = [r for r in rows if r[0] == "element_fingerprint"]
    assert fp[3] and check[2] <= fp[1]
    wire = [r for r in calls if check[1] / 1e6 <= r[2] <= check[2] / 1e6]
    for wait, rpc in zip(waits, wire, strict=True):
        assert rpc[1] == "waitForSelector"
        assert wait[1] / 1e6 <= rpc[2] <= rpc[3] <= rpc[4] <= wait[2] / 1e6
    (snapshot,) = [r for r in calls if fp[1] / 1e6 <= r[2] <= fp[2] / 1e6]
    assert snapshot[1] == "evaluateExpression" and snapshot[4] <= fp[2] / 1e6
    transport = sum(r[4] - r[2] for r in wire)
    windows = [node[r[0]][2:] for r in wire]
    driver = sum(b - a for a, b in windows)
    assert span(check) >= transport >= driver - 0.01
    commands = [
        (method, s, t, tag)
        for _, method, s, t, tag, err in cdp
        if windows[0][0] <= s < windows[-1][1] and t is not None
    ]
    queries = [(s, t) for method, s, t, tag in commands if tag == "querySelectorAll"]
    evals = [(s, t) for method, s, t, tag in commands if method == "Runtime.evaluate"]
    assert queries and all(t >= s for s, t in queries + evals)
    return dict(
        check=span(check),
        rpc=transport,
        driver=driver,
        outside=transport - driver,
        host=span(check) - transport,
        returned=check[2] / 1e6 - wire[-1][4],
        fingerprint=span(fp),
        attempts=len(waits),
        queries=len(queries),
        query_ms=union(queries),
        eval_ms=union(evals),
        overlaps=int(sum(t - s for s, t in queries) > union(queries) + 0.01),
        late=int(any(t > windows[0][1] for s, t in evals if s < windows[0][1])),
        next_rpc=int(
            len(windows) > 1 and any(t > windows[1][0] for s, t in evals if s < windows[0][1])
        ),
        first=waits[0][4],
    )


def analyze(path, repeat):
    identity, clock, steps = cell(path.parent, path.name)
    workers = {f"gw{i}": combine(path, f"gw{i}") for i in range(4)}
    out = []
    for events in base.attempts(path / "runs" / f"session-{path.name}"):
        number = base.NUMBERS[events[0]["parameters"]["number"]]
        worker = events[0]["worker"]
        spans = base.read(path / f"spans-{number}.json")
        starts, ends, checks = [
            [i for i, r in enumerate(spans) if r[0] == key]
            for key in ("step.start", "step.end", "expect_text")
        ]
        assert len(starts) == len(ends) == 6 and len(checks) == 2 + repeat
        ledger = [e for e in events if e["kind"] == "step.end"]
        for index, label in ((1, "pending"), (4, "saved")):
            assert ledger[index]["fingerprint"]["text"] == label.capitalize()
            begin, end = starts[index], ends[index]
            entry = measure(spans, workers[worker], checks[0 if index == 1 else -1], end)
            assert entry["first"] == 15 or (label == "pending" and entry["first"] == 99)
            entry["emit"] = sum(
                span(row)
                for row in spans[begin : end + 1]
                if row[0] in ("step.start", "step.end", "assertion")
            )
            entry["step"] = ledger[index]["duration_ms"]
            out.append(dict(label=label, worker=worker, number=number, **entry))
        if repeat:
            assert ends[1] < checks[1] < starts[2]
            extra = measure(spans, workers[worker], checks[1], starts[2])
            assert extra["first"] == 15
            out.append(dict(label="again", worker=worker, number=number, **extra))
    assert len(out) == 32 * (2 + repeat)
    return identity, out


def describe(rows):
    for label in ("pending", "again", "saved"):
        part = [r for r in rows if r["label"] == label]
        if not part:
            continue
        print(label, len(part), Counter((r["first"], r["attempts"], r["queries"]) for r in part))
        print(
            {
                k: round(median(r[k] for r in part), 3)
                for k in part[0]
                if k not in ("label", "worker", "number")
            }
        )
        print(
            "overlaps",
            sum(r["overlaps"] for r in part),
            "late",
            sum(r["late"] for r in part),
            "next_rpc",
            sum(r["next_rpc"] for r in part),
        )


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1])
    ref = None
    for name in sys.argv[2:]:
        stamp, data = analyze(root / name, root.name != "probe")
        expected = 99 if name == "window" or name.endswith("-candidate") else 15
        assert all(r["first"] == expected for r in data if r["label"] == "pending")
        if ref is None:
            ref = stamp
        assert stamp == ref
        print(name)
        describe(data)
        (root / name / "phases.json").write_text(json.dumps(data))
