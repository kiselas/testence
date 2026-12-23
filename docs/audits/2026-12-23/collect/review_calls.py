"""Estimate exposure to early exits, using call sites from a trusted local serial replay.

The Python sources are parsed, never imported. No observed values, names of steps,
URLs, paths outside the test root or exception messages are included in output.
"""

import ast
import json
import re
import sys
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

from testence.evidence import read_serial_ledger

MODULE = re.compile(r"[A-Za-z_][A-Za-z_0-9]*\.py")


def modules(path):
    if path.is_dir():
        for file in sorted(path.glob("*.py")):
            if MODULE.fullmatch(file.name):
                yield file.name, file.read_text(encoding="utf-8-sig")
        return
    with tarfile.open(path, "r:") as archive:
        for member in archive:
            if member.isfile() and MODULE.fullmatch(member.name):
                with archive.extractfile(member) as stream:
                    yield member.name, stream.read().decode("utf-8-sig")


def index(files):
    groups = defaultdict(set)
    sites = defaultdict(list)
    for name, source in files:
        for call in ast.walk(ast.parse(source)):
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
                continue
            method = call.func.attr
            if method in {"step", "soft", "native"} and call.args:
                title = call.args[0]
                if isinstance(title, ast.Constant) and isinstance(title.value, str):
                    groups[title.value].add((method, name, call.lineno))
            if method == "verify":
                options = [k.value for k in call.keywords if k.arg == "collect"]
                mode = "plain"
                if options:
                    opt = options[0]
                    mode = (
                        "collect"
                        if isinstance(opt, ast.Constant) and opt.value is True
                        else "other"
                    )
                sites[f"{name}:{call.lineno}"].append(mode)
    return {title for title, loc in groups.items() if {m for m, _, _ in loc} == {"soft"}}, sites


def review(events, files):
    groups, sites = index(files)
    active = None
    stack = []
    required = {}
    attempts = set()
    seen = set()
    counts = Counter()
    findings = defaultdict(list)
    for e in events:
        kind = e["kind"]
        if kind == "test.start":
            if active is not None or not e.get("proof_id"):
                raise ValueError("invalid test boundary")
            active = e["proof_id"]
            if active in attempts:
                raise ValueError("duplicate attempt")
            attempts.add(active)
            seen.clear()
            if len({a["id"] for a in e["assertions"]}) != len(e["assertions"]):
                raise ValueError("duplicate assertion declaration")
            required = {
                a["id"]: (a["claim_id"], a["oracle"])
                for a in e["assertions"]
                if a.get("required", True)
            }
            counts["tests"] += 1
        if kind not in {"step.start", "step.end", "assertion", "test.end"}:
            continue
        if active is None or e.get("proof_id") != active:
            raise ValueError("unscoped event")
        if kind == "test.end":
            if stack:
                raise ValueError("unfinished step")
            active = None
        elif kind == "step.start":
            scope = [] if e["intent"] in groups else None
            if scope is not None:
                counts["groups"] += 1
            stack.append((e["step"], scope))
        elif kind == "step.end":
            if not stack or stack[-1][0] != e["step"]:
                raise ValueError("crossed steps")
            _, scope = stack.pop()
            if scope is not None:
                for i, entry in enumerate(scope):
                    if entry is not None:
                        site, key = entry
                        findings[site].append((len(scope) - i - 1, key))
        elif e.get("assertion_id") in required:
            if e["assertion_id"] in seen:
                raise ValueError("duplicate required result")
            seen.add(e["assertion_id"])
            if required[e["assertion_id"]] != (e["claim_id"], e["oracle_kind"]):
                raise ValueError("different required proof")
            # A nested explicit check already owns its own failure. Count its
            # result among later observations but do not flag its comparison.
            for _, scope in stack:
                if scope is not None:
                    scope.append(None)
            if not stack or stack[-1][1] is None or e["oracle_kind"] not in ("custom", "api"):
                continue
            site = e.get("source")
            if len(sites.get(site, ())) != 1:
                counts["unresolved"] += 1
                continue
            mode = sites[site][0]
            counts[mode] += 1
            if mode == "plain":
                key = e["assertion_id"]
                stack[-1][1][-1] = (site, key if re.fullmatch(r"[a-z0-9._-]{1,128}", key) else "")
    if not counts["tests"] or active is not None:
        raise ValueError("incomplete replay")
    return {
        "counts": dict(counts),
        "sites": {
            key: {
                "calls": len(values),
                "max_later_required": max(values)[0],
                "example_id": max(values)[1],
            }
            for key, values in sorted(findings.items())
        },
    }


if __name__ == "__main__":
    run = Path(sys.argv[1])
    ledger = read_serial_ledger(run)
    if any(e["run_id"] != run.name for e in ledger):
        raise ValueError("run identity differs")
    print(json.dumps(review(ledger, modules(Path(sys.argv[2])))))
