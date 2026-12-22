"""Audit completed local readiness receipts without dropping, reusing or changing any probe."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from preflight import check_pair, readiness_config
from registry import bindings, catalog, inventory

from testence.contracts import load_plan


def costs(root: Path, folder: Path) -> dict:
    config = readiness_config(root)
    groups = bindings(inventory(catalog(root.parents[1] / "docs/testcases/suites")))
    counts: Counter[str] = Counter()
    times: Counter[str] = Counter()
    for name, ids in groups.items():
        current = load_plan(root / "specs" / name).summary()
        plan = Path(name).stem
        saved = json.loads((folder / f"{plan}-validate.json").read_text(encoding="utf-8"))
        report = json.loads((folder / f"{plan}-prepare.json").read_text(encoding="utf-8"))
        digest = check_pair(name, ids, saved, report, config)
        if current["digest"] != digest:
            msg = "Stale plan digest"
            raise ValueError(msg)
        used = {item for case in report["scenarios"] for item in case["checks"]}
        for check in report["checks"]:
            key = check["type"] + ("_mapped" if check["id"] in used else "_other")
            counts[key] += 1
            times[key] += check["duration_ms"]
    return {
        "plans": len(groups),
        "scenarios": sum(map(len, groups.values())),
        "counts": dict(counts),
        "ms": {k: round(v, 1) for k, v in times.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    sys.stdout.write(json.dumps(costs(Path.cwd(), args.folder)) + "\n")
