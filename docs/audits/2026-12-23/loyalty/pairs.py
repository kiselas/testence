"""Cross-check paired NextDish registry runs from tests_e2e/testence."""

import argparse
import json
from pathlib import Path
from statistics import median

from preflight import readiness_config, receipt_digests
from registry import HERE, REGISTRY, bindings, catalog, inventory
from stand.plan_scope import COMMON, LOCAL_HTTP


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def observations(report: dict) -> dict:
    return {row["id"]: (row["type"], row["ok"], row["detail"]) for row in report["checks"]}


def compare(groups: dict, config: dict, full: Path, scoped: Path) -> int:
    left = receipt_digests(groups, full, HERE)
    right = receipt_digests(groups, scoped, HERE, scoped=True)
    require(left == right, "Digest mismatch")
    count = 0
    covered = set()
    for name in groups:
        stem = Path(name).stem
        a, b = [read(folder / f"{stem}-prepare.json") for folder in (full, scoped)]
        fields = (
            "schema",
            "status",
            "plan",
            "profile",
            "backend",
            "capabilities",
            "oracle_adapters",
            "summary",
            "fixes",
        )
        require(all(a[key] == b[key] for key in fields), f"Plan mismatch {name}")
        expected = set(COMMON)
        for before, after in zip(a["scenarios"], b["scenarios"], strict=True):
            required = set(config["scenarios"][before["id"]])
            expected.update(required)
            require(required == set(before["checks"]), f"Wrong full set {name}")
            require({**before, "checks": after["checks"]} == after, f"Scenario mismatch {name}")
            require(set(after["checks"]) == required.union(COMMON), f"Lost prerequisite {name}")
        old = observations(a)
        new = observations(b)
        require(all(row[1] for row in old.values()), f"Unhealthy control {name}")
        require(
            list(new) == [key for key in old if key in expected], f"Order or scope mismatch {name}"
        )
        require(new == {key: old[key] for key in expected}, f"Observation mismatch {name}")
        count += len(new)
        covered.update(new)
    require(covered == set(COMMON + LOCAL_HTTP), "Batch omitted one or more probes")
    return count


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pairs", type=Path)
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.pairs.read_text(encoding="utf-8-sig").splitlines()]
    require(
        len(rows) == 10 and len({row["id"] for row in rows}) == 10, "Expected five unique pairs"
    )
    groups = bindings(inventory(catalog(REGISTRY)))
    config = readiness_config(HERE)
    gains = []
    for index in range(0, 10, 2):
        a, b = sorted(rows[index : index + 2], key=lambda row: row["scoped"])
        require(a["scoped"] is False and b["scoped"] is True, "Missing comparison")
        paths = [HERE / ".local" / f"nd058-{row['id']}-readiness" for row in (a, b)]
        count = compare(groups, config, *paths)
        require(count == b["http"] + b["env"], "Timing record mismatch")
        gains.append(100 * (1 - b["ms"] / a["ms"]))
        print(a["id"], b["id"], count, round(gains[-1], 2))
    print("median paired improvement %", round(median(gains), 2))
    for mode in (False, True):
        times = [r["ms"] for r in rows if r["scoped"] == mode]
        print("scoped", mode, "median ms", median(times))


if __name__ == "__main__":
    main()
