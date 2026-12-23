"""Require independent order, manifest and case checks on private copies of run 476."""

import hashlib
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from serial_guards import move_observation
from stand.login_timing import read_events, summary
from stand.review_ui import load_review

from testence.export import LoadedRun


def baseline(root: Path) -> dict:
    opened = []
    original = Path.open

    def track(self, *args, **kwargs):
        if self.parent == root:
            opened.append(self.name)
        return original(self, *args, **kwargs)

    with (
        patch.object(Path, "open", track),
        patch.object(LoadedRun, "from_events", wraps=LoadedRun.from_events) as build,
    ):
        cases, run, logins = load_review(root, with_logins=True)
    if opened != ["run.jsonl", "manifest.json"] or build.call_count != 1:
        raise ValueError("extra content reads or model builds")
    if len(cases) != 164 or len(run.events) != 25117 or logins["logins"] != 63:
        raise ValueError("unexpected baseline")
    return {"opens": opened, "model_builds": build.call_count}


def check(root: Path, expected: tuple[str, ...]) -> dict:
    result = {}
    for mode in ("login", "review", "combined"):
        try:
            if mode == "login":
                summary(read_events(root, serial=True), serial=True)
            else:
                load_review(root, with_logins=mode == "combined")
        except ValueError as exc:
            if not any(reason in str(exc) for reason in expected):
                raise ValueError("wrong rejection", mode) from None
            result[mode] = "rejected"
        else:
            raise ValueError("invalid input accepted", mode)
    return result


def probe(source: Path) -> dict:
    data = (source / "run.jsonl").read_bytes()
    manifest = (source / "manifest.json").read_bytes()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / source.name
        root.mkdir()
        ledger = root / "run.jsonl"
        index = root / "manifest.json"
        ledger.write_bytes(data)
        index.write_bytes(manifest)
        result = {"baseline": baseline(root)}

        ledger.write_bytes(b" " + data)
        result["stale_manifest"] = check(root, ("manifest_digest",))
        ledger.write_bytes(data)
        worker = root / "run-gw0.jsonl"
        worker.write_bytes(data[: data.index(b"\n") + 1])
        result["unlisted_worker"] = check(root, ("controller ledger",))
        worker.unlink()

        moved = move_observation(data)
        doc = json.loads(manifest)
        (entry,) = doc["ledgers"]
        for renumber in (False, True):
            if renumber:
                # The sequence guard alone cannot detect an observation moved
                # outside a completed attempt after rebuilding the line numbers.
                lines = []
                for i, line in enumerate(moved.splitlines(keepends=True), 1):
                    row = json.loads(line)
                    if row["seq"] != i:
                        row["seq"] = i
                        line = json.dumps(row).encode("ascii") + b"\n"
                    lines.append(line)
                moved = b"".join(lines)
            entry.update(bytes=len(moved), sha256=hashlib.sha256(moved).hexdigest())
            ledger.write_bytes(moved)
            index.write_text(json.dumps(doc), encoding="utf-8")
            if renumber:
                result["renumbered"] = check(root, ("Missing successful proof", "late observation"))
            else:
                result["late_assertion"] = check(root, ("invalid serial sequence",))
    return result


if __name__ == "__main__":
    print(json.dumps(probe(Path(sys.argv[1]))))
