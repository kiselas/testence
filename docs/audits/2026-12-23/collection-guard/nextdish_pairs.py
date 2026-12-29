"""Time fresh pytest collection of the frozen local NextDish test corpus."""

import argparse
import json
import os
import statistics
import sys
from pathlib import Path
from time import perf_counter

from nextdish import prepare
from pairs import HOOK

from testence.evidence import RUN_ID_ENV
from tests.owned_pytest import run_pytest


def sample(source, inventory, out, src, guard):
    out.mkdir()
    flags = [f"--testence-variant-inventory={inventory}"] if guard else []
    env = {
        **os.environ,
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTEST_ADDOPTS": "",
        "PYTHONPATH": str(src),
        "ND058_APP_ROOT": str(source.parents[1]),
    }
    for key in (RUN_ID_ENV, "PYTEST_XDIST_WORKER", "TESTENCE_RUNS_ROOT"):
        env.pop(key, None)
    assert not (source / "times.json").exists()
    start = perf_counter()
    proc = run_pytest(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "testence.pytest_plugin",
            "-p",
            "_collection_times",
            "-p",
            "no:cacheprovider",
            "-q",
            "--collect-only",
            "--testence-headless",
            f"--testence-runs-root={out / 'runs'}",
            *flags,
            ".",
        ],
        cwd=source,
        env=env,
        timeout=90,
    )
    elapsed = 1000 * (perf_counter() - start)
    if proc.returncode:
        (out / "pytest.log").write_text(proc.stdout + proc.stderr, encoding="utf-8")
        raise AssertionError((out.name, proc.returncode))
    (source / "times.json").rename(out / "times.json")
    times = json.loads((out / "times.json").read_text())
    assert Path(times.pop("src")) == src.resolve()
    times["process"] = elapsed
    (log,) = (out / "runs").glob("*/run.jsonl")
    events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert events[-1]["kind"] == "run.end" and events[-1]["exit_code"] == 0
    assert not any(e["kind"] in {"test.start", "test.end"} for e in events)
    (collection,) = [e for e in events if e["kind"] == "collection.end"]
    cases = collection["cases"]
    assert collection["selected"] == len(cases) == 166 and not collection["errors"]
    assert collection["nodeids"] == [c["nodeid"] for c in cases]
    assert sum(a["required"] for c in cases for a in c["assertions"]) == 3238
    return times, cases, log.parent.name


def measure(repo, out, old, guard, current):
    source, inventory = prepare(repo, out)
    with (source / "_collection_times.py").open("x", encoding="utf-8") as hook:
        hook.write(HOOK)
    arms = {
        "base": (old, False),
        "cached": (current, False),
        "guard": (guard, True),
        "both": (current, True),
    }
    names = list(arms)
    reference = None
    samples = {name: [] for name in arms}
    seen = set()
    with (out / "summary.jsonl").open("x", encoding="utf-8") as log:
        for i in range(-1, 8):
            order = names[i % 4 :] + names[: i % 4]
            if i >= 4:
                order.reverse()
            for name in order:
                row, cases, run = sample(source, inventory, out / f"{i}-{name}", *arms[name])
                if reference is None:
                    reference = cases
                assert cases == reference and run not in seen, (i, name)
                seen.add(run)
                log.write(json.dumps(dict(pair=i, arm=name, times=row, run=run)) + "\n")
                log.flush()
                if i >= 0:
                    samples[name].append(row)
            print("round", i, run, flush=True)
    assert len(seen) == 36
    for left, right in (
        ("base", "cached"),
        ("guard", "both"),
        ("base", "both"),
        ("cached", "both"),
    ):
        for field in ("process", "contracts", "finish"):
            a, b = ([row[field] for row in samples[k]] for k in (left, right))
            deltas = [x - y for x, y in zip(a, b, strict=True)]
            print(
                left,
                right,
                field,
                *(
                    round(x, 3)
                    for x in (
                        statistics.median(a),
                        statistics.median(b),
                        100 * sum(deltas) / sum(a),
                        statistics.median(deltas),
                    )
                ),
                sum(d > 0 for d in deltas),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("repo", "out", "old", "guard", "current"):
        parser.add_argument(arg, type=Path)
    measure(*(p.resolve() for p in vars(parser.parse_args()).values()))
