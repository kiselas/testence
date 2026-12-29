"""Cross over a pristine baseline and the checked CLI on four workers."""

import io
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from unittest.mock import patch

CHANNEL = "chromium-headless-shell"
CASES = ("valid", "all")
BASE = "62536b4"


def child(out, project, group, checked):
    sys.path.insert(0, str(project / "bench"))
    import persistence_proof as bench

    import testence

    assert Path(testence.__file__).resolve().parent.parent == project / "src"
    timers = {}

    def timed(name, fn):
        def measure(*args, **kwargs):
            assert name not in timers
            start = time.perf_counter()
            result = fn(*args, **kwargs)
            timers[name] = time.perf_counter() - start
            return result

        return measure

    kwargs = dict(channel=CHANNEL)
    cases = bench.VALID if group == "valid" else list(bench.OUTCOMES)
    if checked:
        import loopback_integrity

        kwargs["check_integrity"] = True
        loopback_integrity.check = timed("preflight", loopback_integrity.check)
    call = subprocess.run

    def invoke(cmd, *args, **kwargs):
        if cmd[1:3] == ["-m", "pytest"]:
            return timed("pytest", call)(cmd, *args, **kwargs)
        return call(cmd, *args, **kwargs)

    with patch.object(subprocess, "run", invoke):
        data = bench.run(out, cases, **kwargs)
    assert data["results"] == {key: bench.OUTCOMES[key] for key in cases}
    assert data["quality"] == (0 if group == "valid" else 10)
    assert ("preflight" in timers) == checked and timers["pytest"] > 0
    (out / "durations.json").write_text(json.dumps(timers))


def archive(root, rev):
    root.mkdir()
    for arm, ref in (("base", BASE), ("check", rev)):
        data = subprocess.check_output(
            [
                "git",
                "archive",
                "--format=zip",
                ref,
                "src",
                "bench/session_scale.py",
                "bench/persistence_proof.py",
                "bench/session_form.py",
                "bench/loopback_integrity.py",
            ]
        )
        with zipfile.ZipFile(io.BytesIO(data)) as files:
            files.extractall(root / arm)


def series(root, group):
    assert group in CASES
    folder = root / group
    folder.mkdir()
    for i in range(4):
        for arm in ("base", "check")[:: 1 if i % 2 == 0 else -1]:
            path = folder / f"p{i}-{arm}"
            project = root / arm
            with path.with_suffix(".log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    [sys.executable, "-B", __file__, str(path), "child", str(project), group, arm],
                    check=True,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=300,
                    env=dict(os.environ, PYTHONPATH=str(project / "src")),
                )
                external = time.perf_counter() - start
            timing = json.loads((path / "durations.json").read_bytes())
            with (path / "external.json").open("x") as output:
                json.dump(external, output)
            print(group, path.name, round(external, 4), timing, flush=True)


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    if mode == "archive":
        archive(root, sys.argv[3])
    elif mode == "child":
        child(root, Path(sys.argv[3]), sys.argv[4], sys.argv[5] == "check")
    else:
        series(root, mode)
