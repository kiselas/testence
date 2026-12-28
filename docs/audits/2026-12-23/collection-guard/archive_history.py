"""Compare S8-378 histories to original local packs without starting a writer or browser."""

import argparse
import hashlib
from functools import partial
from pathlib import Path

from attempt_projection import measure, prior

from testence.contracts import loads_document, validate_document
from testence.evidence import EvidenceWriter
from testence.evidence.sanitize import recorded_policy
from testence.evidence.writer import ledger_paths
from testence.triage import history

BASE = "71406cf3710beb6747e1bc9662969cc1262efd65"


def inputs(root):
    ledgers = {path.name: path for path in ledger_paths(root)}
    cases = []
    expected = []
    for path in sorted(root.rglob("pack/events.json")):
        path.resolve().relative_to(root.resolve())
        index = path.with_name("pack.json")
        index.resolve().relative_to(root.resolve())
        context = loads_document(index.read_bytes())
        raw = path.read_bytes()
        doc = loads_document(raw)
        validate_document(doc, "pack-events.schema.json")
        assert all(context[k] == value for k, value in doc["binding"].items())
        checkpoint = doc["source"]
        ledger = ledgers[checkpoint["path"]]
        size = checkpoint["bytes"]
        assert size <= ledger.stat().st_size
        with ledger.open("rb") as stream:
            prefix = stream.read(size)
        assert len(prefix) == size and hashlib.sha256(prefix).hexdigest() == checkpoint["sha256"]
        for row in doc["events"]:
            line = prefix[row["offset"] : row["offset"] + row["bytes"]]
            assert hashlib.sha256(line).hexdigest() == row["sha256"]
        start = loads_document(prefix.partition(b"\n")[0])
        assert start["kind"] == "run.start"
        policy = recorded_policy([start])
        # Only reuse the writer's redaction logic. Never activate or append to a shard.
        writer = EvidenceWriter(
            root, run_id="offline", worker="", deferred=True, redaction_policy=policy
        )
        writer.path = ledger
        writer.ledger_checkpoint = lambda cp=checkpoint: cp
        cases.append((writer, context["test"], context))
        expected.append(raw)
    assert len(cases) == 4
    return cases, expected


def project(module, cases):
    return [module.execution_history(*case).encode("utf-8") for case in cases]


def compare_archive(root, old, timed):
    cases, expected = inputs(root)

    def check(result):
        if result != expected:
            raise AssertionError("History bytes differ from archived pack")

    functions = [partial(project, module, cases) for module in (old, history)]
    for fn in functions:
        check(fn())
    print(root.name, "4 histories identical", flush=True)
    if timed:
        measure("history_ms_per_four", functions, 10, check)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("series", type=Path)
    parser.add_argument("runs", type=Path)
    args = parser.parse_args()
    old = prior("triage/history", BASE)
    for channel, run in (
        ("0-full", "r-20261225-202752-a55b62"),
        ("0-shell", "r-20261225-202943-b3043e"),
    ):
        compare_archive(args.series / channel / "runs" / run, old, True)
    for suffix in ("y", "z", "aa", "ab", "ac", "ad"):
        compare_archive(args.runs / f"s8295-ch{suffix}-pairedcss", old, suffix == "ad")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
