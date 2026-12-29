"""Separate ledger redaction, serialization and I/O in a live NextDish collection."""

import argparse
import json
from pathlib import Path
from statistics import median

from nextdish import prepare
from nextdish_pairs import sample
from pairs import HOOK

# The hook lives in a disposable copy. Measure at the writer boundary so only
# top-level calls count. Never copy or save intermediate unredacted fields.
TIMER = """
from testence.evidence import writer
from testence.pytest_plugin import _TestContract

def measure(owner, attribute, name):
    original=getattr(owner,attribute)
    def measured(*args,**kwargs):
        start=perf_counter_ns()
        try:
            return original(*args,**kwargs)
        finally:
            times[name]=times.get(name,0)+(perf_counter_ns()-start)/1e6
    setattr(owner,attribute,measured)

"""
SETUP = """
    measure(_TestContract, "ledger_context","context")
    measure(writer, "sanitize","mask")
    measure(writer.Event,"to_json","json")
    measure(writer.EvidenceWriter,"_append","append")
    measure(writer.EvidenceWriter,"_write_run_manifest","manifest")
    measure(writer.EvidenceWriter,"_emit","emit")
"""
FIELDS = ("process", "contracts", "finish", "context", "emit", "mask", "json", "append", "manifest")


def measure(repo, out, old, current, rounds):
    source, inventory = prepare(repo, out)
    with (source / "_collection_times.py").open("x", encoding="utf-8") as hook:
        anchor = "    assert session.config.option.collectonly"
        assert HOOK.count(anchor) == 1
        hook.write(HOOK.replace(anchor, anchor + SETUP) + TIMER)
    arms = {"old": old}
    if current:
        arms["new"] = current
    values = {name: [] for name in arms}
    seen = set()
    reference = None
    with (out / "summary.jsonl").open("x", encoding="utf-8") as log:
        for i in range(-1, rounds):
            for name in list(arms) if i % 2 == 0 else list(reversed(arms)):
                row, cases, run = sample(source, inventory, out / f"{i}-{name}", arms[name], False)
                if reference is None:
                    reference = cases
                assert reference == cases and run not in seen
                seen.add(run)
                assert all(row[field] > 0 for field in FIELDS)
                log.write(json.dumps(dict(pair=i, arm=name, times=row, run=run)) + "\n")
                log.flush()
                if i >= 0:
                    values[name].append(row)
            print("round", i, run, flush=True)
    for field in FIELDS:
        before = [row[field] for row in values["old"]]
        result = [median(before)]
        if current:
            after = [row[field] for row in values["new"]]
            delta = [a - b for a, b in zip(before, after, strict=True)]
            result.extend(
                [
                    median(after),
                    100 * sum(delta) / sum(before),
                    median(delta),
                    sum(d > 0 for d in delta),
                ]
            )
        print(field, *(round(v, 3) for v in result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("old", type=Path)
    parser.add_argument("current", type=Path, nargs="?")
    parser.add_argument("--rounds", type=int, default=12)
    args = parser.parse_args()
    measure(
        args.repo,
        args.out.resolve(),
        args.old.resolve(),
        args.current and args.current.resolve(),
        args.rounds,
    )
