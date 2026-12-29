"""Measure real xdist selection separately from the browser workload."""

import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from statistics import median

COUNT = 1024
NODES = [f"test_many.py::test_order[{n}]" for n in range(COUNT)]
TEST = """from pathlib import Path
import os
import pytest
import testence

assert Path(testence.__file__).resolve().parent.parent == Path(os.environ["PYTHONPATH"])

@pytest.mark.parametrize("number", range(1024))
def test_order(number):
    assert 0<=number<1024
"""


def ms(event):
    return datetime.fromisoformat(event["ts"]).timestamp() * 1000


def verify(path, start):
    spans = []
    ids = {}
    proof_ids = set()
    starts = []
    for worker in range(4):
        rows = list(map(json.loads, (path / f"run-gw{worker}.jsonl").read_bytes().splitlines()))
        assert rows[-1]["run_status"] == "passed" and rows[-1]["exit_code"] == 0
        assert rows[-1]["not_run"] == rows[-1]["skipped"] == rows[-1]["reruns"] == 0
        (begin,) = [r for r in rows if r["kind"] == "collection.start"]
        (end,) = [r for r in rows if r["kind"] == "collection.end"]
        assert end["nodeids"] == NODES and end["selected"] == COUNT
        assert not end["errors"] and not end["deselected"]
        spans.append(ms(end) - ms(begin))
        assert not any(
            e["kind"] in {"collection.deselected", "testplan.unresolved", "collection.error"}
            for e in rows
        )
        first = [r for r in rows if r["kind"] == "test.start"]
        last = [r for r in rows if r["kind"] == "test.end"]
        assert len(last) == len(first) == rows[-1]["passed"]
        starts.append(ms(first[0]) - start)
        for a, b in zip(first, last, strict=True):
            assert b["status"] == "passed" and b["proof_id"] not in proof_ids
            proof_ids.add(b["proof_id"])
            assert a["nodeid"] not in ids and a["seq"] < b["seq"]
            for key in (
                "worker",
                "case_id",
                "nodeid",
                "variant_id",
                "parameters",
                "proof_id",
                "attempt_id",
            ):
                assert a[key] and a[key] == b[key]
            ids[a["nodeid"]] = [a["case_id"], a["variant_id"], a["parameters"]]
    assert set(ids) == set(NODES) and len(proof_ids) == COUNT
    for i, node in enumerate(NODES):
        assert ids[node][2] == {"number": hashlib.sha256(str(i).encode()).hexdigest()}
    return ids, spans, min(starts)


def cell(folder, src):
    folder.mkdir()
    (folder / "pytest.ini").write_text("[pytest]\n")
    (folder / "test_many.py").write_text(TEST)
    (folder / "testence.json").write_text('{"project_id":"audit","base_url":"http://127.0.0.1:1"}')
    plan = folder / "selection.json"
    plan.write_text(
        json.dumps(dict(version="1.0", tests=[dict(selector=n) for n in reversed(NODES)]))
    )
    env = {k: v for k, v in os.environ.items() if not k.startswith("TESTENCE_")}
    env.update(
        PYTHONPATH=str(src),
        PYTEST_ADDOPTS="",
        ALLURE_TESTPLAN_PATH=str(plan),
        TESTENCE_DEBUG_PORT="0",
        TESTENCE_RUNS_ROOT=str(folder / "runs"),
        TESTENCE_RUN_ID="bulk-" + folder.name,
    )
    with (folder / "pytest.log").open("x") as out:
        utc = time.time_ns() / 1e6
        start = time.perf_counter_ns()
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "test_many.py",
                "-n",
                "4",
                "--testence-headless",
            ],
            env=env,
            cwd=folder,
            stdout=out,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=240,
        )
        elapsed = (time.perf_counter_ns() - start) / 1e6
    ids, spans, first = verify(folder / "runs" / env["TESTENCE_RUN_ID"], utc)
    print(folder.name, round(elapsed, 1), round(first, 1), spans, flush=True)
    return ids, dict(process=elapsed, first=first, collection=median(spans))


def main(root):
    folder = root / "bulk"
    folder.mkdir()
    sources = {"old": root / "1317dbc/src", "new": Path.cwd() / "src"}
    data = {}
    reference = None
    changes = []
    for i in range(4):
        for rev in list(sources)[:: (-1 if i % 2 else 1)]:
            name = f"p{i}-{rev}"
            ids, data[name] = cell(folder / name, sources[rev])
            if reference is None:
                reference = ids
            assert ids == reference
        a, b = data[f"p{i}-old"], data[f"p{i}-new"]
        changes.append({k: round(b[k] - a[k], 3) for k in a})
    print("median delta", {k: round(median(r[k] for r in changes), 3) for k in changes[0]})
    (folder / "summary.json").write_text(json.dumps(dict(rows=data, changes=changes)))


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    main(Path(sys.argv[1]).resolve())
