"""Exercise the actual directory reader and both assurance paths on synthetic shards."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from testence import ci
from testence.evidence import EvidenceWriter, events
from testence.export import LoadedRun
from testence.identity import proof_id

MODES = (
    "reuse",
    "exchange",
    "foreign",
    "other-run",
    "opaque",
    "missing",
    "exchange-without-assertion",
    "reuse-without-end",
    "boundary",
    "cross",
)


def canonical(start):
    return proof_id(start["run_id"], start["case_id"], start["variant_id"], start["attempt_id"])


def changed(event, mode, source, partner):
    key = event.get("proof_id")
    if mode.startswith("exchange") and key == partner:
        return event | {"proof_id": source}
    if key != source:
        return event
    kind = event["kind"]
    if mode == "exchange-without-assertion" and kind == "assertion":
        return None
    if mode == "reuse-without-end" and kind == "step.end":
        return None
    if mode == "boundary" and kind not in {"test.start", "test.end"}:
        return event
    if mode == "missing":
        return {k: v for k, v in event.items() if k != "proof_id"}
    if mode == "foreign":
        return event | {"proof_id": "proof-" + "0" * 20}
    if mode == "other-run":
        return event | {"proof_id": canonical(event | {"run_id": "synthetic-other"})}
    if mode == "opaque":
        return event | {"proof_id": "foreign-synthetic"}
    return event | {"proof_id": partner}


def judge(path, plan):
    return tuple(
        ci.evaluate_ci(
            run_dir=path,
            run_id=path.name,
            test_exit=0,
            quality_mode="assurance",
            ui_plan=review,
        )["final_exit"]
        for review in (None, plan)
    )


def replay(shards, original, plan, scratch, name, content):
    """Recreate a controller around synthetic worker output, preserving the original clock."""
    controller = shards["controller"][2]
    (start,) = [e for e in controller if e["kind"] == "run.start"]
    (end,) = [e for e in controller if e["kind"] == "run.end"]
    with TemporaryDirectory(dir=scratch) as out:
        with EvidenceWriter(
            out, original.name, worker="", project_id=start["project_id"]
        ) as writer:
            with patch.object(events, "_utc_now_iso", return_value=start["ts"]):
                writer.emit(
                    "run.start",
                    xdist_dist="each",
                    testence=start["testence"],
                    fingerprint=start["fingerprint"],
                )
            for worker, (file, data, _) in shards.items():
                if worker != "controller":
                    (writer.run_dir / file).write_bytes(content if file == name else data)
            with patch.object(events, "_utc_now_iso", return_value=end["ts"]):
                writer.emit("run.end", run_status="passed", exit_code=0)
        view = LoadedRun.from_directory(writer.run_dir)
        assert not any(e["code"].startswith("manifest") for e in view.integrity_errors)
        assert len(view.tests) == 48 and all(t.status == "passed" for t in view.tests)
        return judge(writer.run_dir, plan)


def audit(root, destination, limit, closed):
    started = perf_counter()
    (original,) = (root / "runs").iterdir()
    plan = root / "plan.json"
    assert judge(original, plan) == (0, 0)
    view = LoadedRun.from_directory(original)
    assert len(view.tests) == 48 and not view.integrity_errors
    assert all(t.status == "passed" and t.assurance == "verified" for t in view.tests)
    path = destination / original.name
    path.mkdir(parents=True, exist_ok=False)
    copyfile(original / "manifest.json", path / "manifest.json")
    shards = {}
    starts = defaultdict(list)
    for file in sorted(original.glob("run*.jsonl")):
        data = file.read_bytes()
        rows = [json.loads(line) for line in data.splitlines()]
        (worker,) = {e["worker"] for e in rows}
        assert worker not in shards
        shards[worker] = file.name, data, rows
        (path / file.name).write_bytes(data)
        for event in rows:
            if event["kind"] == "test.start":
                assert event["proof_id"] == canonical(event)
                starts[worker].append(event)
    assert judge(path, plan) == (0, 0)
    workers = sorted(starts)
    if not closed:
        assert replay(shards, original, plan, destination, "", b"") == (0, 0)
    assert workers == [f"gw{i}" for i in range(4)]
    assert all(len(starts[w]) == 12 for w in workers)
    assert len({e["proof_id"] for group in starts.values() for e in group}) == 48
    assert len({e["nodeid"] for group in starts.values() for e in group}) == 1
    results = defaultdict(Counter)
    for i, worker in enumerate(workers):
        file, data, rows = shards[worker]
        for j, start in enumerate(starts[worker][:limit]):
            sibling = starts[worker][(j + 1) % 12]
            assert sibling["variant_id"] != start["variant_id"]
            (other,) = [
                e for e in starts[workers[(i + 1) % 4]] if e["variant_id"] == start["variant_id"]
            ]
            source = start["proof_id"]
            affected = [e for e in rows if e.get("proof_id") == source]
            counts = Counter(e["kind"] for e in affected)
            assert counts["assertion"] == counts["test.start"] == counts["test.end"] == 1
            assert counts["step.end"] > 0
            for mode in MODES:
                partner = other["proof_id"] if mode == "cross" else sibling["proof_id"]
                probe = [changed(e, mode, source, partner) for e in rows]
                assert probe != rows
                content = "".join(
                    json.dumps(e, ensure_ascii=False) + "\n" for e in probe if e is not None
                ).encode("utf-8")
                if closed:
                    (path / file).write_bytes(content)
                    assert "manifest_digest" in {
                        e["code"] for e in LoadedRun.from_directory(path).integrity_errors
                    }
                    outcome = judge(path, plan)
                else:
                    outcome = replay(shards, original, plan, destination, file, content)
                assert set(outcome) <= {0, ci.QUALITY_FAILURE_EXIT}
                results[mode][outcome] += 1
        if closed:
            (path / file).write_bytes(data)
        assert judge(path, plan) == (0, 0)
    assert judge(original, plan) == (0, 0)
    print("verified", path.name, "before and after", round(perf_counter() - started, 3), flush=True)
    for mode in MODES:
        counts_by_exit = results[mode]
        assert sum(counts_by_exit.values()) == 4 * limit
        print("mode", mode, sorted(counts_by_exit.items()), flush=True)
    missed = sum(n for group in results.values() for outcome, n in group.items() if 0 in outcome)
    print("missed", missed, "of", 4 * limit * len(MODES), flush=True)
    if missed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("green", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--per-worker", type=int, choices=range(1, 13), default=12)
    parser.add_argument("--closed", action="store_true")
    args = parser.parse_args()
    audit(args.green, args.out, args.per_worker, args.closed)
