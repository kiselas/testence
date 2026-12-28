"""Negative controls exercise the joins even when file hashes are bypassed."""

import sys
from pathlib import Path

from step_sources import read_capture, signature, sources


def controls(suite, root):
    name, events, clock, fingerprints, scans = read_capture(suite, root, "y")
    base = signature(name, events)
    sources(events, clock, fingerprints, scans)
    rejected = 0

    def reject(function, *args):
        nonlocal rejected
        try:
            function(*args)
        except (ValueError, AssertionError):
            rejected += 1
        else:
            raise AssertionError("incorrect attribution accepted")

    def change(kind, **fields):
        i = next(i for i, e in enumerate(events) if e["kind"] == kind)
        rows = events.copy()
        rows[i] = dict(rows[i], **fields)
        return rows

    for key in ("run", "run_id", "worker", "proof_id", "variant_id", "attempt_id", "case_id"):
        reject(signature, name, change("step.end", **{key: "wrong"}))
    reject(signature, name, change("step.start", seq=True))
    i = next(i for i, e in enumerate(events) if "browser_context" in e.get("operation", {}))
    altered = events.copy()
    altered[i] = dict(events[i], operation=dict(events[i]["operation"], browser_context="foreign"))
    reject(signature, name, altered)
    # A consistent renaming of a transient ID must keep the same grouping.
    remapped = [
        dict(e, operation=dict(e["operation"], browser_context="renamed"))
        if "browser_context" in e.get("operation", {})
        else e
        for e in events
    ]
    assert signature(name, remapped) == base
    assert signature(name, change("assertion", actual=["changed", "type"])) != base
    assert signature(name, change("oracle", ok="false")) != base
    reject(sources, change("step.start", depth=7), clock, fingerprints, scans)
    reject(sources, change("step.end", children=123), clock, fingerprints, scans)
    reject(sources, events, clock[:-1], fingerprints, scans)
    reject(sources, events, clock, fingerprints, scans[::-1])
    reject(sources, events, clock, dict(fingerprints, unmatched=1), scans)
    _, _, foreign_clock, _, _ = read_capture(suite, root, "z")
    reject(sources, events, foreign_clock, fingerprints, scans)
    assert rejected == 15
    print("rejected", rejected, "changed signatures", 2, "equivalent rename", 1)


if __name__ == "__main__":
    controls(Path(sys.argv[1]), Path(sys.argv[2]))
