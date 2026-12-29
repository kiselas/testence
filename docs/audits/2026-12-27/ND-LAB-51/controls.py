"""Recheck corrupted in-memory copies of the pilot. Never edit the raw run."""

import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from report import read, read_raw_run, validate


def expect_rejection(path, label, patcher):
    with patcher:
        try:
            validate(path, "shell", True)
        except AssertionError:
            print("rejected", label)
            return
    raise AssertionError(f"accepted {label}")


def check(path):
    validate(path, "shell", True)
    manifest = read(path / "result.json")
    ledger = list(read_raw_run(path / "runs" / manifest["run_id"]))
    for label, change in (
        ("wrong channel", {"channel": "chromium"}),
        ("wrong plan", {"plan_sha256": "0" * 64}),
        ("unexpected POST", {"counts": dict(manifest["counts"], **{"POST /save": 13})}),
    ):

        def changed_manifest(file, change=change):
            if file == path / "result.json":
                return dict(manifest, **change)
            return read(file)

        with patch("measure.read", side_effect=changed_manifest):
            expect_rejection(path, label, patch("report.read", side_effect=changed_manifest))

    first = next(i for i, e in enumerate(ledger) if e["kind"] == "assertion")
    click = next(
        i
        for i, e in enumerate(ledger)
        if e["kind"] == "step.start" and (e.get("operation") or {}).get("method") == "click"
    )
    for label, index, change in (
        ("missing assertion", first, None),
        ("duplicate binding", first, dict(assertion_id="a.stored", claim_id="stored")),
        ("substituted action", click, dict(operation=dict(method="post"))),
        ("weakened click", click, dict(weakenings=["force"])),
    ):
        clone = deepcopy(ledger)
        if change is None:
            del clone[index]
        else:
            clone[index].update(change)
        expect_rejection(path, label, patch("measure.read_raw_run", return_value=clone))

    def lost_reply(file):
        data = read(file)
        if file.name == "node-gw0.json":
            _, _, start, end = next(r for r in data["calls"] if r[1] == "click")
            (row,) = [
                r for r in data["cdp"] if r[4] == "checkElementStates" and start <= r[2] < end
            ]
            row[3] = None
        return data

    expect_rejection(path, "missing action reply", patch("report.read", side_effect=lost_reply))
    # Process validation must reject a mismatched binary despite a matching channel.
    original = Path.read_text

    def changed(file, *args, **kwargs):
        if file.name == "node-gw2.json.browser":
            return "chrome.exe"
        return original(file, *args, **kwargs)

    expect_rejection(path, "wrong executable", patch.object(Path, "read_text", changed))
    validate(path, "shell", True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    check(Path(sys.argv[1]) / "pilot")
