"""Cross-check writer costs and output without another browser launch."""

import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median
from unittest.mock import patch

from replay import ENVELOPE, EvidenceWriter, prepare, rules, sample


def counts(root, tables, bound):
    rows = sample(root)
    test = "tests/test_inventory.py::test_variant[unit-label-and-result-0]"
    for arm, fields in enumerate(tables):
        with EvidenceWriter(
            root, run_id="source", worker="", project_id="synthetic", deferred=True
        ) as w:
            if bound:
                w.bind_test(test, identity={"case_id": "fixed"}, claims=["unit"])
            seen = Counter()
            original = rules._sensitive_key

            def record(key, policy):
                seen[key] += 1
                return original(key, policy)

            with (
                patch.object(rules, "_ORDINARY_FIELDS", fields),
                patch.object(rules, "_sensitive_key", record),
            ):
                for event in rows:
                    w.emit(
                        event["kind"], test, **{k: v for k, v in event.items() if k not in ENVELOPE}
                    )
            print("full key checks", bound, arm, sum(seen.values()), seen.most_common(5))


def compare_bytes(path):
    raw = (path / "source/run.jsonl").read_bytes()
    assert raw.endswith(b"\n") and b"\r" not in raw
    lines = raw.splitlines()
    assert len(lines) == 4576
    expected = []
    for i, line in enumerate(lines):
        row = json.loads(line)
        assert row["seq"] == i + 1 and row["event_id"] == f"controller:{i + 1}"
        assert line == json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode()
        for key in ("seq", "ts", "event_id"):
            row.pop(key)
        content = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        if i < 104:
            expected.append(content)
        else:
            assert content == expected[i % 104]
    print(path.name, "same ordered payloads", len(lines))


def latencies(path):
    def read(file):
        return [json.loads(line) for line in (path / file).read_text(encoding="utf-8").splitlines()]

    steps = [e for e in read("source/run.jsonl") if e["kind"] == "step.end"]
    rows = [r for r in read("cycles.jsonl") if r["i"] >= 0 and r["fault"] == "ok"]
    assert len(rows) == 40
    print(path.name)
    for arm in (0, 1):
        chosen = {r["case"]: r for r in rows if r["arm"] == arm}
        assert len(chosen) == 20
        slow = [
            (e["test"], e["step"], e["duration_ms"], round(chosen[e["test"]]["write"], 2))
            for e in steps
            if e["test"] in chosen and e["duration_ms"] >= 400
        ]
        print(arm, "slow steps and cycle write ms", slow)
    a, b = [[r["write"] for r in rows if r["arm"] == arm] for arm in (0, 1)]
    assert len(a) == len(b) == 20
    print("write totals", round(sum(a), 3), round(sum(b), 3))
    return [y - x for x, y in zip(a, b, strict=True)]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    tables = prepare(root)
    diffs = []
    for mode in ("bound", "direct"):
        counts(root, tables, mode == "bound")
        compare_bytes(root / mode)
        for size in (2, 100):
            diffs.extend(latencies(root / f"{mode}{size}"))
    print(
        "writer",
        len(diffs),
        "pairs",
        sum(d < 0 for d in diffs),
        "faster",
        "median",
        round(median(diffs), 3),
    )
