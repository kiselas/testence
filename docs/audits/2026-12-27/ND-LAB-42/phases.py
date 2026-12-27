"""Report successful UI operations and lifecycle subphases separately from wall time."""

import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from testence.metrics import read_raw_run


def describe(root):
    groups = defaultdict(list)
    workers = 0
    for folder in sorted(root.glob("p?-*/runs/fresh-p?-*")):
        events = read_raw_run(folder)
        assert not any(e["kind"] == "ledger.damage" for e in events)
        seen = set()
        steps = {}
        owners = set()
        fresh = set()
        for e in events:
            kind = e["kind"]
            worker = e.get("worker")
            if kind == "test.start":
                seen.add(worker)
                groups["attempt"].append(1)
            if kind == "test.phase":
                groups["pytest/" + e["phase"]].append(e["duration_ms"])
            if kind == "note" and e.get("text") == "engine lifecycle timing" and e.get("ok"):
                groups["engine/" + e["lifecycle_phase"]].append(e["duration_ms"])
                if e["lifecycle_phase"] == "page.create":
                    if e.get("test"):
                        role = "test"
                        assert worker in owners and e["proof_id"] not in fresh
                        fresh.add(e["proof_id"])
                    else:
                        role = "owner"
                        assert worker not in owners
                        owners.add(worker)
                    groups["page/" + role].append(e["duration_ms"])
                    groups["page/" + role + "/" + folder.parent.parent.name.split("-")[-1]].append(
                        e["duration_ms"]
                    )
            if kind not in ("step.start", "step.end"):
                continue
            key = worker, e["proof_id"], e["step"]
            if kind == "step.start":
                assert key not in steps
                steps[key] = e
                continue
            start = steps.pop(key)
            if e["status"] != "ok":
                continue
            method = (e.get("operation") or {}).get("method")
            if not method:
                assert start["intent"].startswith("open /form/")
                method = "goto"
            groups["step/" + method].append(e["duration_ms"])
        assert len(seen) == 4 and not steps
        assert owners == seen and len(fresh) == 22
        workers += len(seen)
    assert workers == 48 and len(groups.pop("attempt")) == 264
    for name, times in sorted(groups.items()):
        print(
            name,
            len(times),
            round(sum(times) / 1000, 3),
            round(statistics.median(times), 2),
            sorted(times)[math.ceil(0.95 * len(times)) - 1],
            max(times),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    describe(Path(sys.argv[1]))
