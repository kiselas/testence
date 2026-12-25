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
    """One mutable run, one review. Build the index only on the first diagnostic."""

    def __init__(self, run: LoadedRun) -> None:
        self.run = run
        self._labels: dict[str, str] | None = None

    def __call__(self, test: Test) -> str:
        if self._labels is None:
            self._labels = self._build()
        return self._labels.get(test.proof_id, test.nodeid)

    def _build(self) -> dict[str, str]:
        names = Counter(test.nodeid for test in self.run.tests)
        if not any(n > 1 for n in names.values()):
            return {}
        proofs = Counter(test.proof_id for test in self.run.tests)
        targets = {
            test.proof_id: test
            for test in self.run.tests
            if names[test.nodeid] > 1
            and test.proof_id not in ("", "unknown")
            and proofs[test.proof_id] == 1
        }
        if not targets:
            return {}
        attempts = {
            (t.project_id, t.case_id, t.variant_id, t.attempt_id): proof
            for proof, t in targets.items()
        }
        starts: dict[str, dict[str, Any]] = {}
        ends: dict[str, dict[str, Any]] = {}
        disputed: set[str] = set()
        # An unrelated event can reuse the same event_id, or the same pair
        # with a different event_id. Either makes the link ambiguous.
        frequency: Counter[str] = Counter()
        for event in self.run.events:
            worker, seq = event.get("worker"), event.get("seq")
            ref = event.get("event_id")
            if isinstance(ref, str):
                frequency[ref] += 1
            if isinstance(worker, str) and type(seq) is int and 1 <= seq < 2**63:
                pair = f"{worker}:{seq}"
                if pair != ref:
                    frequency[pair] += 1
            kind = event.get("kind")
            if kind not in ("test.start", "test.end"):
                continue
            proof = event.get("proof_id")
            key = (
                event.get("project_id", ""),
                event.get("case_id", ""),
                event.get("variant_id", ""),
                event.get("attempt_id", ""),
            )
            if all(isinstance(part, str) for part in key):
                expected = attempts.get(key)
                if expected and proof != expected:
                    disputed.add(expected)
            if isinstance(proof, str) and proof in targets:
                records = starts if kind == "test.start" else ends
                if proof in records:
                    disputed.add(proof)
                records[proof] = event
        labels = {}
        for proof, test in targets.items():
            if proof in disputed or proof not in starts or proof not in ends:
                continue
            ref = _reference(starts[proof], ends[proof], test, self.run.run_id)
            if ref and frequency[ref] == frequency[starts[proof]["event_id"]] == 1:
                labels[proof] = f"{test.nodeid} [{ref}]"
        return labels
