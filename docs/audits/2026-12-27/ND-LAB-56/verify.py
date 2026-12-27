"""Join the catalog receipts, worker ledgers, fixture contract and paired process clocks."""

import hashlib
import json
import math
import sys
from copy import deepcopy
from pathlib import Path
from statistics import median

from cycle import MODES, PAIRS, SIZES, N, catalog, order

from testence.timing import compare

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ND-LAB-54"))
from controls import verify as reject_damaged_orders  # noqa: E402
from proof import inspect, read_raw_run  # noqa: E402


def fp(tag, text, *, role=None, testid=None, element_id=None):
    return dict(
        tag=tag, role=role, id=element_id, classes=[], text=text, testid=testid, ariaLabel=None
    )


DISHES = (12, 54, 93)
BUTTONS = [
    [f"#catalog > .dish{dish} > button", fp("button", f"Add {dish}", role="button")]
    for dish in DISHES
]
EXPECTED = [
    None,
    fp("output", "Pending", testid="message"),
    fp("output", "Empty", testid="selection"),
    fp("input", "", role="textbox"),
    *(b[1] for b in BUTTONS),
    fp("output", "12,54,93", testid="selection"),
    fp("button", "Save", role="button", element_id="save"),
    fp("output", "Saved", testid="message"),
]


def check_reads(info, mode, ends, count):
    assert info["mode"] == mode and info["receipts"] == BUTTONS * count
    assert len(info["durations"]) == count * 3
    assert all(type(v) in (float, int) and math.isfinite(v) and v > 0 for v in info["durations"])
    assert [row.get("fingerprint") for row in ends] == EXPECTED * count
    measured = [row["duration_ms"] for row in ends if row["step"] in ("s5", "s6", "s7")]
    assert all(x <= y + 0.1 for x, y in zip(info["durations"], measured, strict=True))


def corrupt(info, mode, ends, count):
    for fault in ("omit", "duplicate", "swap", "other id", "stale UI", "bad time", "mode"):
        copy = deepcopy(info)
        rows = deepcopy(ends)
        records = copy["receipts"]
        if fault == "omit":
            records.pop()
        elif fault == "duplicate":
            records[2] = records[1]
        elif fault == "swap":
            records[0], records[2] = records[2], records[0]
        elif fault == "other id":
            rows[4]["fingerprint"]["id"] = "other"
        elif fault == "stale UI":
            rows[9]["fingerprint"] = rows[1]["fingerprint"]
        elif fault == "bad time":
            copy["durations"][0] = rows[4]["duration_ms"] + 1
        else:
            copy["mode"] = "scan" if mode == "capture" else "capture"
        try:
            check_reads(copy, mode, rows, count)
        except AssertionError:
            print("rejected", mode, fault)
        else:
            raise AssertionError(f"accepted {mode} {fault}")
    check_reads(info, mode, ends, count)


def cell(path, size, mode, negative):
    assert (path / "catalog.sha256").read_text() == hashlib.sha256(
        catalog(size).encode()
    ).hexdigest()
    rows, metrics, work, timing = inspect(path, N, "full")
    if negative:
        reject_damaged_orders(path, "full")
    events = read_raw_run(path / "runs" / ("session-" + path.name))
    reads = []
    assert len(list(path.glob("*.reads"))) == 4
    for i in range(4):
        worker = f"gw{i}"
        local = [r for r in rows if r["worker"] == worker]
        ends = [e for e in events if e["kind"] == "step.end" and e["worker"] == worker]
        info = json.loads((path / (worker + ".reads")).read_bytes())
        assert len(local) > 0
        check_reads(info, mode, ends, len(local))
        if negative and i == 0:
            corrupt(info, mode, ends, len(local))
        for j, r in enumerate(local):
            values = info["durations"][j * 3 : j * 3 + 3]
            r["css"] = sum(r["buttons"][:3])
            r["reads"] = sum(values)
            reads.extend(values)
    assert len(reads) == N * 3
    cold = [r for r in rows if r["position"] == 1]
    warm = [r for r in rows if r["position"] > 1]
    assert len(warm) == N - 4
    data = dict(through=metrics["through"], read=median(reads), read_sum=sum(reads))
    for label, block in (("cold", cold), ("warm", warm)):
        for name in ("reads", "css", "clicks", "attempt"):
            data[label + "_" + name] = median(r[name] for r in block)
    return data, work, timing


def report(root):
    times = json.loads((root / "times.json").read_bytes())
    assert list(times) == [
        f"p{i}-{size}-{mode}"
        for i in range(PAIRS)
        for size in SIZES[:: (-1 if i % 2 else 1)]
        for mode in order(i, size)
    ]
    assert all(math.isfinite(x) and x > 0 for x in times.values())
    signature = None
    samples = {}
    for size in SIZES:
        pairs = []
        for i in range(PAIRS):
            pair = {}
            reports = []
            for mode in MODES:
                path = root / f"p{i}-{size}-{mode}"
                data, work, timing = cell(path, size, mode, i == 0)
                if signature is None:
                    signature = work
                assert signature == work
                reports.append(timing)
                data["wall"] = times[path.name] * 1000
                pair[mode] = data
            comparison = compare(*reports)["workload"]
            assert comparison["wall_change_pct"] is not None, comparison["differences"]
            pairs.append(pair)
        samples[size] = pairs
        for key in (
            "wall",
            "through",
            "read",
            "read_sum",
            "cold_reads",
            "warm_reads",
            "cold_css",
            "warm_css",
            "warm_attempt",
        ):
            a, b = [[r[mode][key] for r in pairs] for mode in MODES]
            d = [x - y for x, y in zip(a, b, strict=True)]
            print(
                size,
                key,
                *(round(median(v), 3) for v in (a, b, d)),
                sum(t > 0 for t in d),
                "deltas",
                [round(t, 3) for t in d],
            )
    (root / "summary.json").write_text(json.dumps(samples, indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    report(Path(sys.argv[1]))
