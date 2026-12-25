"""Run unchanged NextDish plans, ordinary pytest UI actions and declared controls."""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from bundle_plugin import checked, preview, receipt, require, routes, watched

CLI = Path(sys.executable).with_name("testence.exe")
CASES = {"first": "wrong-template-id", "collaboration": "guest-rollback"}


def save(path, data):
    with path.open("x", encoding="utf-8") as target:
        json.dump(data, target, indent=2)


def query(path, *args):
    with path.open("xb") as target:
        result = subprocess.run(
            [CLI, *args, "--json"], stdout=target, stderr=subprocess.DEVNULL, check=False
        )
    if result.returncode:
        raise RuntimeError(f"CLI failed writing {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


@contextmanager
def login(root, output, dist):
    with subprocess.Popen(
        [os.environ["ND058_APP_PYTHON"], "-m", "bundle_origin"],
        cwd=root,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as api:
        try:
            with watched(preview(root, 15158, dist), 15158, output / "15158.jsonl"):
                yield
        finally:
            api.stdin.close()
            try:
                status = api.wait(timeout=45)
            except subprocess.TimeoutExpired:
                api.kill()
                raise
            require(status == 0)


def replay(output, mode, case):
    name = f"{output.name}-{mode}-{case or 'pair'}"
    folder = output / name
    folder.mkdir()
    run = Path("runs") / name
    require(not run.exists() and not (Path(".local/signals") / name).exists())
    control = CASES[case] if case else None
    nodes = [f"test_banquet_template.py::test_banquet_{c}" for c in ([case] if case else CASES)]
    args = [CLI, "run", "--project", ".", "--run-id", name]
    if control:
        args.extend(["--control", control])
    args.extend(
        [
            "--",
            *nodes,
            "-p",
            "bundle_plugin",
            "--testence-headless",
            "--testence-browser-reuse",
            "--testence-fixture-timing",
            "--basetemp=" + str(folder / "tmp"),
            "-q",
            "--tb=short",
            "--durations=4",
        ]
    )
    env = {**os.environ, "ND058_RUN_ID": name, "S8293_MODE": mode}
    print("phase", name, flush=True)
    with (folder / "replay.log").open("xb") as log:
        begin = time.monotonic()
        result = subprocess.run(args, env=env, stdout=log, stderr=subprocess.STDOUT, check=False)
        elapsed = round((time.monotonic() - begin) * 1000)
    save(folder / "timing.json", dict(code=result.returncode, ms=elapsed))
    print("exit", name, result.returncode, elapsed, flush=True)
    info = query(folder / "inspection.json", "inspect", str(run))
    require(info["run_id"] == name and info["tests"] == len(nodes) and not info["integrity_errors"])
    require(result.returncode == (1 if control else 0))
    require(info["execution"] == ({"failed": 1} if control else {"passed": 2}))
    require(info["assurance"] == ({"violated": 1} if control else {"verified": 2}))
    for port in [15166, 15167] if case != "first" else [15166]:
        traffic = routes(folder / f"{port}.jsonl", port)
        if port == 15166:
            require(
                sum(k == "template" and 200 <= s < 300 for _, k, s in traffic)
                == (3 if not case else 2 if case == "first" else 1)
            )
        if case != "first":
            require(sum(k == "command" and 200 <= s < 300 for _, k, s in traffic) >= 2)
    return name


def main(output, dist, reverse):
    require(re.fullmatch("s829[34]-[a-z0-9]+", output.name) and __debug__)
    require(not os.environ.get("PYTEST_ADDOPTS") and not os.environ.get("ND_HEAD_TRACE"))
    root = Path(os.environ["ND058_APP_ROOT"])
    require(Path.cwd() == root / "tests_e2e" / "testence")
    sys.path.append(str(Path.cwd()))
    from stand.service_environment import require_local_services

    require_local_services()
    nonce = uuid4().hex
    meta = receipt(output, dist, nonce)
    save(output / "bundle.json", meta)
    os.environ.update(
        S8293_NONCE=nonce,
        S8293_OUT=str(output),
        S8293_DIST=str(dist),
        ND058_BANQUET_READS="1",
        ND058_BANQUET_REUSE="1",
    )
    with login(root, output, checked(output, dist, nonce, meta)):
        for case in CASES:
            for task in ("validate", "prepare"):
                data = query(
                    output / f"{case}-{task}.json", "plan", task, f"specs/banquet-{case}.md"
                )
                require(data["valid"] if task == "validate" else data["status"] == "ready")
        print("phase plans", flush=True)
        modes = ("serial", "paired") if output.name.startswith("s8294-") else ("dev", "built")
        if reverse:
            modes = modes[::-1]
        names = []
        for case in ("", "collaboration" if reverse else "first"):
            for mode in modes:
                names.append(replay(output, mode, case))
    require(
        sum(k == "login" and 200 <= s < 300 for _, k, s in routes(output / "15158.jsonl", 15158))
        == 6
    )
    checked(output, dist, nonce, meta)
    save(output / "completed.json", names)
    print("verified", len(names), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    main(args.out.resolve(), args.dist.resolve(), args.reverse)
