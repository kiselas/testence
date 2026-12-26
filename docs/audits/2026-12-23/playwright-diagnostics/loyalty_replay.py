"""Run original spend/reward cases on one fresh local stand with their reviewed plans."""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

from bundle_plugin import checked, receipt, require, routes
from bundle_replay import CLI, login, save

CASES = {"spend": "loyalty.ru.core-297", "reward": "loyalty.ru.core-299"}
FAULTS = {"spend-amount": "spend", "reward-again": "reward"}


def prepare(suite, folder, items):
    import preflight
    from stand.loyalty_scope import check_dependencies
    from stand.readiness_scope import validate

    from testence.config import Settings
    from testence.contracts import load_plan
    from testence.readiness import prepare_plan

    config = preflight.readiness_config(suite)
    require(Settings.load(suite).extra["readiness"] == config)
    validate(Settings.load(suite).base_url, tuple(config["checks"]))
    check_dependencies(config, set(CASES.values()))
    for kind in items:
        filename = f"loyalty-{kind}.md"
        path = suite / "specs" / filename
        plan = load_plan(path)
        doc = plan.summary()
        ready = prepare_plan(path, suite, http_workers=2)
        require(preflight.check_pair(filename, {CASES[kind]}, doc, ready, config) == plan.digest)
        save(folder / (kind + "-prepare.json"), ready)
        save(folder / (kind + "-plan.json"), doc)


def run(output, dist, mode, control, reverse, workers):
    suite = Path.cwd()
    root = Path(os.environ["ND058_APP_ROOT"])
    require(suite == root / "tests_e2e/testence" and __debug__)
    require(bool(workers) == output.name.startswith("s8364-"))
    require(mode in ({"strict", "first", "ahead"} if workers else {"raw", "strict", "early"}))
    require(workers != 2 or (not control and mode != "ahead"))
    require(not os.environ.get("PYTEST_ADDOPTS") and not os.environ.get("ND_HEAD_TRACE"))
    sys.path.append(str(suite))
    from stand.service_environment import require_local_services

    require_local_services()
    os.environ["S8307_CHANNEL"] = "1"
    items = list(CASES) if not control else [FAULTS[control]]
    if reverse:
        require(not control)
        items.reverse()
    nodes = [f"test_loyalty_{kind}" for kind in items]
    name = output.name + "-" + mode
    require(not (suite / "runs" / name).exists() and not (suite / ".local/signals" / name).exists())
    nonce = uuid4().hex
    meta = receipt(output, dist, nonce)
    save(output / "bundle.json", meta)
    env = {
        **os.environ,
        "ND058_RUN_ID": name,
        "S8361_ITEMS": ",".join(nodes),
        "S8361_MODE": mode,
        "S8361_OUT": str(output),
        "S8364_WORKERS": str(workers),
    }
    args = [CLI, "run", "--project", ".", "--run-id", name]
    if control:
        args.extend(["--control", control])
    args.extend(
        [
            "--",
            *[node + ".py" for node in nodes],
            "-p",
            "loyalty_plugin",
            *(["-n", "2", "--dist=loadfile", "--max-worker-restart=0"] if workers == 2 else []),
            "--testence-headless",
            "--testence-browser-reuse",
            "--testence-fixture-timing",
            "--basetemp=" + str(output / "tmp"),
            "-q",
            "--tb=short",
            "--durations=8",
        ]
    )
    with login(root, output, checked(output, dist, nonce, meta)):
        prepare(suite, output, items)
        with (output / "replay.log").open("xb") as log:
            begin = time.monotonic_ns()
            result = subprocess.run(
                args, env=env, stdout=log, stderr=subprocess.STDOUT, check=False
            )
            elapsed = time.monotonic_ns() - begin
        save(output / "timing.json", dict(code=result.returncode, ns=elapsed))
    checked(output, dist, nonce, meta)
    routes(output / "15158.jsonl", 15158)
    save(
        output / "completed.json",
        dict(
            name=name,
            code=result.returncode,
            mode=mode,
            control=control,
            reverse=reverse,
            workers=workers,
        ),
    )
    return result.returncode


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument(
        "--mode", choices=("raw", "strict", "early", "first", "ahead"), required=True
    )
    parser.add_argument("--workers", choices=(1, 2), type=int, default=0)
    parser.add_argument("--control", choices=tuple(FAULTS))
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    sys.exit(run(args.out, args.dist, args.mode, args.control, args.reverse, args.workers))
