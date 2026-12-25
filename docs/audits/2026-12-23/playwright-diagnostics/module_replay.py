"""Run the complete NextDish banquet module. Always return the real pytest failure status."""

import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

from bundle_plugin import checked, receipt, require, routes
from bundle_replay import CLI, login, query, save

CASES = {f"banquets.ru.core-{n}" for n in range(442, 466)}
MODULE = "test_banquet_template.py"
INVITATION = MODULE + "::test_banquet_invitation"
TRIALS = ("plain", "observe", "drop", "late", "missing", "repeat")
ORDER = (1, 2, 2, 1, 2, 1, 1, 2)


def inventory(suite):
    import registry

    from testence.contracts import load_plan

    catalog = registry.catalog(registry.REGISTRY)
    bindings = registry.bindings(registry.inventory(catalog))
    selected = {name: ids for name, ids in bindings.items() if name.startswith("banquet-")}
    require(len(selected) == len(CASES) and set().union(*selected.values()) == CASES)
    require(all(len(ids) == 1 for ids in selected.values()))
    return {
        name: (next(iter(ids)), load_plan(suite / "specs" / name)) for name, ids in selected.items()
    }


def prepare(suite, out, workers):
    start = time.perf_counter_ns()
    import preflight
    from stand.readiness_scope import validate

    from testence.config import Settings
    from testence.readiness import prepare_plan

    plans = inventory(suite)
    config = preflight.readiness_config(suite)
    preflight.check_views(suite)
    preflight.check_invitations(sorted((suite / "specs").glob("*.md")))
    out.mkdir()
    for name, (cid, plan) in plans.items():
        settings = Settings.load(suite)
        require(settings.extra["readiness"] == config)
        validate(settings.base_url, tuple(config["checks"]))
        validation = plan.summary()
        ready = prepare_plan(suite / "specs" / name, suite, http_workers=workers)
        save(out / (name + "-validate.json"), validation)
        save(out / (name + "-prepare.json"), ready)
        require(preflight.check_pair(name, {cid}, validation, ready, config) == plan.digest)
    elapsed = time.perf_counter_ns() - start
    save(out.parent / "prepare-time.json", dict(workers=workers, ns=elapsed))


def replay(suite, output, mode, workers, *, trial=None):
    name = f"{output.name}-{trial or mode}"
    run = suite / "runs" / name
    folder = output / name
    require(not run.exists() and not (suite / ".local/signals" / name).exists())
    folder.mkdir()
    print("phase", name, "prepare", flush=True)
    prepare(suite, folder / "plans", workers)
    env = {**os.environ, "ND058_RUN_ID": name, "S8293_MODE": mode}
    if trial:
        env["S8296_TRIAL"] = trial
    args = [
        CLI,
        "run",
        "--project",
        ".",
        "--run-id",
        name,
        *(["--control", "missing-organizer"] if trial == "missing" else []),
        "--",
        INVITATION if trial else MODULE,
        "-p",
        "bundle_plugin",
        "--testence-headless",
        "--testence-browser-reuse",
        "--testence-fixture-timing",
        "--basetemp=" + str(folder / "tmp"),
        "-q",
        "--tb=short",
        "--durations=8",
    ]
    print("phase", name, "run", flush=True)
    with (folder / "replay.log").open("xb") as log:
        begin = time.monotonic()
        result = subprocess.run(args, env=env, stdout=log, stderr=subprocess.STDOUT, check=False)
        elapsed = round((time.monotonic() - begin) * 1000)
    save(folder / "timing.json", dict(code=result.returncode, ms=elapsed))
    print("exit", name, result.returncode, elapsed, flush=True)
    info = query(folder / "inspection.json", "inspect", str(run))
    require(
        info["run_id"] == name
        and info["tests"] == (1 if trial else len(CASES))
        and not info["integrity_errors"]
    )
    require(result.returncode in (0, 1))
    return result.returncode


def private_build(root, output, nonce):
    """Keep the original login bundle. Only the two private previews use this build."""
    begin = time.monotonic()
    dist = output / ("vite-" + uuid4().hex)
    require(not dist.exists())
    script = (
        "import { build } from 'vite';"
        "await build({build:{outDir:process.argv[1],cssMinify:false}});"
    )
    with (output / "private-build.log").open("xb") as log:
        subprocess.run(
            ["node", "--input-type=module", "--eval", script, str(dist)],
            cwd=root / "frontend",
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
        )
    meta = receipt(output, dist, nonce)
    save(output / "private.json", meta)
    save(output / "private-ms.json", round((time.monotonic() - begin) * 1000))
    return dist, meta


def benchmark(suite, output):
    for index, workers in enumerate(ORDER):
        folder = output / f"period-{index}"
        folder.mkdir()
        print("phase", folder.name, workers, flush=True)
        prepare(suite, folder / "plans", workers)
    # Independent end-to-end trial, outside the paired measurements.
    return {"plain": replay(suite, output, "pairedcss", 2, trial="plain")}


def main(output, dist, mode, workers):
    presence = mode == "presence"
    prefix = {"presence": "s8296", "preparation": "s8297"}.get(mode, "s8295")
    require(mode != "preparation" or workers == 1)
    require(re.fullmatch(prefix + "-[a-z0-9]+", output.name) and __debug__)
    require(not os.environ.get("PYTEST_ADDOPTS") and not os.environ.get("ND_HEAD_TRACE"))
    root = Path(os.environ["ND058_APP_ROOT"])
    suite = root / "tests_e2e" / "testence"
    require(Path.cwd() == suite)
    sys.path.append(str(suite))
    from stand.service_environment import require_local_services

    require_local_services()
    nonce = uuid4().hex
    meta = receipt(output, dist, nonce)
    save(output / "bundle.json", meta)
    private, manifest = (
        private_build(root, output, nonce)
        if mode in {"pairedcss", "presence", "preparation"}
        else (dist, meta)
    )
    os.environ.update(
        S8293_NONCE=nonce,
        S8293_OUT=str(output),
        S8293_DIST=str(private),
        ND058_BANQUET_READS="1",
        ND058_BANQUET_REUSE="1",
    )
    # Each invocation owns a fresh stand, including its login quota.
    with login(root, output, checked(output, dist, nonce, meta)):
        if mode == "preparation":
            statuses = benchmark(suite, output)
        elif presence:
            statuses = {
                trial: replay(suite, output, "pairedcss", workers, trial=trial) for trial in TRIALS
            }
        else:
            statuses = {mode: replay(suite, output, mode, workers)}
    checked(output, dist, nonce, meta)
    if private != dist:
        checked(output, private, nonce, manifest)
    routes(output / "15158.jsonl", 15158)
    save(output / "completed.json", statuses)
    return max(statuses.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument(
        "--mode",
        choices=("serial", "paired", "paireddev", "pairedcss", "presence", "preparation"),
        required=True,
    )
    parser.add_argument("--readiness-workers", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    sys.exit(main(args.out.resolve(), args.dist.resolve(), args.mode, args.readiness_workers))
