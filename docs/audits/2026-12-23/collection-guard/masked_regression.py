"""Validate serial, single-attempt synthetic regressions without unmasking any name.

Refuse ambiguous identities. Do not print event payloads, names or parameter values.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import NamedTuple


class Identity(NamedTuple):
    project: str
    case: str
    variant: str
    nodeid: str


def identity(event):
    fields = ("project_id", "case_id", "variant_id", "nodeid")
    if any(not isinstance(event.get(field), str) or not event[field] for field in fields):
        raise ValueError("incomplete test identity")
    key = Identity(*(event[field] for field in fields))
    if any("<redacted>" in field for field in key[:3]):
        raise ValueError("masked logical identifier")
    return key


def label(nodeid):
    # EvidenceWriter clips the display field to 500 characters. Keep the
    # complete sanitized nodeid for identity, and verify both representations.
    if len(nodeid) <= 500:
        return nodeid
    return nodeid[:500] + f"<truncated:{len(nodeid) - 500} chars>"


def verify(selected, starts, ends):
    if len(set(selected)) != len(selected):
        raise ValueError("duplicate or ambiguous selection")
    if Counter(selected) != Counter(starts):
        raise ValueError("selection and starts disagree")
    if starts != [key for key, status in ends]:
        raise ValueError("starts and outcomes disagree")
    return Counter(ends)


def inventory(root):
    selected, starts, ends = [], [], []
    selection_seen = finished = False
    active = None
    with (root / "run.jsonl").open(encoding="utf-8") as lines:
        for line in lines:
            event = json.loads(line)
            if finished:
                raise ValueError("data after run.end")
            kind = event["kind"]
            if kind == "collection.end":
                if selection_seen or event["selected"] != len(event["cases"]) or event["errors"]:
                    raise ValueError("invalid collection")
                selection_seen = True
                selected = [identity(c) for c in event["cases"]]
                if event["nodeids"] != [key.nodeid for key in selected]:
                    raise ValueError("nodeids differ from cases")
            elif kind in ("test.start", "test.end"):
                key = identity(event)
                if not selection_seen or event["test"] != label(key.nodeid):
                    raise ValueError("unexpected test label")
                attempt = tuple(event.get(k) for k in ("worker", "attempt_id", "proof_id"))
                if not all(attempt):
                    raise ValueError("incomplete attempt")
                if kind == "test.start":
                    if active is not None:
                        raise ValueError("concurrent attempts in a serial regression")
                    active = attempt
                    starts.append(key)
                else:
                    if active != attempt:
                        raise ValueError("different attempt at test.end")
                    active = None
                    ends.append((key, event["status"]))
            elif kind == "run.end":
                if event["exit_code"] or event["collection_errors"]:
                    raise ValueError("regression unsuccessful")
                finished = True
    if not finished or not selected or active is not None:
        raise ValueError("incomplete regression")
    results = verify(selected, starts, ends)
    same = defaultdict(list)
    for i, (key, status) in enumerate(ends):
        same[key.nodeid, status].append(i)
    print(
        root.name,
        "selected",
        len(selected),
        "names",
        len({key.nodeid for key in selected}),
        "logical",
        len({key[:3] for key in selected}),
        "masked",
        sum("<redacted>" in key.nodeid for key in selected),
        "clipped",
        sum(len(key.nodeid) > 500 for key in selected),
        "labels",
        len({label(key.nodeid) for key in selected}),
    )
    # Keep every displayed name and outcome, replace just one record by its
    # neighbour. Mutations never leave memory and never modify a run on disk.
    rejected = swaps = 0
    for (name, status), indices in same.items():
        if "<redacted>" not in name or len(indices) < 2:
            continue
        for offset, i in enumerate(indices):
            j = indices[offset - 1]
            changed = ends.copy()
            changed[i] = ends[j]
            if changed[i][0].nodeid != ends[i][0].nodeid or changed[i][1] != ends[i][1]:
                raise AssertionError("mutation changed a visible outcome")
            try:
                verify(selected, starts, changed)
            except ValueError as exc:
                if str(exc) != "starts and outcomes disagree":
                    raise
                rejected += 1
            else:
                raise AssertionError("substitution accepted")
        # Also exchange two complete outcomes. Their identity multiset stays
        # unchanged, so only pairing with the actual starts can catch this.
        for i, j in zip(indices[::2], indices[1::2]):
            changed = ends.copy()
            changed[i], changed[j] = changed[j], changed[i]
            try:
                verify(selected, starts, changed)
            except ValueError as exc:
                if str(exc) != "starts and outcomes disagree":
                    raise
                swaps += 1
            else:
                raise AssertionError("swapped outcomes accepted")
    print("same-name substitutions caught", rejected)
    print("same-name swaps caught", swaps)
    return results, rejected


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("added", type=int)
    args = parser.parse_args()
    base, _ = inventory(args.before)
    current, probes = inventory(args.after)
    extra = current - base
    print(
        "retained",
        (base & current).total(),
        "added",
        extra.total(),
        "missing",
        (base - current).total(),
    )
    if (
        base - current
        or extra.total() != args.added
        or any(status != "passed" for _, status in extra)
    ):
        raise ValueError("unexpected regression delta")
    if not probes:
        raise ValueError("no colliding names exercised")


if __name__ == "__main__":
    main()
