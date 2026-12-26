"""Opt-in real xdist probe. Keep raw worker obligations independent of the report."""

import json
from collections import Counter

import pytest

from testence.export import LoadedRun
from testence.metrics import read_raw_run
from tests.test_reruns import _run

# Only this temporary consumer inspects xdist 3.8.0 internals. It observes
# the actual list moved by EachScheduling, without changing its decisions.
OBSERVER = """
import json
from pathlib import Path

parked = {}


def pytest_handlecrashitem(report, sched):
    from xdist.scheduler.each import EachScheduling

    assert type(sched) is EachScheduling
    pending = sched._removed2pending[report.node]
    parked[report.node.gateway.id] = (sched, pending, list(pending))


def pytest_runtest_logreport(report):
    if not parked or not hasattr(report, "node"):
        return
    for old, (sched, pending, indices) in list(parked.items()):
        if sched.node2pending.get(report.node) is pending:
            assert pending == indices
            with Path("handoff.json").open("x", encoding="utf-8") as output:
                json.dump([old, report.node.gateway.id, indices], output)
            del parked[old]
"""

CONSUMER = """
import os
import time
from pathlib import Path

import pytest


def test_retry(worker_id):
    if worker_id == "gw0":
        if not Path("attempted").exists():
            Path("attempted").touch()
            raise AssertionError("controlled first failure")
        until = time.monotonic() + 20
        while not Path("peer").exists():
            assert time.monotonic() < until
            time.sleep(0.01)
        os._exit(7)
    assert worker_id == "gw1"


@pytest.mark.parametrize("seat", ["left", "right"])
def test_tail(worker_id, seat):
    assert worker_id in {"gw1", "gw2"}
    if worker_id == "gw1" and seat == "right":
        Path("peer").touch()
"""


def selection(row):
    return tuple(row[k] for k in ("project_id", "case_id", "variant_id", "nodeid"))


@pytest.fixture(scope="module")
def handoff(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("each-replacement")
    (tmp_path / "conftest.py").write_text(OBSERVER, encoding="utf-8")
    (tmp_path / "test_local.py").write_text(CONSUMER, encoding="utf-8")
    child, events = _run(
        tmp_path,
        "-p",
        "xdist.plugin",
        "-n2",
        "--dist=each",
        "--max-worker-restart=1",
        "--testence-reruns=1",
    )
    assert child.returncode == 1, child.stdout
    transfer = json.loads((tmp_path / "handoff.json").read_text(encoding="utf-8"))
    assert transfer == ["gw0", "gw2", [1, 2]]
    (root,) = (tmp_path / "runs").iterdir()
    raw = read_raw_run(root)
    assert [e["crashed_worker"] for e in raw if e["kind"] == "worker.crash"] == ["gw0"]
    (receipt,) = [e for e in raw if e["kind"] == "worker.handoff"]
    assert receipt["worker"] == "controller" and receipt["selected"] == 3
    assert [
        receipt["crashed_worker"],
        receipt["replacement_worker"],
        list(range(receipt["first_index"], receipt["selected"])),
    ] == transfer
    counts = [e for e in raw if e["kind"] == "collection.end"]
    assert [e["worker"] for e in counts if e.get("each_replacement") is True] == ["gw2"]
    assert len(counts) == 3 and {e["worker"] for e in counts} == {"gw0", "gw1", "gw2"}
    assert all(e["xdist_dist"] == "each" and e["xdist_workers"] == 2 for e in counts)
    rows = [selection(r) for r in counts[0]["cases"]]
    assert len(rows) == 3 and rows[1][2] != rows[2][2]
    assert all([selection(r) for r in e["cases"]] == rows for e in counts)
    retry = rows[0]
    expected = Counter([("gw1", row) for row in rows] + [("gw2", rows[i]) for i in transfer[2]])
    starts = Counter((e["worker"], selection(e)) for e in raw if e["kind"] == "test.start")
    assert starts == expected + Counter({("gw0", retry): 2})
    ends = [e for e in raw if e["kind"] == "test.end"]
    assert Counter((e["worker"], selection(e)) for e in ends if e["status"] == "passed") == expected
    assert [
        (e["worker"], selection(e), e["status"], e.get("rerun"))
        for e in ends
        if e["status"] != "passed"
    ] == [("gw0", retry, "failed", True)]
    view = LoadedRun.from_directory(root)
    assert view.events == events
    print(root.name, "transfer", transfer, flush=True)
    return raw, view, rows


def test_each_replacement_during_retry(handoff):
    _, view, rows = handoff
    retry = rows[0]
    events = view.events
    final = events[-1]
    codes = [e["code"] for e in final["integrity_errors"]]
    missing = [(e.get("worker"), selection(e)) for e in events if e.get("status") == "not_run"]
    print("codes", codes, "not_run", missing, flush=True)
    assert final["run_status"] == "incomplete" and "incomplete_retry" in codes
    assert (final["passed"], final["reruns"], final["aborted"]) == (5, 1, 1)
    assert [(e["worker"], selection(e)) for e in events if e.get("status") == "aborted"] == [
        ("gw0", retry)
    ]
    assert not missing and final["not_run"] == 0
    assert codes == ["incomplete_retry"]
    assert len(view.tests) == 6


@pytest.mark.parametrize("index", [1, 2])
def test_lost_replacement_copy(handoff, index):
    # Remove one assigned copy, keeping the peer's genuine pass. The report
    # must lose only the replacement's matching variant, never the other seat.
    raw, _, rows = handoff
    variant = rows[index]
    (proof,) = [
        e["proof_id"]
        for e in raw
        if e["kind"] == "test.end" and e["worker"] == "gw2" and selection(e) == variant
    ]
    assert proof
    lost = LoadedRun.from_events([e for e in raw if e.get("proof_id") != proof])
    assert lost.run_status == "incomplete"
    assert lost.events[-1]["passed"] == 4
    assert [(e["worker"], selection(e)) for e in lost.events if e.get("status") == "not_run"] == [
        ("gw2", variant)
    ]
