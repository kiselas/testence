"""Audit one owned Chromium shutdown without exporting driver logs or process IDs."""

import argparse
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


def split(node, host, guests=0, *, browser_only=False):
    """Only spans are comparable. Node and Python use independent clocks."""
    assert [row[0] for row in host] == list(STEPS[1:] if browser_only else STEPS)
    assert all(type(v) is int and v >= 0 for row in host for v in row[1:])
    assert all(len(row) == 4 and row[1] > 0 for row in host)
    if not browser_only:
        assert host[0][2] >= 2 and host[0][3] >= 2
    process, driver = host[-2:]
    assert process[2] >= 2 and process[3] == driver[2] == 1 and driver[3] == 0
    count = guests + 1
    assert len(node) == 9 * count + 1
    assert all(len(row) == 2 and type(row[1]) is int and row[1] > 0 for row in node)
    assert all(a[1] <= b[1] for a, b in zip(node, node[1:], strict=False))
    assert all(name == "spawn" for name, _ in node[:count])
    assert node[-1][0] == "driver"
    # Two independent guests leave serially before the manager. Reject overlap.
    segments = [browser(node[i : i + 8]) for i in range(count, len(node) - 1, 8)]
    owner = segments.pop()
    total = process[1]
    residual = total - sum(owner.values())
    assert residual >= 0
    return {
        "total": total,
        **owner,
        "residual": residual,
        "driver": driver[1],
        "guests": sum(sum(part.values()) for part in segments),
    }


def audit(folder, ledger, guests=0, *, browser_only=False):
    host = load(folder / "host.json")
    node = load(folder / "node.json")
    assert [row[0] for row in ledger] == list(STEPS[1:] if browser_only else STEPS)
    for (_, duration, ok), (_, ns, _, _) in zip(ledger, host, strict=True):
        assert ok is True and 0 < duration <= ns / 1e6 + 0.051
    spans = split(node, host, guests, browser_only=browser_only)
    assert (
        sum(spans[k] for k in ("dispatch", "exit", "pipes", "cleanup", "residual"))
        == spans["total"]
    )
    print(folder.name, {k: round(v / 1e6, 3) for k, v in spans.items()}, [r[3] for r in host])
    return spans


def field(output, suite, *, browser_only=False):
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
        if browser_only:
            for phase in ("context.create", "page.create", "context.configure", "context.close"):
                (event,) = [e for e in events if e.get("lifecycle_phase") == phase]
                assert event["test"] and event["ok"] is True
        audit(folder, rows, guests=2, browser_only=browser_only)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("suite", type=Path)
    parser.add_argument("--browser-only", action="store_true")
    args = parser.parse_args()
    field(args.output.resolve(), args.suite.resolve(), browser_only=args.browser_only)
