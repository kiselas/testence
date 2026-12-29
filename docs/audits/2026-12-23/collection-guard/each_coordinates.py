"""Identify failing copies in the local each fixture using only worker and sequence."""

import argparse
from collections import Counter
from pathlib import Path

from each import WORKERS, variant

from testence.export import LoadedRun


def address(event):
    worker, seq = event.get("worker"), event.get("seq")
    if (
        type(worker) is not str
        or worker not in WORKERS
        or type(seq) is not int
        or not 1 <= seq < 2**63
    ):
        return None
    if event.get("synthetic") or event.get("event_id") != f"{worker}:{seq}":
        return None
    return f"{worker}:{seq}"


def locations(events, tests):
    # Only use a unique terminal that refers to the same test and proof.
    # User strings can participate in matching but cannot reach the output.
    frequency = Counter(map(address, events))
    ends = {}
    for event in events:
        if event.get("kind") != "test.end":
            continue
        key = tuple(
            event.get(k) for k in ("project_id", "case_id", "variant_id", "attempt_id", "proof_id")
        )
        if not all(type(v) is str and v for v in key):
            continue
        ref = address(event)
        ends[key] = ref if ref and key not in ends and frequency[ref] == 1 else None
    return [
        ends.get((t.project_id, t.case_id, t.variant_id, t.attempt_id, t.proof_id)) for t in tests
    ]


def audit(path):
    view = LoadedRun.from_directory(path)
    assert not view.integrity_errors and len(view.tests) == 48
    failed = [t for t in view.tests if t.assurance != "verified"]
    assert {t.variant_id for t in failed} == {variant(300), variant(301)} and len(failed) == 2
    assert len({t.nodeid for t in view.tests}) == 1
    refs = locations(view.events, view.tests)
    assert len(set(refs)) == 48 and None not in refs
    bad = locations(view.events, failed)
    assert locations(list(reversed(view.events)), failed) == bad
    assert set(bad) == {
        e["event_id"]
        for e in view.events
        if e["kind"] == "test.end"
        and e["worker"] == "gw3"
        and e["variant_id"] in {variant(300), variant(301)}
    }
    index = next(i for i, e in enumerate(view.events) if e.get("event_id") == bad[0])
    original = view.events[index]
    for mutation in (
        {"seq": True},
        {"seq": 0},
        {"worker": "synthetic-private"},
        {"event_id": "synthetic-private"},
        {"synthetic": True},
        {"proof_id": "wrong"},
    ):
        copy = view.events.copy()
        copy[index] = dict(original, **mutation)
        assert locations(copy, failed) == [None, bad[1]]
    for extra in (
        dict(original),
        dict(original, kind="note"),
        dict(original, seq=999999, event_id="gw3:999999"),
    ):
        assert locations([*view.events, extra], failed) == [None, bad[1]]
    print(
        "verified",
        path.name,
        "48 distinct addresses, faults",
        *bad,
        "9 ambiguous or invalid inputs suppressed",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    audit(parser.parse_args().path)
