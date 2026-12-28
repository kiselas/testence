"""Report time by saved locator shape, never by raw selector or test parameter."""

import sys
from ast import literal_eval
from collections import defaultdict
from math import ceil
from pathlib import Path
from statistics import median

from inventory import candidate

from testence.engine import Target
from testence.engine.outcome_snapshot import _LIST
from testence.engine.playwright_wait import scan_css_syntax
from testence.evidence import read_serial_ledger

BANQUETS = Target("css", 'a[href="/banquets"]').describe()


def shape(target):
    if ":has(" not in target:
        return "other"
    child, sep, _ = target.partition(" within=(")
    kind = child.partition("=")[0]
    if sep:
        return f"scoped-{kind}" if candidate(target, kind) else "other-has"
    if kind == "css":
        try:
            css = literal_eval(child.removeprefix("css="))
        except (ValueError, SyntaxError):
            return "other-has"
        if isinstance(css, str) and _LIST.fullmatch(css) and scan_css_syntax(css):
            return "direct"
    return "other-has"


def profile(events):
    times = defaultdict(list)
    starts = {}
    seen = set()
    ends = set()
    assert events[0]["kind"] == "run.start" and events[-1]["kind"] == "run.end"
    for event in events:
        kind = event["kind"]
        if kind == "test.start":
            proof = event["proof_id"]
            assert proof and proof not in seen
            seen.add(proof)
        elif kind == "test.end":
            proof = event["proof_id"]
            assert proof in seen and proof not in ends
            assert not any(key[0] == proof for key in starts)
            ends.add(proof)
        if kind not in {"step.start", "step.end"}:
            continue
        key = tuple(
            event[k]
            for k in (
                "proof_id",
                "worker",
                "project_id",
                "case_id",
                "variant_id",
                "attempt_id",
                "step",
            )
        )
        assert key[0] in seen and key[0] not in ends
        if kind == "step.start":
            assert key not in starts
            starts[key] = event.get("target") or ""
            continue
        target = starts.pop(key)
        method = (event.get("operation") or {}).get("method")
        if method not in {"click", "fill", "expect_text", "expect_visible", "expect_together"}:
            continue
        group = shape(target) if method == "expect_text" else "-"
        if method == "click" and target == BANQUETS:
            group = "banquets"
        ms = event["duration_ms"]
        assert type(ms) in {int, float} and 0 <= ms < float("inf")
        times[method, event["status"], group].append((ms, event["seq"]))
    assert not starts and seen == ends and seen
    return len(seen), times


def report(root):
    count, times = profile(read_serial_ledger(root))
    print(root.name, "cases", count)
    for (method, status, group), values in sorted(times.items()):
        durations = sorted(ms for ms, seq in values)
        # Expose event numbers only. Step duration includes diagnostic work.
        slow = [(ms, seq) for ms, seq in values if ms > 400]
        print(
            method,
            status,
            group,
            len(values),
            round(sum(durations), 1),
            round(median(durations), 2),
            durations[ceil(0.95 * len(values)) - 1],
            len(slow),
            round(sum(ms for ms, seq in slow), 1),
            [seq for ms, seq in slow] if group in {"direct", "banquets"} else [],
        )


if __name__ == "__main__":
    for directory in sys.argv[1:]:
        report(Path(directory))
