"""Audit worker and context boundaries across the pilot and every recorded process."""

import json
import sys
from pathlib import Path


def check(dest):
    run = dest / "runs" / f"fresh-{dest.name}"
    cases = set()
    for i in range(4):
        with (run / f"run-gw{i}.jsonl").open(encoding="utf-8") as handle:
            events = [json.loads(line) for line in handle]
        phases = [
            "browser.worker_start",
            "driver.start",
            "browser.launch",
            "context.fresh",
            "context.create",
            "page.create",
            "context.close",
            "browser.worker_close",
            "browser.process_close",
            "driver.stop",
        ]
        rows = [e for e in events if e.get("lifecycle_phase") in phases]
        assert [e["lifecycle_phase"] for e in rows] == phases
        assert all(e["ok"] is True and e["worker"] == f"gw{i}" for e in rows)
        (start,) = [row for row in events if row["kind"] == "test.start"]
        (click,) = [row for row in events if row["kind"] == "step.end" and row.get("step") == "s2"]
        assert click["status"] == "ok" and click["operation"]["method"] == "click"
        assert rows[5]["seq"] < click["seq"] < rows[6]["seq"]
        cases.add(start["test"].split("[")[-1][:-1])
    assert cases == {"reference", "helper", "delayed", "stable"}


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1])
    for name, count, arms in (
        ("pilot", 1, ("base", "nodelay")),
        ("series", 6, ("base", "nodelay")),
        ("pulse", 6, ("base", "check")),
        ("driver", 3, ("",)),
    ):
        for i in range(count):
            for arm in arms:
                path = root / name / (f"p{i}-{arm}" if arm else f"d{i}")
                check(path)
        print(name, count * len(arms), "processes", count * len(arms) * 4, "fresh contexts")
