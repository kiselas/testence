"""Audit one owned Chromium shutdown without exporting driver logs or process IDs."""

import sys
from pathlib import Path

from bundle_compare import load
from module_replay import TRIALS

from testence.evidence import read_serial_ledger

STEPS = ("context.close", "browser.process_close", "driver.stop")


def browser(rows):
    events = dict(rows)
    assert len(events) == len(rows) == 8
    assert set(events) == {
        "request",
        "dispatch",
        "exit",
        "close",
        "profile",
        "artifacts",
        "profile.removed",
        "artifacts.removed",
    }
    assert events["request"] <= events["dispatch"] < events["exit"] <= events["close"]
    for directory in ("artifacts", "profile"):
        assert events["close"] <= events[directory] < events[directory + ".removed"]
    done = max(events["profile.removed"], events["artifacts.removed"])
    return {
        "dispatch": events["dispatch"] - events["request"],
        "exit": events["exit"] - events["dispatch"],
        "pipes": events["close"] - events["exit"],
        "cleanup": done - events["close"],
    }


def split(node, host, guests=0):
    """Only spans are comparable. Node and Python use independent clocks."""
    assert [row[0] for row in host] == list(STEPS)
    assert all(type(v) is int and v >= 0 for row in host for v in row[1:])
    assert all(len(row) == 4 and row[1] > 0 for row in host)
    assert host[0][2] >= 2 and host[0][3] >= 2 and host[1][2] >= 2
    assert host[1][3] == host[2][2] == 1 and host[2][3] == 0
    count = guests + 1
    assert len(node) == 9 * count + 1
    assert all(len(row) == 2 and type(row[1]) is int and row[1] > 0 for row in node)
    assert all(a[1] <= b[1] for a, b in zip(node, node[1:], strict=False))
    assert all(name == "spawn" for name, _ in node[:count])
    assert node[-1][0] == "driver"
    # Two independent guests leave serially before the manager. Reject overlap.
    segments = [browser(node[i : i + 8]) for i in range(count, len(node) - 1, 8)]
    owner = segments.pop()
    total = host[1][1]
    residual = total - sum(owner.values())
    assert residual >= 0
    return {
        "total": total,
        **owner,
        "residual": residual,
        "driver": host[2][1],
        "guests": sum(sum(part.values()) for part in segments),
    }


def audit(folder, ledger, guests=0):
    host = load(folder / "host.json")
    node = load(folder / "node.json")
    assert [row[0] for row in ledger] == list(STEPS)
    for (_, duration, ok), (_, ns, _, _) in zip(ledger, host, strict=True):
        assert ok is True and 0 < duration <= ns / 1e6 + 0.051
    spans = split(node, host, guests)
    assert (
        sum(spans[k] for k in ("dispatch", "exit", "pipes", "cleanup", "residual"))
        == spans["total"]
    )
    print(folder.name, {k: round(v / 1e6, 3) for k, v in spans.items()}, [r[3] for r in host])
    return spans


def field(output, suite):
    from deadline_field import verify

    verify(suite, output)
    for trial in TRIALS:
        folder = output / (output.name + "-" + trial)
        events = list(read_serial_ledger(suite / "runs" / folder.name))
        assert not any(e.get("lifecycle_phase") == "close.deadline_exceeded" for e in events)
        rows = [
            (e["lifecycle_phase"], e["duration_ms"], e["ok"])
            for e in events
            if e.get("nested_in") == "browser.worker_close" and e.get("lifecycle_phase") in STEPS
        ]
        audit(folder, rows, guests=2)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    field(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
