"""Join the four synthetic banquet receipts to the cost of each post-step read."""

import json
import sys
from ast import literal_eval
from collections import Counter
from pathlib import Path

from read_cost import TAG, allowed

from testence.engine.playwright_wait import scan_css_syntax
from testence.evidence import read_serial_ledger


def classify(event, assertion, row):
    method = (event.get("operation") or {}).get("method") or "untyped"
    if method != "expect_text":
        return method
    assert assertion["oracle_kind"] == "ui" and assertion["outcome"] == "passed"
    expected = assertion["expected"]
    target = expected["target"]
    if (
        expected.get("unique")
        or not expected.get("exact")
        or not target.startswith("css=")
        or " within=" in target
        or " nth=" in target
    ):
        return "other text"
    css = literal_eval(target[4:])
    if not allowed(css):
        # Size additional cohorts without widening the prototype's grammar.
        if scan_css_syntax(css) and TAG.fullmatch(css.rsplit(" ", 1)[-1]):
            if ":has(" in css:
                return "other CSS with has"
            if ">" in css:
                return "other CSS with child"
            return "other CSS with text tag"
        return "other CSS"
    assert scan_css_syntax(css)
    assert row["selector"] == "css" and not row["scoped"]
    return "row" if ":has(" in css else "direct"


def profile(suite, output, letter):
    prefix = f"s8295-ch{letter}"
    name = f"{prefix}-pairedcss"
    events = read_serial_ledger(suite / "runs" / name)
    data = json.loads((output / prefix / name / "fingerprints-cost.json").read_bytes())
    assert data["unmatched"] == 0
    by_seq = {r["seq"]: r for r in data["rows"]}
    assert len(by_seq) == len(data["rows"])
    receipts = {}
    counts, reads, empty = Counter(), Counter(), Counter()
    seen = set()
    signatures = []
    cases = set()
    for event in events:
        assert event["run_id"] == name
        kind = event["kind"]
        if kind == "run.end":
            terminal = event
        if kind not in {"assertion", "step.end"}:
            continue
        key = event["proof_id"], event.get("step")
        if kind == "assertion":
            if event["oracle_kind"] == "ui":
                receipts.setdefault(key, []).append(event)
            continue
        if event["status"] != "ok":
            continue
        seq = event["seq"]
        assert seq not in seen
        seen.add(seq)
        row = by_seq[seq]
        if not row["read"]:
            assert row["selector"] == "none"
            continue
        assert not row["snapshot"] and row["ns"] >= row["read"] > 0
        observations = receipts.get(key, [])
        if (event.get("operation") or {}).get("method") == "expect_text":
            assert len(observations) == 1
        item = observations[0] if observations else None
        group = classify(event, item, row)
        counts[group] += 1
        reads[group] += row["read"]
        if not row["present"]:
            empty[group] += 1
        if group in ("row", "direct"):
            signatures.append((event["case_id"], item["assertion_id"], group))
            cases.add(event["case_id"])
    assert seen == set(by_seq)
    assert counts["row"] == 28 and counts["direct"] == 141
    assert sum(counts.values()) == 1920
    assert all(not empty[g] for g in ("row", "direct"))
    assert len(cases) == 24 and len(set(signatures)) == len(signatures)
    assert terminal["passed"] == 20 and terminal["failed"] == 4
    duration = terminal["duration_ms"]
    eligible = (reads["row"] + reads["direct"]) / 1e6
    print(name, len(seen), sum(counts.values()), len(cases), "cases with candidates")
    print(
        "run ms",
        duration,
        "candidate read ms",
        round(eligible, 2),
        "% of run",
        round(100 * eligible / duration, 3),
    )
    for group, ns in reads.most_common():
        print(group, counts[group], "empty", empty[group], "ms", round(ns / 1e6, 2))
    return sorted(signatures)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    groups = [profile(Path(sys.argv[1]), Path(sys.argv[2]), tag) for tag in "klno"]
    assert all(items == groups[0] for items in groups)
    print("same eligible assertions", len(groups[0]))
