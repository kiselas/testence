"""Exercise three independent consumers on temporary copies of NextDish run 476."""

import hashlib
import json
import sys
import tempfile
from pathlib import Path

from stand.compare import read
from stand.login_timing import read_events, summary

from testence.export import LoadedRun


def consumers(folder: Path) -> dict[str, bool]:
    """True means that this particular check accepted its input, even on a red suite."""
    try:
        cases = len(read(folder)) == 164
    except ValueError:
        cases = False
    try:
        summary(read_events(folder, serial=True), serial=True)
        logins = True
    except ValueError:
        logins = False
    run = LoadedRun.from_directory(folder)
    return {
        "cases": cases,
        "logins": logins,
        "intact_model": not run.integrity_errors and len(run.tests) == 164,
    }


def move_observation(data: bytes) -> bytes:
    lines = data.splitlines(keepends=True)
    index = None
    for i, line in enumerate(lines):
        event = json.loads(line)
        if event["kind"] == "test.start":
            index = None
        elif event["kind"] == "assertion":
            index = i
        elif event["kind"] == "test.end" and event["status"] == "passed" and index is not None:
            lines.insert(i, lines.pop(index))
            return b"".join(lines)
    raise ValueError("no complete attempt")


def probe(source: Path) -> dict:
    data = (source / "run.jsonl").read_bytes()
    manifest = (source / "manifest.json").read_bytes()
    result = {}
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / source.name
        root.mkdir()
        ledger = root / "run.jsonl"
        index = root / "manifest.json"
        ledger.write_bytes(data)
        index.write_bytes(manifest)
        result["baseline"] = consumers(root)
        if not all(result["baseline"].values()):
            raise ValueError("baseline rejected")

        # Legal JSON whitespace changes the bytes without changing any record.
        ledger.write_bytes(b" " + data)
        result["stale_manifest"] = consumers(root)
        ledger.write_bytes(data)
        worker = root / "run-gw0.jsonl"
        worker.write_bytes(data[: data.index(b"\n") + 1])
        result["unlisted_worker"] = consumers(root)
        worker.unlink()

        # Keep all timestamps and sequence numbers, move the assertion past test.end.
        moved = move_observation(data)
        doc = json.loads(manifest)
        (entry,) = doc["ledgers"]
        entry.update(bytes=len(moved), sha256=hashlib.sha256(moved).hexdigest())
        ledger.write_bytes(moved)
        index.write_text(json.dumps(doc), encoding="utf-8")
        result["late_assertion"] = consumers(root)
    if (
        result["stale_manifest"]["intact_model"]
        or result["unlisted_worker"]["intact_model"]
        or result["late_assertion"]["cases"]
    ):
        raise ValueError("lost an existing guard")
    return result


if __name__ == "__main__":
    print(json.dumps(probe(Path(sys.argv[1]))))
