"""Mutate copies of the first real order in memory. Keep the original run intact."""

import io
import json
import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from bench.session_scale_report import inspect_run  # noqa: E402
from bench.session_timeline import analyze  # noqa: E402


def corrupt(rows, fault):
    steps = [e for e in rows if e["kind"] == "step.start"]
    starts = steps[3]
    ends = next(e for e in rows if e["kind"] == "step.end" and e["step"] == "s4")
    visible, stored = [e for e in rows if e["kind"] == "assertion"][:2]
    first, saved, delete, empty = [e for e in rows if e["kind"] == "api.request"][:4]
    if fault == "missing":
        rows.remove(starts)
        rows.remove(ends)
    elif fault == "api":
        starts["operation"]["method"] = ends["operation"]["method"] = "post"
    elif fault == "fake":
        ends["operation"]["engine_type"] = "fake"
    elif fault == "force":
        starts["weakenings"] = ["force"]
    elif fault == "skip":
        rows.remove(visible)
    elif fault == "early":
        rows.remove(saved)
        rows.insert(rows.index(starts), saved)
    elif fault == "repair":
        rows.insert(rows.index(saved), dict(saved, method="POST"))
    elif fault == "wrong_order":
        saved["response"]["body"] = {"order": "other"}
    elif fault == "id":
        stored["assertion_id"] = visible["assertion_id"]
    elif fault == "ui":
        stored["oracle_kind"] = "ui"
    elif fault == "cleanup":
        empty["response"]["body"] = saved["response"]["body"]
    elif fault == "owner":
        # A complete extra owner context on only one worker is not a legacy run.
        for phase in ("context.create", "page.create", "context.close"):
            original = next(e for e in rows if e.get("lifecycle_phase") == phase)
            rows.insert(rows.index(original), dict(original, test=""))
    else:
        raise ValueError(fault)
    for i, e in enumerate(rows, 1):
        e["seq"] = i


def verify(root):
    original = Path.open
    path = root / "runs" / ("session-" + root.name) / "run-gw0.jsonl"
    before = path.read_bytes()
    source = [json.loads(line) for line in before.splitlines()]

    def inspect():
        return inspect_run(root, 24, channel="chromium-headless-shell")

    identity, metrics = inspect()
    for fault in (
        "missing",
        "api",
        "fake",
        "force",
        "skip",
        "early",
        "repair",
        "wrong_order",
        "id",
        "ui",
        "cleanup",
        "owner",
    ):
        rows = deepcopy(source)
        corrupt(rows, fault)
        text = "".join(json.dumps(e) + "\n" for e in rows)

        def modified(p, *args, **kwargs):
            if p == path:
                return io.StringIO(text)
            return original(p, *args, **kwargs)

        with patch.object(Path, "open", modified):
            try:
                inspect()
            except AssertionError:
                print(fault, "rejected")
            else:
                raise AssertionError(fault)
    assert path.read_bytes() == before
    assert inspect() == (identity, metrics)
    second, summary = analyze(root, 24)
    assert second["bindings_sha256"] == identity["bindings_sha256"]
    assert summary["all"]["n"] == 24
    print(summary["run_id"], summary["all"]["n"], identity["assertions"])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    verify(Path(sys.argv[1]))
