"""Synthetic counterexamples only. Never edit tests, ledgers or real corpus receipts."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "bench" / "corpus"))
import run as corpus  # noqa: E402


def probe(status):
    item = next(i for i in corpus.ITEMS if i.id == "D-40-first-interaction-swallowed")
    events = [
        {"kind": "test.end", "test": name, "status": status if key == "paging" else "passed"}
        for key, name in corpus.CLAIMS.items()
    ]
    events.append({"kind": "run.end", "run_status": "passed" if status == "skipped" else "failed"})
    result = subprocess.CompletedProcess([], int(status != "skipped"), "", "")
    with tempfile.TemporaryDirectory() as scratch:

        def finish(*args, **kwargs):
            (Path(scratch) / f"{item.id}-1").mkdir()
            return result

        with (
            patch.object(corpus.subprocess, "run", finish),
            patch.object(corpus, "load_run", return_value=events),
        ):
            record = corpus.run_item(item, 0, Path(scratch), 1, "synthetic")
            return corpus.evaluate(item, record)


if __name__ == "__main__":
    print(
        json.dumps(
            {status: probe(status) for status in ("skipped", "broken", "aborted", "not_run")},
            indent=2,
        )
    )
