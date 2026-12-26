"""An each worker can collect three variants yet be assigned only the last two."""

from collections import Counter
from copy import deepcopy

import pytest

from testence.evidence import EvidenceWriter, read_run_ledgers
from testence.evidence.reconcile import reconcile_events
from testence.export import LoadedRun
from tests.test_each_evidence import each
from tests.test_reconcile_variants import attempt, case


def controller(kind, seq, **data):
    return dict(kind=kind, worker="controller", seq=seq, event_id=f"controller:{seq}", **data)


def handoff(source, target, seq, first):
    return [
        controller("worker.crash", seq, crashed_worker=source, error="stopped " + source),
        controller(
            "worker.handoff",
            seq + 1,
            crashed_worker=source,
            replacement_worker=target,
            first_index=first,
            selected=3,
        ),
    ]


def sample(*, reverse=False, twice=False, lost=None, same=False):
    a, b, c = case("a"), case("b"), case("b" if same else "c")
    control = [controller("run.start", 1, xdist_dist="each"), *handoff("gw0", "gw2", 2, 1)]
    original = [
        each("gw0", a, b, c),
        *attempt(a, "gw0", 1, repeat=True),
        attempt(a, "gw0", 2)[0],
    ]
    peer = [
        each("gw1", a, b, c),
        *attempt(a, "gw1", 1),
        *attempt(b, "gw1", 2),
        *attempt(c, "gw1", 3),
    ]
    new = [dict(each("gw2", a, b, c), each_replacement=True)]
    shards = [control, original, peer, new]
    if twice:
        control.extend(handoff("gw2", "gw3", 4, 2))
        new.append(attempt(b, "gw2", 1)[0])
        shards.append([dict(each("gw3", a, b, c), each_replacement=True), *attempt(c, "gw3", 1)])
    else:
        for i, row in enumerate((b, c), 1):
            if i != lost:
                new.extend(attempt(row, "gw2", i))
    control.append(controller("run.end", 6, run_status="passed", exit_code=0))
    if reverse:
        shards.reverse()
    return [
        dict(event, v="testence/2", run_id="trial", run="trial", seq=event.get("seq", i))
        for shard in shards
        for i, event in enumerate(shard, 1)
    ]


def missing(events):
    return Counter((e["worker"], e["variant_id"]) for e in events if e.get("status") == "not_run")


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("twice", [False, True])
def test_exact_suffix_moves_without_reassigning_attempts(reverse, twice):
    raw = sample(reverse=reverse, twice=twice)
    before = deepcopy(raw)
    events = reconcile_events(raw)
    assert raw == before
    assert reconcile_events(events) == events
    assert not missing(events)
    assert events[-1]["run_status"] == "incomplete"
    assert [e["code"] for e in events[-1]["integrity_errors"]] == ["incomplete_retry"]
    assert (events[-1]["passed"], events[-1]["aborted"], events[-1]["reruns"]) == (
        5 - int(twice),
        1 + int(twice),
        1,
    )
    view = LoadedRun.from_events(events)
    assert len(view.tests) == 6 and view.run_status == "incomplete"
    assert {t.attempt_id: [r.attempt_id for r in t.reruns] for t in view.tests if t.reruns} == {
        "attempt-gw0-2": ["attempt-gw0-1"]
    }
    assert {e["worker"]: e["error"] for e in events if e.get("status") == "aborted"} == (
        {"gw0": "stopped gw0", "gw2": "stopped gw2"} if twice else {"gw0": "stopped gw0"}
    )


@pytest.mark.parametrize("index", [1, 2])
@pytest.mark.parametrize("same", [False, True])
def test_duplicate_variants_do_not_spend_the_other_workers_copy(index, same):
    events = reconcile_events(sample(lost=index, same=same))
    assert missing(events) == {("gw2", "b" if same or index == 1 else "c"): 1}
    assert events[-1]["passed"] == 4 and events[-1]["not_run"] == 1
    assert reconcile_events(events) == events


@pytest.mark.parametrize(
    "change",
    [
        {"selected": 4},
        {"first_index": True},
        {"first_index": 0},
        {"first_index": 2},
        {"first_index": 3},
        {"crashed_worker": "gw1"},
        {"replacement_worker": "gw1"},
        {"replacement_worker": "gw0"},
        {"replacement_worker": []},
        {"worker": "gw2"},
        {"event_id": "gw2:3"},
        {"seq": 1, "event_id": "controller:1"},
        {"run_id": "foreign"},
        {"synthetic": True},
    ],
)
def test_unconfirmed_receipt_never_deducts_a_required_copy(change):
    raw = sample()
    raw[2].update(change)
    events = reconcile_events(raw)
    assert events[-1]["run_status"] == "incomplete"
    assert "each_handoff" in {e["code"] for e in events[-1]["integrity_errors"]}
    assert missing(events) == {("gw0", "b"): 1, ("gw0", "c"): 1, ("gw2", "a"): 1}


@pytest.mark.parametrize(
    "fault", ["marker", "receipt", "crash", "reordered", "original", "duplicate"]
)
def test_handoff_requires_independent_evidence_from_both_ends(fault):
    raw = sample()
    clone = next(e for e in raw if e.get("each_replacement"))
    if fault == "marker":
        del clone["each_replacement"]
    elif fault == "receipt":
        del raw[2]
    elif fault == "crash":
        del raw[1]
    elif fault == "reordered":
        clone["cases"] = tuple(reversed(clone["cases"]))
    elif fault == "original":
        raw = [e for e in raw if e["worker"] != "gw1"]
    else:
        raw.append(dict(raw[2]))
    events = reconcile_events(raw)
    assert events[-1]["run_status"] == "incomplete"
    assert "each_handoff" in {e["code"] for e in events[-1]["integrity_errors"]}
    assert missing(events) == {("gw0", "b"): 1, ("gw0", "c"): 1, ("gw2", "a"): 1}


def test_wrong_proof_on_the_open_attempt_prevents_a_transfer():
    raw = sample()
    start = next(e for e in raw if e.get("attempt_id") == "attempt-gw0-2")
    start["proof_id"] = "borrowed"
    events = reconcile_events(raw)
    assert {"each_handoff", "pytest_proof"} <= {e["code"] for e in events[-1]["integrity_errors"]}
    assert missing(events) == {("gw0", "b"): 1, ("gw0", "c"): 1, ("gw2", "a"): 1}


def test_invalid_second_transfer_rejects_the_whole_chain():
    raw = sample(twice=True)
    raw[4]["first_index"] = 1
    events = reconcile_events(raw)
    assert events[-1]["run_status"] == "incomplete"
    assert "each_handoff" in {e["code"] for e in events[-1]["integrity_errors"]}
    assert missing(events) == {
        ("gw0", "b"): 1,
        ("gw0", "c"): 1,
        ("gw2", "a"): 1,
        ("gw2", "c"): 1,
        ("gw3", "a"): 1,
        ("gw3", "b"): 1,
    }


def test_worker_ledger_cannot_supply_a_controller_transfer(tmp_path):
    main = EvidenceWriter(tmp_path, run_id="trial", worker="")
    main.emit("run.start", xdist_dist="each")
    shard = EvidenceWriter(tmp_path, run_id="trial", worker="gw2")
    shard.emit(
        "worker.handoff", crashed_worker="gw0", replacement_worker="gw2", selected=3, first_index=1
    )
    shard.close()
    main.emit("run.end", run_status="passed", exit_code=0)
    main.close()
    events = read_run_ledgers(main.run_dir)
    assert any(e.get("integrity_code") == "each_handoff" for e in events)
    assert LoadedRun.from_events(events).run_status == "incomplete"
