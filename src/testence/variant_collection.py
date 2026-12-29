"""Opt-in check of selected PlanSpec bindings before pytest starts any test."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, NoReturn

import pytest

from .variant_proof import Binding, load_inventory

_RECEIPT = "testence_variant_collection"
_ABORTED = b'{"collection":"aborted"}'


def _reject(config: pytest.Config, message: str) -> NoReturn:
    from .pytest_plugin import _LIFECYCLE_KEY

    state = config.stash.get(_LIFECYCLE_KEY, None)
    if state is not None and not state.closed:
        message = state.writer.mask_text(message)
        state.collection_errors += 1
        state.writer.emit("collection.error", nodeid="testence-variant-inventory", error=message)
    raise pytest.UsageError(message)


def _rows(items: list[pytest.Item]) -> list[tuple[str, ...]]:
    from .pytest_plugin import _CONTRACT_KEY, _IDENTITY_KEY

    rows: list[tuple[str, ...]] = []
    for item in items:
        contract = item.stash.get(_CONTRACT_KEY, None)
        if contract is None:
            rows.append(())
            continue
        identity = item.stash[_IDENTITY_KEY]
        required = {
            spec.claim_id
            for spec in contract.plan.assertions
            if spec.required and spec.claim_id in contract.claims
        }
        rows.append(
            (
                identity["project_id"],
                contract.plan.id,
                contract.case_id,
                identity["variant_id"],
                contract.plan.digest,
                *sorted(required),
            )
        )
    return rows


def _check(path: Path, config: pytest.Config, rows: list[tuple[str, ...]]) -> None:
    from .pytest_plugin import _LIFECYCLE_KEY

    project = config.stash[_LIFECYCLE_KEY].settings.project_id
    try:
        expected = load_inventory(path, project).bindings.keys()
    except (OSError, ValueError) as exc:
        _reject(config, f"invalid variant inventory: {exc}")
    # Match the final negative-proof inventory. Multiple tests can legitimately
    # contribute to the same claim, so multiplicity alone is not a failure.
    actual = {Binding(row[0], row[1], row[2], row[3], claim) for row in rows for claim in row[5:]}
    if expected == actual:
        return
    lines = ["Testence variant inventory differs from the selected tests"]
    for reason, diff in (("missing", expected - actual), ("unexpected", actual - expected)):
        if diff:
            lines.append(f"{reason} ({len(diff)}):")
            lines.extend("  " + "/".join(key) for key in sorted(diff)[:5])
    _reject(config, "\n".join(lines))


class VariantCollection:
    """Check one shared inventory. xdist must also agree on the binding at each index."""

    def __init__(self, path: str) -> None:
        self.path = Path(path)
        self.directory: Path | None = None
        self.receipts: dict[Any, Path] = {}
        self.reference: bytes | None = None
        self.ready = False

    @pytest.hookimpl(wrapper=True, tryfirst=True)
    def pytest_collection_modifyitems(self) -> Iterator[None]:
        # pytest runs collection_finish in a finally block, even on a bad
        # marker. Never inspect a partially populated stash or mask that error.
        self.ready = False
        yield
        self.ready = True

    @pytest.hookimpl(optionalhook=True)
    def pytest_configure_node(self, node: Any) -> None:
        if self.directory is None:
            temporary = TemporaryDirectory(prefix="testence-bindings-")
            node.config.add_cleanup(temporary.cleanup)
            self.directory = Path(temporary.name)
        path = self.directory / f"worker-{len(self.receipts)}.json"
        self.receipts[node] = path
        node.workerinput[_RECEIPT] = str(path)

    @pytest.hookimpl(tryfirst=True)
    def pytest_collection_finish(self, session: pytest.Session) -> None:
        # xdist's normal hook sends the node IDs immediately. Close the file
        # first so the controller can reject it before the scheduler sees them.
        worker = getattr(session.config, "workerinput", None)
        if worker is None:
            if self.ready:
                _check(self.path, session.config, _rows(session.items))
            return
        try:
            with Path(worker[_RECEIPT]).open("xb") as file:
                # A worker can report a failed CollectReport and clear
                # session.items without raising from modifyitems. Its empty
                # collection is an abort, never a competing inventory.
                if self.ready and not session.testsfailed:
                    file.write(json.dumps(_rows(session.items), separators=(",", ":")).encode())
                else:
                    file.write(_ABORTED)
        except OSError:
            # The controller reports missing or incomplete receipts. Do not exit
            # just one worker and leave the scheduler waiting for its collection.
            return

    @pytest.hookimpl(optionalhook=True)
    def pytest_xdist_node_collection_finished(self, node: Any, ids: list[str]) -> None:
        try:
            data = self.receipts[node].read_bytes()
        except OSError:
            _reject(node.config, "cannot read variant bindings from worker (shared temp required)")
        if data == _ABORTED:
            _reject(node.config, "worker collection failed before variant validation")
        if self.reference is None:
            try:
                rows = json.loads(data)
            except ValueError:
                _reject(node.config, "incomplete variant bindings from worker")
            if (
                not isinstance(rows, list)
                or len(rows) != len(ids)
                or any(
                    not isinstance(row, list)
                    or (row and len(row) < 5)
                    or any(not isinstance(value, str) or not value for value in row)
                    for row in rows
                )
            ):
                _reject(node.config, "incomplete variant bindings from worker")
            _check(self.path, node.config, rows)
            self.reference = data
        elif data != self.reference:
            _reject(node.config, "workers collected different variant bindings or plan digests")
