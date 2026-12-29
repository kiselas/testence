"""Reconcile six serial, synthetic NextDish ledgers with their per-step clocks."""

import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median

from fingerprint_compare import steps
from fingerprint_compare import validate as validate_fingerprint
from post_check import validate_status
from step_budget import partition
from step_clock_check import validate

# SHA256 of the concatenated binary digests of the ledger, step clock, fingerprint clock and scan.
# These pins detect later substitutions. The 2026-12-26 clocks did not carry run IDs.
CAPTURES = {
    "y": "8163849eacd8de1676a99697a3a088d31b2ea83e7fb270af167adeade4e8326c",
    "z": "8c42f3e1b90115cdeccd8ae58b7bfa683470cb341edf30b0e2b439e479efe203",
    "aa": "a2572273a3a60cb11219fea45de31e7ae24a34b48956d6ba7c22c44515673f6a",
    "ab": "595686ec48efd9b01bca6de5ad028796f469fd8c0746962ec393f2957bd881a9",
    "ac": "a3994d2a41c202d681813a50cf2cdd4feffed2d7e08553270a15e3ce81ddd9d1",
    "ad": "cb0bbb1abf6a098acea45f99bdc1058baf69d9aa5e2a93dcb0190b5ed8a76bac",
}
FIELDS = {
    "test.start": ("plan_digest", "test_digest", "policy_digest", "parameters"),
    "step.start": ("step", "depth"),
    "step.end": ("step", "depth", "children", "status"),
    "assertion": (
        "claim_id",
        "assertion_id",
        "outcome",
        "actual",
        "expected",
        "oracle_kind",
        "source",
    ),
    "oracle": ("name", "ok", "oracle_kind", "diff"),
    "test.end": ("status",),
}
OWNER = ("project_id", "case_id", "variant_id", "attempt_id", "proof_id")


def read_capture(suite, root, tag):
    key = f"s8295-ch{tag}"
    name = f"{key}-pairedcss"
    ledger = (suite / "runs" / name / "run.jsonl").read_bytes()
    folder = root / key / name
    parts = [
        ledger,
        *(
            (folder / f).read_bytes()
            for f in ("step-clock.json", "fingerprints-cost.json", "scan-results.json")
        ),
    ]
    if sha256(b"".join(sha256(data).digest() for data in parts)).hexdigest() != CAPTURES[tag]:
        raise ValueError(f"{tag}: changed capture")
    return name, [json.loads(line) for line in ledger.splitlines()], *map(json.loads, parts[1:])


def signature(name, events, *, typed_hidden=False):
    """Keep ordered outcomes and operations, including contextual equality."""
    if not __debug__:
        raise RuntimeError("Enable assertions")
    owner = None
    contexts = {}
    counts = Counter()
    seen = set()
    rows = []
    for seq, e in enumerate(events, 1):
        assert type(e["seq"]) is int and e["seq"] == seq
        assert e["run"] == name and e["worker"] == "controller"
        kind = e["kind"]
        if kind not in FIELDS:
            continue
        identity = tuple(e[k] for k in OWNER)
        assert all(isinstance(v, str) and v for v in identity) and e["run_id"] == name
        if kind == "test.start":
            assert owner is None and identity[:3] not in seen
            seen.add(identity[:3])
            owner = identity
        assert identity == owner
        counts[kind] += 1
        op = None
        if "operation" in e:
            op = e["operation"].copy()
            assert isinstance(op["method"], str) and op["method"]
            assert op["dispatch"] == {"step.start": "not_called", "step.end": "returned"}[kind]
            if "browser_context" in op:
                ctx = op["browser_context"]
                assert isinstance(ctx, str) and ctx
                assert e["case_id"] == "banquets.ru.core-463"
                op["browser_context"] = contexts.setdefault(ctx, len(contexts))
                counts["context"] += 1
            counts[kind + ".operation"] += 1
        rows.append([*identity[:3], kind, op, *[e[k] for k in FIELDS[kind]]])
        if kind == "test.end":
            owner = None
    assert owner is None and len(seen) == 24
    if typed_hidden:
        from hidden_contract import verify

        verify(events, typed=True)
    assert (
        counts["step.end.operation"]
        == counts["step.start.operation"]
        == (1833 if typed_hidden else 1783)
    )
    assert counts["context"] == (148 if typed_hidden else 142) and len(contexts) == 1
    assert counts["assertion"] == 1063 and counts["oracle"] == 408
    return sha256(json.dumps(rows, sort_keys=True, allow_nan=False).encode()).digest()


def scan_times(events, fingerprints, scans):
    assert fingerprints["unmatched"] == 0
    reads = {}
    for (event, targeted), row, (seq, state) in zip(
        steps(events), fingerprints["rows"], scans, strict=True
    ):
        assert type(seq) is int and seq == event["seq"] and seq not in reads
        assert state in ("empty", "value", "raised", "other")
        validate_fingerprint(row, event, targeted)
        validate_status(event, state)
        reads[seq] = (state, row["read"])
    return reads


def sources(events, samples, fingerprints, scans):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    _, _, groups, _, _ = partition(events)
    records = validate(events, samples)
    reads = scan_times(events, fingerprints, scans)
    starts = {(e["proof_id"], e["step"]): e for e in events if e["kind"] == "step.start"}
    totals, calls, errors, focus = Counter(), Counter(), Counter(), Counter()
    labels = {
        ("460", "s6"): "dashboard",
        ("452", "s61"): "dialog",
        ("460", "s4"): "login",
        ("442", "s34"): "create",
        ("443", "s39"): "invitation",
    }
    by_intent = {
        e["intent"]: labels[e["case_id"][-3:], e["step"]]
        for e in starts.values()
        if (e["case_id"][-3:], e["step"]) in labels
    }
    assert len(by_intent) == len(labels)
    own = 0
    dialog_input = 0
    for end, ns, costs, rest, _ in records:
        start = starts[end["proof_id"], end["step"]]
        assert ("operation" in start) == ("operation" in end)
        if "operation" in end:
            assert dict(start["operation"], dispatch="returned") == end["operation"]
            continue
        own += ns
        totals["unclassified"] += rest
        for key, (n, duration, failed) in costs.items():
            totals[key] += duration
            calls[key] += n
            errors[key] += failed
        role = by_intent.get(start["intent"])
        if role:
            assert end["status"] == "ok"
            if role == "dialog":
                assert start["target"] == "css='dialog[open]'"
                assert start["intent"] == "expect " + start["target"] + " gone"
                state, read_ns = reads[end["seq"]]
                n, value_ns, failed = costs["input_value"]
                assert state == "empty" and n == 1 and failed == 0
                assert 0 < value_ns <= read_ns <= ns and not end.get("fingerprint")
                dialog_input += value_ns
            key = {
                "dashboard": "wait_for",
                "dialog": "wait_for",
                "login": "event",
                "create": "event",
                "invitation": None,
            }[role]
            focus[role] += costs[key][1] if key else rest
            focus[role + "_steps"] += 1
            if key:
                focus[role + "_calls"] += costs[key][0]
                focus[role + "_exceptions"] += costs[key][2]
    assert sum(totals.values()) == own
    assert [focus[k + "_steps"] for k in labels.values()] == [24, 47, 24, 23, 14]
    print(
        "dialog input_ms",
        round(dialog_input / 1e6, 3),
        "unclassified_ms",
        round(totals["unclassified"] / 1e6, 2),
        end=" ",
    )
    print(
        "clock_ms", round(own / 1e6, 2), "dsl_ms", round(groups["composite"] + groups["untyped"], 2)
    )
    print(
        "costs (calls, exceptions, ms)",
        {
            k: (calls[k], errors[k], round(totals[k] / 1e6, 2))
            for k in ("wait_for", "db", "event", "api", "writer")
        },
    )
    print(
        "inside (steps, calls, exceptions, ms)",
        {
            k: (
                focus[k + "_steps"],
                focus.get(k + "_calls"),
                focus.get(k + "_exceptions"),
                round(focus[k] / 1e6, 2),
            )
            for k in labels.values()
        },
    )
    return totals


def report(suite, root):
    reference = None
    costs = []
    for tag in CAPTURES:
        name, events, *timers = read_capture(suite, root, tag)
        current = signature(name, events)
        if reference is None:
            reference = current
        if reference != current:
            raise ValueError(f"{tag}: observations, operations or outcomes changed")
        print(tag, end=" ")
        costs.append(sources(events, *timers))
    measured = set.union(*(set(row) for row in costs)) - {"unclassified"}
    # A missing method contributes zero observed time in this complete capture.
    ranked = [(sorted(row[k] for row in costs)[1], k) for k in measured]
    for lower, key in sorted(ranked, reverse=True)[:3]:
        print(
            key,
            "5/6 ms",
            round(lower / 1e6, 2),
            "median ms",
            round(median(row[key] for row in costs) / 1e6, 2),
        )


if __name__ == "__main__":
    report(Path(sys.argv[1]), Path(sys.argv[2]))
