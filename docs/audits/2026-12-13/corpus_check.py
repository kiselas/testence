"""Audit the underlying execution statuses separately from the benchmark's score."""

import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "bench" / "corpus"))
from items import CLAIMS, ITEMS  # noqa: E402


def analyze(arm):
    records = json.loads((arm / "result.json").read_text(encoding="utf-8"))["records"]
    runs = {r["run_dir"]: r for r in records}
    expected = {f"{item.id}-{i}" for item in ITEMS for i in range(1, 4)}
    if set(runs) != expected or len(records) != len(expected):
        raise ValueError(f"{arm.name}: missing, extra or duplicate runs")
    by_name = {v: k for k, v in CLAIMS.items()}
    statuses = Counter()
    broken = []
    no_claim = 0
    durations = defaultdict(list)
    launches = []
    signatures = defaultdict(set)
    score = Counter()
    collateral = Counter()
    errors = []
    for item in ITEMS:
        for i in range(1, 4):
            run_id = f"{item.id}-{i}"
            record = runs[run_id]
            path = arm / "runs" / "corpus" / run_id / "run.jsonl"
            events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            ends = [e for e in events if e["kind"] == "test.end"]
            closes = [e for e in events if e["kind"] == "run.end"]
            seen = Counter(e["test"].split("::")[-1] for e in ends)
            if seen != Counter(CLAIMS.values()) or len(closes) != 1:
                errors.append(run_id)
                continue
            failed = []
            for end in ends:
                status = end["status"]
                statuses[status] += 1
                no_claim += not end.get("claims")
                name = end["test"]
                phases = [
                    (e["phase"], e["status"])
                    for e in events
                    if e["kind"] == "test.phase" and e["test"] == name
                ]
                if status not in {"passed", "failed"} or phases != [
                    ("setup", "passed"),
                    ("call", status),
                    ("teardown", "passed"),
                ]:
                    broken.append([run_id, name, status, phases])
                if status == "failed":
                    failed.append(by_name[name.split("::")[-1]])
            signatures[item.id].add(tuple(sorted(failed)))
            if (
                not record["complete"]
                or sorted(failed) != record["failed_claims"]
                or bool(failed) != item.expect_failure
                or not set(item.expect_claims).issubset(failed)
                or (item.expect_heal and not record.get("heal_proposed"))
                or closes[0]["run_status"] != ("failed" if failed else "passed")
            ):
                errors.append(run_id)
            group = "defect" if item.stratum else ("drift" if item.expect_failure else "control")
            score[f"{group}_runs"] += 1
            score[f"{group}_red"] += int(bool(failed))
            collateral.update(set(failed) - set(item.expect_claims))
            durations[item.id].append(closes[0]["duration_ms"])
            if item.id == "healthy":
                launches.extend(
                    e["duration_ms"] for e in events if e.get("lifecycle_phase") == "browser.start"
                )
    return dict(
        statuses=statuses,
        unbound_tests=no_claim,
        bad_phases=broken,
        mismatches=errors,
        score=score,
        collateral=collateral,
        unstable=[key for key, values in signatures.items() if len(values) != 1],
        signatures={k: [list(v) for v in sorted(s)] for k, s in signatures.items()},
        session_ms=durations,
        healthy_start_pct=round(100 * sum(launches) / sum(durations["healthy"]), 1),
        healthy_start_p50_ms=statistics.median(launches),
    )


def main():
    root = Path(sys.argv[1])
    results = {name: analyze(root / name) for name in ("old", "new")}
    print(json.dumps(results, indent=2))
    return int(
        any(r["bad_phases"] or r["mismatches"] or r["unstable"] for r in results.values())
        or results["old"]["signatures"] != results["new"]["signatures"]
    )


if __name__ == "__main__":
    sys.exit(main())
