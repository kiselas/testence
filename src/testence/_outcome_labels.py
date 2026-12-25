"""Disambiguate quality errors without publishing test parameters or proof IDs."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from .export import LoadedRun, Test
from .identity import EVIDENCE_SCHEMA

_WORKER = re.compile(r"controller|gw(?:0|[1-9][0-9]{0,5})")


def _reference(start: dict[str, Any], event: dict[str, Any], test: Test, run_id: str) -> str | None:
    worker, seq = event.get("worker"), event.get("seq")
    if (
        type(worker) is not str
        or not _WORKER.fullmatch(worker)
        or type(seq) is not int
        or not 1 <= seq < 2**63
        or not run_id
        or not test.nodeid
        or not test.project_id
        or not test.case_id
        or not test.variant_id
        or not test.attempt_id.startswith(f"attempt-{worker}-")
        or event.get("rerun")
        or event.get("status") != test.status
        or event.get("assurance") != test.assurance
        or type(start.get("seq")) is not int
        or not 1 <= start["seq"] < seq
        or start.get("event_id") != f"{worker}:{start['seq']}"
    ):
        return None
    for boundary in (start, event):
        if (
            boundary.get("v") != EVIDENCE_SCHEMA
            or boundary.get("source_schema")
            or boundary.get("synthetic")
            or boundary.get("worker") != worker
            or boundary.get("run_id") != run_id
            or boundary.get("project_id") != test.project_id
            or boundary.get("case_id") != test.case_id
            or boundary.get("variant_id") != test.variant_id
            or boundary.get("attempt_id") != test.attempt_id
            or boundary.get("nodeid") != test.nodeid
        ):
            return None
    ref = f"{worker}:{seq}"
    return ref if event.get("event_id") == ref else None


class OutcomeLabels:
    """Resolve ambiguous names on demand in at most two batches per review."""

    def __init__(self, run: LoadedRun) -> None:
        self.run = run
        self._labels: dict[str, str] = {}
        self._pending: dict[str, Test] | None = None

    def __call__(self, test: Test) -> str:
        if self._pending is None:
            self._pending = self._ambiguous()
        if test.proof_id in self._pending:
            # A large inventory may share a single masked name. Resolve ordinary
            # failures together, without formatting every successful neighbour.
            if _problem(test):
                targets = {p: t for p, t in self._pending.items() if _problem(t)}
                for proof in targets:
                    del self._pending[proof]
            else:
                # A reviewed plan can reject locally verified results.
                targets, self._pending = self._pending, {}
            self._labels.update(self._build(targets))
        return self._labels.get(test.proof_id, test.nodeid)

    def _ambiguous(self) -> dict[str, Test]:
        names = Counter(test.nodeid for test in self.run.tests)
        if not any(n > 1 for n in names.values()):
            return {}
        proofs = Counter(test.proof_id for test in self.run.tests)
        return {
            test.proof_id: test
            for test in self.run.tests
            if names[test.nodeid] > 1
            and test.proof_id not in ("", "unknown")
            and proofs[test.proof_id] == 1
        }

    def _build(self, targets: dict[str, Test]) -> dict[str, str]:
        attempts = {
            (t.project_id, t.case_id, t.variant_id, t.attempt_id): proof
            for proof, t in targets.items()
        }
        attempt_ids = {t.attempt_id for t in targets.values()}
        starts: dict[str, dict[str, Any]] = {}
        ends: dict[str, dict[str, Any]] = {}
        disputed: set[str] = set()
        for event in self.run.events:
            kind = event.get("kind")
            if kind not in ("test.start", "test.end"):
                continue
            proof = event.get("proof_id")
            attempt_id = event.get("attempt_id", "")
            if isinstance(proof, str) and proof in targets:
                records = starts if kind == "test.start" else ends
                if proof in records:
                    disputed.add(proof)
                records[proof] = event
            if not isinstance(attempt_id, str) or attempt_id not in attempt_ids:
                continue
            key = (
                event.get("project_id", ""),
                event.get("case_id", ""),
                event.get("variant_id", ""),
                attempt_id,
            )
            if all(isinstance(part, str) for part in key):
                expected = attempts.get(key)
                if expected and proof != expected:
                    disputed.add(expected)
        references: dict[str, str] = {}
        numbers: set[int] = set()
        frequency: dict[str, int] = {}
        for proof, test in targets.items():
            if proof in disputed or proof not in starts or proof not in ends:
                continue
            ref = _reference(starts[proof], ends[proof], test, self.run.run_id)
            if ref:
                references[proof] = ref
                for row in (starts[proof], ends[proof]):
                    frequency[row["event_id"]] = 0
                    numbers.add(row["seq"])
        if not references:
            return {}
        self._count_addresses(numbers, frequency)
        return {
            proof: f"{targets[proof].nodeid} [{ref}]"
            for proof, ref in references.items()
            if frequency[ref] == frequency[starts[proof]["event_id"]] == 1
        }

    def _count_addresses(self, numbers: set[int], frequency: dict[str, int]) -> None:
        # Every event can reuse a selected address, including notes preceding
        # the attempt. Check both encodings and count a matching pair only once.
        for event in self.run.events:
            address = event.get("event_id")
            if isinstance(address, str) and address in frequency:
                frequency[address] += 1
            seq = event.get("seq")
            if type(seq) is int and seq in numbers:
                worker = event.get("worker")
                if isinstance(worker, str):
                    pair = f"{worker}:{seq}"
                    if pair != address and pair in frequency:
                        frequency[pair] += 1


def _problem(test: Test) -> bool:
    return test.assurance != "verified" or test.flaky or test.status not in {"passed", "skipped"}
