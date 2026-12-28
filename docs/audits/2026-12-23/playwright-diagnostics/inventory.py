"""Count saved step fingerprints by selector family. Never print labels or selectors."""

import json
import sys
from ast import literal_eval
from collections import Counter
from pathlib import Path

from testence.engine.outcome_snapshot import _LIST
from testence.engine.playwright_wait import scan_css_syntax
from testence.evidence import read_serial_ledger


def candidate(target, kind):
    child, sep, owner = target.partition(" within=(css=")
    if not sep or kind not in {"role", "label", "css"} or " nth=" in child:
        return False
    try:
        css = literal_eval(owner.removesuffix(")"))
        match = _LIST.fullmatch(css)
        if not match or match[3] or ">>" in css:
            return False
        if kind == "css":
            return scan_css_syntax(literal_eval(child.removeprefix("css=")))
        return True
    except (ValueError, TypeError, SyntaxError):
        return False


def audit(root):
    events = read_serial_ledger(root)
    assert events[-1]["kind"] == "run.end"
    counts, ids = Counter(), set()
    scoped = Counter()
    started = {}
    for e in events:
        if e["kind"] == "test.start":
            ids.add(e["proof_id"])
        if e["kind"] not in ("step.start", "step.end"):
            continue
        key = (e["proof_id"], e["step"])
        if e["kind"] == "step.start":
            assert key not in started
            started[key] = e.get("target")
            continue
        target = started.pop(key)
        if not (e.get("fingerprint") and target):
            continue
        assert e["status"] == "ok" and e["proof_id"] in ids
        kind = target.partition("=")[0]
        if kind not in {"css", "role", "label", "testid", "text", "placeholder"}:
            kind = "other"
        if " within=(" in target:
            if candidate(target, kind):
                scoped[kind] += 1
            owner = "css" if " within=(css=" in target else "semantic"
            marker = "+row" if ":has(" in target else ""
            kind = f"within-{owner}{marker}/{kind}"
        elif kind == "css":
            kind = "css-row" if ":has(" in target else "css-other"
        counts[kind] += 1
    assert not started
    print(
        json.dumps(
            {
                "run": root.name,
                "cases": len(ids),
                "total": sum(counts.values()),
                "counts": counts,
                "scoped": scoped,
            }
        )
    )


if __name__ == "__main__":
    for directory in sys.argv[1:]:
        audit(Path(directory))
