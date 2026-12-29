"""Measure loading, reconciliation, export and approved-plan review without saving decisions."""

import hashlib
import io
import json
import os
import statistics
import subprocess
import sys
import timeit
import zipfile
from dataclasses import asdict
from pathlib import Path

BASE = "82c9ad2"
ROOT = Path(__file__).resolve().parents[4]


def snapshot(target, version):
    target.mkdir()
    raw = subprocess.check_output(["git", "archive", "--format=zip", version, "src"])
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        archive.extractall(target)


def run(archive, count):
    import testence
    from testence.contracts import load_plan
    from testence.evidence.reconcile import reconcile_events
    from testence.export import LoadedRun
    from testence.metrics import read_raw_run
    from testence.ui_policy import ui_plan_errors

    assert Path(testence.__file__).resolve().parents[1] == Path(os.environ["PYTHONPATH"])
    plan = load_plan(archive.parents[1] / "plan.json")
    events = read_raw_run(archive)
    model = LoadedRun.from_events(events, archive)
    expected = json.loads((archive.parents[1] / "result.json").read_text())["results"]
    assert len(expected) in (4, 22)
    assert not model.integrity_errors and len(model.tests) == len(expected)
    assert {t.nodeid.split("[")[-1][:-1]: t.assurance for t in model.tests} == expected
    errors = ui_plan_errors(model, plan)
    if len(expected) == 4:
        assert not errors
    else:
        assert any("client-repair" in error and "a.stored" in error for error in errors)

    def cold():
        current = LoadedRun.from_directory(archive)
        assert ui_plan_errors(current, plan) == errors

    workload = {
        "reconcile": lambda: reconcile_events(events),
        "export": lambda: LoadedRun.from_events(events, archive),
        "review": lambda: ui_plan_errors(model, plan),
        "total": cold,
    }
    times = {}
    for key, fn in workload.items():
        fn()
        times[key] = 1000 * timeit.timeit(fn, number=count) / count
    payload = json.dumps(
        [model.events, [asdict(t) for t in model.tests], errors], sort_keys=True, default=str
    )
    print(
        json.dumps(
            {
                "events": len(events),
                "digest": hashlib.sha256(payload.encode()).hexdigest(),
                "ms": times,
            }
        )
    )


def compare(root, versions, archive):
    root.mkdir()
    for version in versions:
        if version != "current":
            snapshot(root / version, version)
    rows = []
    for i in range(8):
        for version in versions[:: (-1 if i % 2 else 1)]:
            source = (ROOT if version == "current" else root / version) / "src"
            raw = subprocess.check_output(
                [
                    sys.executable,
                    "-B",
                    __file__,
                    "run",
                    str(archive),
                    str(80 if archive.name == "fresh-valid" else 18),
                ],
                env=dict(os.environ, PYTHONPATH=str(source)),
            )
            row = json.loads(raw)
            rows.append({"version": version, "round": i, **row})
            assert row["digest"] == rows[0]["digest"] and row["events"] == rows[0]["events"]
            (root / "times.json").write_text(json.dumps(rows, indent=2))
    print(rows[0]["digest"], rows[0]["events"])
    for key in rows[0]["ms"]:
        medians = [
            statistics.median(r["ms"][key] for r in rows if r["version"] == v) for v in versions
        ]
        print(key, medians, "percent", 100 * (medians[1] / medians[0] - 1))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1] == "run":
        run(Path(sys.argv[2]), int(sys.argv[3]))
    else:
        compare(Path(sys.argv[1]).resolve(), [BASE, sys.argv[2]], Path(sys.argv[3]).resolve())
