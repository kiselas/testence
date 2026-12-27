"""Paired mixed browser runs at the stock four workers, from two local git snapshots."""

from __future__ import annotations

import io
import json
import os
import statistics
import subprocess
import sys
import time
import zipfile
from pathlib import Path

BASE = "d4962a6"
NEW = "b3febbb"


def snapshot(target, version):
    target.mkdir()
    raw = subprocess.check_output(
        ["git", "archive", "--format=zip", version, "src", "bench/session_scale.py"]
    )
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        archive.extractall(target)
    # Both versions must exercise the same red control, including its initial GET.
    (target / "bench/persistence_proof.py").write_bytes(
        subprocess.check_output(["git", "show", f"{NEW}:bench/persistence_proof.py"])
    )


def measure(version, out):
    import persistence_proof as fixture

    import testence

    root = Path(os.environ["PYTHONPATH"])
    assert Path(testence.__file__).resolve().parents[1] == root
    test = (
        """import os
from pathlib import Path
import testence.persistence as source
assert Path(source.__file__).resolve().parents[1] == Path(os.environ["PYTHONPATH"])
"""
        + fixture.TEST
    )
    expected = dict(fixture.OUTCOMES)
    if version == BASE:
        expected["client-repair"] = "verified"
    data = fixture.run(out, list(expected), test=test)
    assert data["results"] == expected
    assert data["quality"] == 10 and data["pytest"] == 1
    assert data["reads"]["client-repair"] == data["writes"]["client-repair"] == 2
    events = fixture.load_run(out / "runs" / data["id"])
    starts = [event for event in events if event["kind"] == "test.start"]
    assert len({event["worker"] for event in starts}) == 4
    assert len(starts) == len(expected)
    for start in starts:
        rows = [e for e in events if e.get("proof_id") == start["proof_id"]]
        assert [e["assertion_id"] for e in rows if e["kind"] == "assertion"].count("a.visible") == 1
        assert sum(e["kind"] == "test.end" for e in rows) == 1
        if start["test"].endswith(("[reference]", "[client-repair]")):
            assert [e["assertion_id"] for e in rows if e["kind"] == "assertion"] == [
                "a.visible",
                "a.stored",
            ]
            assert sum(e["kind"] == "persistence.write" for e in rows) == 1
    print(version, len(starts), len(events), data["id"], flush=True)


def pairs(root, base=BASE, new=NEW):
    root.mkdir()
    times = {base: [], new: []}
    for version in times:
        snapshot(root / version, version)
    for pair in range(6):
        order = list(times)
        if pair % 2:
            order.reverse()
        for version in order:
            target = root / version
            output = root / f"p{pair}-{version}"
            env = dict(os.environ, PYTHONPATH=str(target / "src"))
            with output.with_suffix(".log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    [sys.executable, __file__, "run", version, str(output)],
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=300,
                )
                elapsed = time.perf_counter() - start
            times[version].append(elapsed)
            print(pair, version, round(elapsed, 4), flush=True)
            (root / "times.json").write_text(json.dumps(times))
    for k, values in times.items():
        print(k, "median", statistics.median(values), "sum", sum(values))
    print("paired", statistics.median(b - a for a, b in zip(times[base], times[new], strict=True)))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    if sys.argv[1] == "run":
        sys.path.insert(0, str(Path(os.environ["PYTHONPATH"]).parent / "bench"))
        measure(sys.argv[2], Path(sys.argv[3]))
    else:
        pairs(Path(sys.argv[1]).resolve(), *sys.argv[2:])
