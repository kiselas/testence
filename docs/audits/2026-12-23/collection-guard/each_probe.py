"""Replay copies of the synthetic S8-286 xdist each archive, never the source."""

import argparse
import shutil
import tempfile
from itertools import combinations, product
from pathlib import Path
from time import perf_counter

from testence.ci import QUALITY_FAILURE_EXIT, CIError, evaluate_ci
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.ui_policy import ui_plan_errors

WORKERS = ("gw0", "gw1", "gw2", "gw3")


def check_copy(directory, plan_path, missing, expected):
    run = LoadedRun.from_directory(directory)
    plan = load_plan(plan_path)
    assert plan.id == "shop.save"
    inventories = [e for e in run.events if e["kind"] == "collection.end"]
    assert {e["worker"] for e in inventories} == set(WORKERS).difference(missing)
    assert all(e["xdist_dist"] == "each" and e["xdist_workers"] == 4 for e in inventories)
    if not missing:
        variants = {c["variant_id"] for c in inventories[0]["cases"]}
        assert len(variants) == 12
        expected.update(product(WORKERS, variants))
    remaining = {pair for pair in expected if pair[0] not in missing}
    inventory = [(e["worker"], c["variant_id"]) for e in inventories for c in e["cases"]]
    assert set(inventory) == remaining and len(inventory) == len(remaining)
    starts = {e["proof_id"]: e["worker"] for e in run.events if e["kind"] == "test.start"}
    verified = [
        (starts[t.proof_id], t.variant_id)
        for t in run.tests
        if t.status == "passed" and t.assurance == "verified"
    ]
    assert set(verified) == remaining and len(verified) == len(remaining)
    not_run = sum(t.status == "not_run" for t in run.tests)
    assert len(run.tests) == len(verified) + not_run
    codes = {e["code"] for e in run.integrity_errors}
    assert run.run_status == ("incomplete" if missing else "passed")
    assert codes == ({"manifest_shards", "each_count"} if missing else set()), codes
    if missing:
        mismatch = next(e["error"] for e in run.integrity_errors if e["code"] == "manifest_shards")
        assert all((f"run-{w}.jsonl" in mismatch) == (w in missing) for w in WORKERS)

    errors = ui_plan_errors(run, plan)
    assert not any("API" in message for message in errors), errors
    if missing:
        assert errors == ["run: incomplete xdist each worker evidence (each_count)"], errors
    exits = []
    for mode, approved in (("execution", None), ("assurance", None), ("assurance", plan_path)):
        receipt = evaluate_ci(
            run_dir=directory,
            run_id=directory.name,
            test_exit=0,
            quality_mode=mode,
            ui_plan=approved,
        )
        quality = receipt["quality"]
        if approved:
            assert quality["ui_plan"]["digest"] == plan.digest
        if missing:
            assert "run has integrity errors" in quality["errors"]
        assert receipt["test"]["exit_code"] == 0
        assert receipt["final_exit"] == (QUALITY_FAILURE_EXIT if missing else 0), quality
        exits.append(str(receipt["final_exit"]))
    if not missing:
        assert not errors
        try:
            evaluate_ci(
                run_dir=directory,
                run_id=directory.name,
                test_exit=0,
                quality_mode="execution",
                ui_plan=plan_path,
            )
        except CIError as exc:
            assert "--ui-plan requires assurance or proven" in str(exc)
        else:
            raise AssertionError("execution accepted --ui-plan")
    print(
        ",".join(missing) or "intact",
        len(verified),
        len(expected - set(verified)),
        not_run,
        len(errors),
        run.run_status,
        ",".join(sorted(codes)) or "-",
        *exits,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="S8-286 each286 directory")
    args = parser.parse_args()
    (source,) = (args.archive / "runs").glob("r-*/manifest.json")
    start = perf_counter()
    print(source.parent.name)
    print("lost verified missing_pairs not_run ui_errors status integrity exec assurance with_plan")
    expected = set()
    for count in range(3):
        for missing in combinations(WORKERS, count):
            with tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp) / source.parent.name
                directory.mkdir()
                plan_path = Path(tmp) / "plan.json"
                shutil.copyfile(args.archive / "plan.json", plan_path)
                files = ["manifest.json", "run.jsonl"]
                files.extend(f"run-{w}.jsonl" for w in WORKERS if w not in missing)
                for name in files:
                    shutil.copyfile(source.parent / name, directory / name)
                check_copy(directory, plan_path, missing, expected)
    print(f"elapsed_s={perf_counter() - start:.3f}")


if __name__ == "__main__":
    main()
