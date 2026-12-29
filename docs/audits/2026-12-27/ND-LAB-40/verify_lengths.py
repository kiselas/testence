"""Match every event and command in the fixed and alternating document series."""

import sys
from pathlib import Path

from lengths import GAP, LONG, digest, mixed

import cadence  # isort: skip

phases = mixed.phases
delays = cadence.delays


def verify(documents, pattern, reverse):
    assert len(documents) == 48
    for i, doc in enumerate(documents):
        size = GAP // 2 if pattern == "steady" else (0, GAP)[(i + reverse) % 2]
        data = LONG if not size else LONG + b"<!--" + b" " * (size - 7) + b"-->"
        assert type(doc["html_bytes"]) is int and doc["html_bytes"] == len(data)
        assert doc["html_hash"] == digest(data)
    assert sum(doc["html_bytes"] for doc in documents) == 48 * (len(LONG) + GAP // 2)


def analyze(root, pattern, reverse, source):
    path = root / pattern / "html" / f"aa100-{reverse}Wire"
    cadence.commands(path)
    docs = [r for r in phases.read(path / "server.json") if r["kind"] == "doc"]
    verify(docs, pattern, reverse)
    for field, value in (
        ("html_bytes", docs[1]["html_bytes"] + 1),
        ("html_hash", digest(b"bad")),
        ("html_bytes", float(docs[1]["html_bytes"])),
    ):
        try:
            verify([docs[0], dict(docs[1], **{field: value}), *docs[2:]], pattern, reverse)
        except AssertionError:
            continue
        raise AssertionError("accepted " + field)
    cadence.lab["previous"]["inspect"](path, reverse, "lengths")
    cadence.lab["inspect"](path, reverse, 100)
    proof, rows = delays.analyze(path, 100, reverse)
    assert proof == source and len(rows) == 40
    slow = [r["wait"] >= 300 for r in rows]
    print(
        "verified",
        pattern,
        reverse,
        len(proof),
        "records, rejected 3 changes",
        sum(slow),
        [sum(slow[k::4]) for k in range(4)],
    )
    py = phases.read(path / "python.json")
    print(
        "wall",
        pattern,
        reverse,
        round(py["steps"][44 * 70][3] - py["steps"][4 * 70][3], 2),
        round(py["calls"][-1][4] - py["calls"][0][2], 2),
    )
    return rows


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    control = root.parent / "nd-lab38" / "base" / "aa100-0Wire"
    source, _ = cadence.receipt(control, 100, 0)
    groups = {}
    for pattern in ("steady", "vary"):
        group = []
        for reverse in (0, 1):
            batch = analyze(root, pattern, reverse, source)
            group.extend(batch)
        groups[pattern] = group
        for field in ("goto", "checks", "wait", "saved", "cycle"):
            print(pattern, field, delays.summary([r[field] for r in group]))
    for field in ("goto", "wait", "cycle"):
        diff = []
        for a, b in zip(groups["steady"], groups["vary"], strict=True):
            assert (a["case"], a["variant"]) == (b["case"], b["variant"])
            diff.append(b[field] - a[field])
        print(
            "delta",
            field,
            delays.summary(diff),
            "wins",
            sum(d < 0 for d in diff),
            "percent",
            round(100 * sum(diff) / sum(r[field] for r in groups["steady"]), 3),
        )
