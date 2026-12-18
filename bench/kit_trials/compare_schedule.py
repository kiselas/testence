"""Compare four-worker ordering on one immutable, already prepared kits.ui project.

Use a successful, local proof.py reference run with its original loopback origin
available. Every arm receives the same recorded history for the corresponding
phase. Run only on trusted locally generated synthetic workspaces.
"""

import argparse
import functools
import hashlib
import json
import os
import shutil
import threading
from pathlib import Path
from urllib.parse import urlsplit

from cases import CASES
from proof import run_phase, write_json
from server import Handler, LoopbackHTTPServer

from testence.metrics import load_run
from testence.schedule import durations_from_history
from testence.timing_aggregate import load_aggregate


def verify(row):
    assert row["ok"] and not row["errors"] and len(row["cases"]) == 24
    path = Path(row["run_dir"])
    events = load_run(path)
    report = load_aggregate(path)
    assert report["attempts"] == 24 and len(report["workers"]) == 4 and not report["issues"]
    assert not any(w["repeated_attempts"] for w in report["workers"])
    ends = [e for e in events if e["kind"] == "test.end"]
    assert len(ends) == 24
    ids = sorted(
        (
            e["nodeid"],
            e["case_id"],
            e["variant_id"],
            e["plan_digest"],
            e["test_digest"],
            e["status"],
            e.get("error_kind"),
        )
        for e in ends
    )
    packs = set()
    for e in ends:
        if row["phase"] == "defect":
            assert e["error_kind"] == "assertion" and e["phase"] == "call"
            pack = (path / e["pack"]).resolve()
            assert pack.is_relative_to(path.resolve())
            data = json.loads((pack / "pack.json").read_text(encoding="utf-8"))
            assert all(data[k] == e[k] for k in ("case_id", "variant_id", "proof_id", "run_id"))
            assert (pack / "manifest.json").is_file()
            packs.add(pack)
    assert len(packs) == (24 if row["phase"] == "defect" else 0)
    return {
        "id": row["run_id"],
        "phase": row["phase"],
        "seconds": row["seconds"],
        "exit": row["returncode"],
        "signature": hashlib.sha256(json.dumps(ids).encode()).hexdigest(),
        "packs": len(packs),
        "finish_gap_ms": max(w["finished_before_last_ms"] for w in report["workers"]),
        "outside_attempt_ms": report["outside_attempt_ms"],
        "max_worker_ms": max(w["attempt_ms"] for w in report["workers"]),
        "attempts": report["attempts"],
    }


def compare(args, url):
    original = json.loads((args.baseline / "result.json").read_text(encoding="utf-8"))
    assert original["ok"] and [r["phase"] for r in original["runs"]] == [
        "healthy",
        "defect",
        "restored",
    ]
    rows = [verify(row) for row in original["runs"]]
    result = {"default": rows}
    write_json(args.out / "result.json", result)
    for arm in ("longest-first", "balanced"):
        os.environ["PYTEST_ADDOPTS"] = f"-n 4 --dist loadgroup --testence-schedule {arm}"
        result[arm] = []
        for row, reference in zip(original["runs"], rows, strict=True):
            phase = row["phase"]
            out = args.out / arm / phase
            seed = out / "runs" / row["run_id"]
            seed.mkdir(parents=True)
            for ledger in Path(row["run_dir"]).glob("run*.jsonl"):
                shutil.copyfile(ledger, seed / ledger.name)
            history = durations_from_history(seed.parent)
            assert len(history) == 24
            trial = run_phase(out, args.baseline / "project", url, CASES, phase)
            write_json(out / "inspection.json", trial)
            checked = verify(trial)
            assert checked["signature"] == reference["signature"]
            assert set(history) == {
                e["nodeid"] for e in load_run(Path(trial["run_dir"])) if e["kind"] == "test.end"
            }
            result[arm].append(checked)
            write_json(args.out / "result.json", result)
            print(arm, phase, checked["id"], checked["seconds"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.baseline = args.baseline.resolve()
    args.out = args.out.resolve()
    args.out.mkdir(exist_ok=False, parents=True)
    config = json.loads((args.baseline / "project/testence.json").read_text(encoding="utf-8"))
    url = config["base_url"]
    target = urlsplit(url)
    assert target.hostname == "127.0.0.1" and target.port
    assert (args.dist / "index.html").is_file() and (args.dist / "stale/index.html").is_file()
    with LoopbackHTTPServer(
        ("127.0.0.1", target.port), functools.partial(Handler, directory=str(args.dist.resolve()))
    ) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            compare(args, url)
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
