"""S8-351. Split retry markers between workers of a synthetic S8-286 archive."""

import argparse
import hashlib
import json
import shutil
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from testence.ci import QUALITY_FAILURE_EXIT, evaluate_ci
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.ui_policy import ui_plan_errors

WORKERS = ("gw0", "gw1", "gw2", "gw3")


def write_sample(root, directory, source, target, missing, variant):
    # Simulate what the controller would checkpoint for the synthetic workers.
    # A missing shard is lost after that checkpoint. The archive is read-only.
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    shutil.copyfile(root / "run.jsonl", directory / "run.jsonl")
    selected = set()
    for worker in WORKERS:
        if worker == missing:
            continue
        name = f"run-{worker}.jsonl"
        if worker not in (source, target):
            shutil.copyfile(root / name, directory / name)
            continue
        rows = [json.loads(line) for line in (root / name).read_text(encoding="utf-8").splitlines()]
        end = [x for x in rows if x["kind"] == "test.end"][variant]
        assert end["status"] == "passed" and end["worker"] == worker
        selected.add(end["variant_id"])
        if worker == source:
            end.update(rerun=True, status="failed")
        if worker == target:
            end.update(retries=1, flaky=True)
        data = "".join(json.dumps(x) + "\n" for x in rows).encode("utf-8")
        (directory / name).write_bytes(data)
        (ledger,) = [entry for entry in manifest["ledgers"] if entry["path"] == name]
        ledger.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    assert len(selected) == int(bool(target))
    (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def check(root, source=None, target=None, missing=None, variant=0):
    with TemporaryDirectory() as tmp:
        directory = Path(tmp) / root.name
        directory.mkdir()
        plan_path = root.parent.parent / "plan.json"
        write_sample(root, directory, source, target, missing, variant)
        run = LoadedRun.from_directory(directory)
        issues = ui_plan_errors(run, load_plan(plan_path))
        exits = [
            evaluate_ci(
                run_dir=directory,
                run_id=directory.name,
                test_exit=0,
                quality_mode=mode,
                ui_plan=plan,
            )["final_exit"]
            for mode, plan in [("execution", None), ("assurance", None), ("assurance", plan_path)]
        ]
        codes = {x["code"] for x in run.integrity_errors}
        failed = source is not None and source != missing
        # Only the worker claiming the orphan success has a bad count.
        # The next selection of the interrupted worker starts from zero.
        expected = {"retry_count"} if target and target != missing else set()
        if failed:
            expected.add("incomplete_retry")
        if missing:
            expected.update(("manifest_shards", "each_count"))
        verified = sum(t.status == "passed" and t.assurance == "verified" for t in run.tests)
        print(
            source,
            target,
            missing,
            variant,
            run.run_status,
            verified,
            ",".join(sorted(codes)) or "-",
            len(issues),
            *exits,
        )
        assert codes == expected and run.run_status == ("incomplete" if expected else "passed")
        assert verified == 48 - 12 * bool(missing) - failed
        assert all(not t.reruns for t in run.tests)
        assert len(run.tests) == 48 - 12 * bool(missing)
        assert not any(t.status == "not_run" for t in run.tests)
        assert sum(t.status == "failed" for t in run.tests) == int(failed)
        if failed:
            (interrupted,) = [t for t in run.tests if t.status == "failed"]
            original = (root / f"run-{source}.jsonl").read_text(encoding="utf-8").splitlines()
            start = [e for e in map(json.loads, original) if e["kind"] == "test.start"][variant]
            assert start["worker"] == source
            assert (interrupted.attempt_id, interrupted.variant_id, interrupted.proof_id) == (
                start["attempt_id"],
                start["variant_id"],
                start["proof_id"],
            )
            assert interrupted.rerun and interrupted.assurance == "inconclusive"
        assert exits == [QUALITY_FAILURE_EXIT if expected else 0] * 3
        assert len(issues) == bool(missing) + bool(target), issues
        if missing:
            assert "run: incomplete xdist each worker evidence (each_count)" in issues
        if target:
            detail = ", ".join(sorted(expected & {"retry_count", "incomplete_retry"}))
            assert issues[-1] == f"run: inconsistent pytest retry evidence ({detail})"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    (manifest,) = (args.archive / "runs").glob("r-*/manifest.json")
    root = manifest.parent
    start = perf_counter()
    print(root.name)
    print("first final lost index status verified integrity ui_errors exec assurance plan")
    check(root)
    for i, worker in enumerate(WORKERS):
        check(root, target=worker, variant=i)
    for i, (source, target) in enumerate(permutations(WORKERS, 2)):
        for lost in (None, *WORKERS):
            check(root, source, target, lost, i)
    print(f"elapsed_s={perf_counter() - start:.3f}")


if __name__ == "__main__":
    main()
