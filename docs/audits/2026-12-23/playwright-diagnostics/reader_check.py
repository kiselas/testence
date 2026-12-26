"""Check fixture-level clocks against the independent step clock and ledger."""

import json
import sys
from copy import deepcopy
from pathlib import Path
from statistics import median

from step_clock_check import ms, validate

from testence.evidence import read_serial_ledger


def positive(*values):
    assert all(type(v) is int and v > 0 for v in values)


def account(data, early, mode, db, remaining):
    assert data["pending"] == 0 and data["mode"] == mode and mode in {"fresh", "session"}
    positive(data["stop"])
    assert len(data["readers"]) == 24 and len(remaining) == len(data["qr"]) == 14
    if early is not None:
        assert len(early) == 24
    first = []
    rest = []
    base = []
    end = []
    lead = []
    for i, row in enumerate(data["readers"]):
        positive(row["start"], row["seed"], row["offset"], row["stop"], row["lifetime"])
        base.append(row["seed"] + row["start"] + row["offset"])
        end.append(row["stop"])
        last = 0
        assert row["calls"]
        for j, (at, duration) in enumerate(row["calls"]):
            positive(at, duration)
            assert last <= at < at + duration <= row["lifetime"]
            last = at + duration
            (rest if j else first).append(duration)
        lead.append(row["calls"][0][0])
        if early is not None:
            start, seed, borrowed = early[i]
            positive(start, seed, borrowed)
            assert seed <= borrowed and 0 <= row["seed"] - (start + seed) < 10_000_000
            assert borrowed + start <= base[-1]
    assert len(first) == 24 and len(rest) == 126
    assert sum(n for n, _, _ in db) == len(first) + len(rest)
    assert not any(errors for _, _, errors in db)
    gap = sum(ns for _, ns, _ in db) - sum(first) - sum(rest)
    assert 0 <= gap < 50_000_000, gap
    qr = []
    for (duration, ok), limit in zip(data["qr"], remaining, strict=True):
        positive(duration)
        assert ok is True and duration <= limit
        qr.append(duration)
    parts = dict(
        setup=sum(base), first=sum(first), rest=sum(rest), close=sum(end), qr=sum(qr) + data["stop"]
    )
    return dict(
        **parts,
        total=sum(parts.values()),
        first_median=median(first),
        rest_median=median(rest),
        begin_delay=median(lead),
        db_gap=gap,
        qr_first=qr[0],
        qr_rest=median(qr[1:]),
        qr_stop=data["stop"],
    )


def controls(data, early, mode, db, remaining):
    def mutate(path, value):
        broken = deepcopy(data)
        parent = broken
        for key in path[:-1]:
            parent = parent[key]
        parent[path[-1]] = value
        return broken

    faults = [
        mutate(["mode"], "other"),
        mutate(["pending"], 1),
        mutate(["readers"], data["readers"][1:]),
        mutate(["readers", 0, "calls"], []),
        mutate(["readers", 0, "calls", 0, 0], -1),
        mutate(["readers", 0, "lifetime"], 1),
        mutate(["readers", 0, "stop"], False),
        mutate(["qr", 0, 1], False),
        mutate(["qr", 0, 0], remaining[0] + 1),
        mutate(["qr"], data["qr"][:-1]),
    ]
    cases = [(broken, early, db) for broken in faults]
    cases.append((data, early, db[:-1]))
    cases.append((data, early, db + [[0, 100000000, 0]]))
    if early is not None:
        cases.append((data, early[1:], db))
        cases.append((data, [[1, 2, 1], *early[1:]], db))
    for sample, variant, observed in cases:
        try:
            account(sample, variant, mode, observed, remaining)
        except AssertionError:
            continue
        raise AssertionError("Corrupt reader sample accepted")
    return len(cases)


def run(suite, z, tag, mode, start):
    name = f"s8295-ch{tag}-pairedcss"
    folder = z / f"s8295-ch{tag}" / name
    events = list(read_serial_ledger(suite / "runs" / name))
    records = validate(events, json.loads((folder / "step-clock.json").read_bytes()))
    db = [r[2]["db"] for r in records if "db" in r[2]]
    outside = json.loads((folder / "outside-clock.json").read_bytes())["db"]
    assert sum(n for n, _, _ in db) == 93 and outside[0] == 57
    db.append(outside)
    remaining = [r[3] for r in records if "screenshot" in r[2]]
    invitations = [
        e for e in events if e["kind"] == "assertion" and e["assertion_id"].endswith(".invitation")
    ]
    assert len(invitations) == 14 and all(e["outcome"] == "passed" for e in invitations)
    data = json.loads((folder / "reader-clock.json").read_bytes())
    port = json.loads((folder / "port-ready.json").read_bytes())
    assert len(port) == 3 and all(
        not injected and ok and 0 < ms < 15000 for injected, _, ok, ms in port
    )
    path = folder / "early-reader.json"
    assert start in {"early", "normal"} and path.exists() == (start == "early")
    early = json.loads(path.read_bytes()) if path.exists() else None
    parts = account(data, early, mode, db, remaining)
    n = controls(data, early, mode, db, remaining)
    print(tag, mode, start, "ms", {k: ms(v) for k, v in parts.items()})
    print("controls", n, "counts", [len(r["calls"]) for r in data["readers"]])
    print("outside", ms(outside[1]), "actual denials", sum(row[1] for row in port))
    return [len(r["calls"]) for r in data["readers"]]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    profiles = [run(Path(sys.argv[1]), Path(sys.argv[2]), *arg.split(":")) for arg in sys.argv[3:]]
    assert profiles and all(profile == profiles[0] for profile in profiles)
