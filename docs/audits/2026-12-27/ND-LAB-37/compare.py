"""Cross-check navigation, document shape and time to the first response headers."""

import re
import sys
from pathlib import Path
from statistics import median

from document import BLANK, LONG, SHORT, digest

import delays  # isort: skip

phases = delays.phases


def verify(cases, starts, docs, network, reverse, mode):
    assert len(cases) == 48
    port = None
    for row, start, doc, get, post in zip(
        cases, starts, docs, network[::2], network[1::2], strict=True
    ):
        name = row["case"]
        assert start["test"] == doc["name"] == get["name"] == post["name"] == name
        assert start["target"] is None and start["weakenings"] == []
        intent = re.fullmatch(
            r"open http://127\.0\.0\.1:([1-9][0-9]{0,4})/edit/" + re.escape(name), start["intent"]
        )
        assert intent and int(intent[1]) <= 65535
        port = port or intent[1]
        assert port == intent[1]
        assert get["kind"] == "Document" and get["verb"] == "GET"
        assert post["kind"] == "Fetch" and post["verb"] == "POST"
        assert get["end"] < post["start"]
        if mode == "html":
            data = SHORT + BLANK if row["arm"] ^ reverse else SHORT
            assert type(doc["html_bytes"]) is int and doc["html_bytes"] == len(data)
            assert doc["html_hash"] == digest(data)


def inspect(path, reverse, mode):
    cases = phases.lines(path / "cycles.jsonl")
    starts = [
        event
        for event in phases.lines(path / "source/run.jsonl")
        if event["kind"] == "step.start" and event["step"] == "s1"
    ]
    docs = [r for r in phases.read(path / "server.json") if r["kind"] == "doc"]
    network = phases.read(path / "network.json")

    def check(a, b, c):
        verify(cases, a, b, c, reverse, mode)

    check(starts, docs, network)
    changes = [
        (starts, "intent", starts[0]["intent"].replace("/edit/", "/read/")),
        (starts, "intent", starts[1]["intent"]),
        (starts, "target", "api"),
        (network, "end", network[1]["start"] + 1),
    ]
    if mode == "html":
        changes.extend(
            [
                (docs, "html_bytes", docs[0]["html_bytes"] + 1),
                (docs, "html_bytes", float(docs[0]["html_bytes"])),
                (docs, "html_hash", digest(LONG)),
            ]
        )
    for src, name, value in changes:
        altered = [dict(src[0], **{name: value}), *src[1:]]
        try:
            check(*(altered if s is src else s for s in (starts, docs, network)))
        except AssertionError:
            continue
        raise AssertionError(("accepted", name, value))
    print("nav rejected", len(changes))
    return {
        get["name"]: dict(doc_wait=get["headers"] - get["sent"], gap=post["start"] - get["end"])
        for get, post in zip(network[::2], network[1::2], strict=True)
    }


def analyze(root, mode, size):
    proof = None
    rows = []
    count = 0
    for reverse in (0, 1):
        path = root / mode / f"aa{size}-{reverse}Wire"
        times = inspect(path, reverse, mode)
        current, batch = delays.analyze(path, size, reverse)
        assert proof is None or current == proof
        proof = current
        for r in batch:
            r.update(times[r["case"]])
        group_a, group_b = ([r["cycle"] for r in batch if r["variant"] == v] for v in (0, 1))
        assert len(group_a) == len(group_b) == 20
        print(
            "cycle by variant",
            mode,
            reverse,
            round(sum(group_a), 3),
            round(sum(group_b), 3),
            "delta %",
            round(100 * (sum(group_b) / sum(group_a) - 1), 3),
        )
        rows.extend(batch)
        count += sum(len(ids) for _, _, ids in phases.read(path / "validated.json"))
    print("aligned", mode, len(proof), len(rows), count)
    assert len(rows) == 80
    delays.report(rows)
    for v in (0, 1):
        part = [r for r in rows if r["variant"] == v]
        assert len(part) == 40
        for field in ("doc_wait", "gap", "goto", "wait", "saved", "cycle"):
            values = [r[field] for r in part]
            print(
                mode,
                v,
                field,
                delays.summary(values),
                "max",
                round(max(values), 2),
                "long",
                sum(x >= 300 for x in values),
            )
        print(
            "slow by direction",
            v,
            [sum(x["wait"] >= 300 for x in group) for group in (part[:20], part[20:])],
        )
    print("median post delay", median(r["wait"] for r in rows))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for mode, n in (("html", 2), ("base", 100)):
        analyze(Path(sys.argv[1]), mode, n)
