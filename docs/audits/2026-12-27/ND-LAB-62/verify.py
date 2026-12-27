"""Audit one-byte controls and inject ledger defects in memory only."""

import io
import json
import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from bench.session_scale_report import inspect_run  # noqa: E402
from testence.export import LoadedRun  # noqa: E402

CHANNEL = "chromium-headless-shell"


def controls(root):
    off, _ = inspect_run(root / "byte-off", 8, channel=CHANNEL)
    assert off["assertions"] == 16 and "form_checks" not in off
    path = root / "byte-on"
    assert not (path / "result.json").exists()
    assert json.loads((path / "ci.json").read_bytes())["final_exit"] != 0
    run = LoadedRun.from_directory(path / "runs/session-byte-on")
    broken = {t.proof_id for t in run.tests if t.status == "broken"}
    assert (
        broken
        and len(run.tests) == len(broken) + sum(t.status == "not_run" for t in run.tests) == 8
    )
    notes = [e for e in run.events if "form_integrity" in e]
    assert len(notes) == len(broken) and {e["proof_id"] for e in notes} == broken
    for note in notes:
        assert note["kind"] == "note" and note["form_integrity"] == "changed"
        proof = [e for e in run.events if e.get("proof_id") == note["proof_id"]]
        assert [(e["assertion_id"], e["outcome"]) for e in proof if e["kind"] == "assertion"] == [
            ("a.visible", "passed"),
            ("a.stored", "passed"),
        ]
        assert [e["method"] for e in proof if e["kind"] == "api.request"] == [
            "GET",
            "GET",
            "DELETE",
            "GET",
        ]
    print("changed", len(notes), "not_run", 8 - len(notes))


def reject(root):
    ledger = root / "runs/session-p0-form/run-gw0.jsonl"
    result = root / "result.json"
    before = ledger.read_bytes()
    source = [json.loads(line) for line in before.splitlines()]
    original = Path.open

    def inspect():
        return inspect_run(root, 32, channel=CHANNEL)

    accepted = inspect()
    assert accepted[0]["form_checks"] == 32
    for fault in (
        "missing",
        "duplicate",
        "early",
        "late",
        "wrong_id",
        "changed",
        "api",
        "skip",
        "count",
        "flag",
    ):
        rows = deepcopy(source)
        data = json.loads(result.read_bytes())
        note = next(e for e in rows if "form_integrity" in e)
        if fault == "missing":
            rows.remove(note)
        elif fault == "duplicate":
            rows.insert(rows.index(note), dict(note))
        elif fault in ("early", "late"):
            target = next(
                e for e in rows if e["kind"] == ("api.request" if fault == "early" else "test.end")
            )
            rows.remove(note)
            rows.insert(rows.index(target), note)
        elif fault == "wrong_id":
            note["proof_id"] = "other"
        elif fault == "changed":
            note["form_integrity"] = "changed"
        elif fault == "api":
            for e in rows:
                if e.get("step") == "s4" and e["kind"] in ("step.start", "step.end"):
                    e["operation"]["method"] = "post"
        elif fault == "skip":
            rows.remove(next(e for e in rows if e["kind"] == "assertion"))
        elif fault == "count":
            data["form_checks"] -= 1
        elif fault == "flag":
            del data["form_checks"]
        text = "".join(json.dumps(dict(e, seq=i)) + "\n" for i, e in enumerate(rows, 1))

        def modified(p, *args, **kwargs):
            if p == ledger:
                return io.StringIO(text)
            if p == result:
                return io.StringIO(json.dumps(data))
            return original(p, *args, **kwargs)

        with patch.object(Path, "open", modified):
            try:
                inspect()
            except AssertionError:
                print(fault, "rejected")
            else:
                raise AssertionError(fault)
    assert ledger.read_bytes() == before and inspect() == accepted


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    folder = Path(sys.argv[1])
    controls(folder)
    reject(folder / "pairs/p0-form")
