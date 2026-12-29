"""Audit missing worker/variant pairs in a local four-worker browser run."""

import argparse
from collections import Counter
from pathlib import Path
from time import perf_counter

from live import HOOK, PLAN, SETTINGS, SOURCE, check_observations, expected, run, variant, write

from testence.evidence.reader import read_run_ledgers
from testence.evidence.reconcile import reconcile_events
from testence.export import LoadedRun

WIDTHS = list(range(300, 312))
WORKERS = {f"gw{i}" for i in range(4)}


def launch(root, mode):
    root.mkdir()
    write(root / "expected.json", expected(WIDTHS))
    write(root / "widths.json", WIDTHS)
    write(root / "plan.json", PLAN)
    write(root / "testence.json", SETTINGS)
    (root / "test_session_forms.py").write_text(SOURCE, encoding="utf-8")
    (root / "conftest.py").write_text(HOOK, encoding="utf-8")
    start = perf_counter()
    code, output = run(
        root, "--testence-headless", "--testence-browser-reuse", "--dist", mode, workers=4
    )
    (root / "pytest.log").write_text(output, encoding="utf-8")
    print("launch", mode, code, round(perf_counter() - start, 3), flush=True)
    assert code == 0
    assert (root / "inventory-read").is_file()


def audit(root, mode):
    (path,) = (root / "runs").iterdir()
    raw = read_run_ledgers(path)
    starts = [e for e in raw if e["kind"] == "test.start"]
    expected_ids = {variant(w) for w in WIDTHS}
    count = len(WIDTHS) * (4 if mode == "each" else 1)
    assert len(starts) == count and len({e["test"] for e in starts}) == 1
    assert {e["worker"] for e in starts} == WORKERS
    assert Counter(e["variant_id"] for e in starts) == Counter(
        {v: count // 12 for v in expected_ids}
    )
    if mode == "each":
        assert {(e["worker"], e["variant_id"]) for e in starts} == {
            (w, v) for w in WORKERS for v in expected_ids
        }
    assert Counter(
        e["proof_id"]
        for e in raw
        if e["kind"] == "step.end"
        and e.get("operation", {}).get("method") == "click"
        and e["status"] == "ok"
    ) == Counter(e["proof_id"] for e in starts)
    check_observations(raw, False)
    run_view = LoadedRun.from_events(raw, path)
    assert not run_view.integrity_errors and run_view.run_status == "passed"
    assert len(run_view.tests) == count and all(
        t.status == "passed" and t.assurance == "verified" for t in run_view.tests
    )
    print("verified", path.name, mode, count, "bindings", flush=True)
    detected = green = 0
    for start in starts:
        events = [e for e in raw if e.get("proof_id") != start["proof_id"]]
        projection = reconcile_events(events)
        final = projection[-1]
        missing = [e for e in projection if e.get("status") == "not_run"]
        green += int(final["run_status"] == "passed")
        detected += int(
            final["run_status"] == "incomplete"
            and final["not_run"] == len(missing) == 1
            and final["passed"] == count - 1
            and missing[0]["variant_id"] == start["variant_id"]
            and (mode != "each" or missing[0].get("worker") == start["worker"])
        )
    print("detected", detected, "of", count, "false passes", green, flush=True)
    assert detected == count and green == 0
    inventories = [e for e in raw if e["kind"] == "collection.end"]
    assert len(inventories) == 4 and {e["worker"] for e in inventories} == WORKERS
    assert all(e["xdist_dist"] == mode and e["xdist_workers"] == 4 for e in inventories)
    assert {e["xdist_dist"] for e in raw if e["kind"] == "run.start"} == {mode}
    if mode == "each":
        for worker in sorted(WORKERS):
            without = [e for e in raw if e.get("worker") != worker]
            partial = [e for e in raw if e.get("worker") != worker or e["kind"] != "collection.end"]
            for damaged in (without, partial):
                view = LoadedRun.from_events(damaged, path)
                assert view.run_status == "incomplete"
                assert "each_count" in {i["code"] for i in view.integrity_errors}
        print("verified 4 lost shards and 4 lost inventories")
        # Older ledgers contain no dispatch contract. Keep their recorded
        # outcomes without inventing a mode from their number or the names.
        old = [
            {k: v for k, v in e.items() if k not in ("xdist_dist", "xdist_workers")} for e in raw
        ]
        view = LoadedRun.from_events(old, path)
        assert view.run_status == "passed" and len(view.tests) == count
        assert not view.integrity_errors
        print("verified historical each", count)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("mode", choices=("each", "load"))
    parser.add_argument("--read", action="store_true")
    args = parser.parse_args()
    if not args.read:
        launch(args.out, args.mode)
    audit(args.out, args.mode)
