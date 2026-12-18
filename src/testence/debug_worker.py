"""Fresh-process collection guard for the exact debug scope."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from testence.schedule import xdist_group_key, xdist_groups

_CHANGED = "debug collection changed since preflight; no test body executed"


def _snapshot(session: pytest.Session) -> dict[str, Any]:
    return {
        "nodes": [
            {
                "nodeid": item.nodeid,
                "groups": xdist_groups(item),
                "group_key": xdist_group_key(item),
                "parallel_declared": item.get_closest_marker("testence_parallel") is not None,
                "namespace_fixture": "testence_namespace" in getattr(item, "fixturenames", ()),
            }
            for item in session.items
        ],
        "files": {
            str(path): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in {item.path for item in session.items}
        },
    }


def _digest(snapshot: dict[str, Any]) -> str:
    # A worker may apply longest-first. Preserve duplicates but allow that reordering.
    snapshot["nodes"].sort(key=lambda row: row["nodeid"])
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()


def record_worker_selection(session: pytest.Session, path: str) -> None:
    """Write before xdist sends collectionfinish to its controller."""
    Path(path).write_text(_digest(_snapshot(session)), encoding="ascii")


class Selection:
    def __init__(self, path: Path, verify: bool) -> None:
        self.path, self.verify = path, verify
        self.expected_digest: str | None = None

    @pytest.hookimpl(trylast=True)
    def pytest_collection_finish(self, session: pytest.Session) -> None:
        selection = _snapshot(session)
        options = session.config.option
        selection["dist"] = getattr(options, "dist", "no")
        selection["distributed"] = bool(getattr(options, "tx", None)) and selection["dist"] != "no"
        if self.verify:
            if json.loads(self.path.read_text(encoding="utf-8")) != selection:
                raise pytest.UsageError(_CHANGED)
        else:
            self.path.write_text(json.dumps(selection), encoding="utf-8")

    @pytest.hookimpl(optionalhook=True)
    def pytest_configure_node(self, node: Any) -> None:
        # pytest.main(plugins=...) only installs Selection on the controller.
        # Each local -n worker needs its own fresh receipt, including replacements.
        if self.expected_digest is None:
            expected = json.loads(self.path.read_text(encoding="utf-8"))
            if not expected.pop("distributed") or expected.pop("dist") != node.config.option.dist:
                raise pytest.UsageError(_CHANGED)
            for row in expected["nodes"]:
                if row["group_key"] is not None:
                    row["nodeid"] += "@" + row["group_key"]
            self.expected_digest = _digest(expected)
        node.workerinput["testence_debug_receipt"] = str(self.path.with_name(uuid4().hex))

    @pytest.hookimpl(optionalhook=True)
    def pytest_xdist_node_collection_finished(self, node: Any) -> None:
        # xdist calls this before handing the collection to its scheduler.
        receipt = Path(node.workerinput["testence_debug_receipt"])
        if not receipt.is_file() or receipt.read_text(encoding="ascii") != self.expected_digest:
            raise pytest.UsageError(_CHANGED)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--run-id", required=True)
    args, pytest_args = parser.parse_known_args()
    os.environ["TESTENCE_RUN_ID"] = args.run_id
    if pytest_args and pytest_args[0] == "--":
        pytest_args = pytest_args[1:]
    return int(pytest.main(pytest_args, plugins=[Selection(args.selection, args.verify)]))


if __name__ == "__main__":
    raise SystemExit(main())
