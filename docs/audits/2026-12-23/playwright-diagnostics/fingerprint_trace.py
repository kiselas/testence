"""Label the existing isolated selector read without retaining text or adding queries."""

import json
from collections import Counter
from contextlib import ExitStack, contextmanager
from unittest.mock import patch

from testence.dsl.steps import Actions
from testence.engine import outcome_snapshot
from testence.evidence import EvidenceWriter


@contextmanager
def observe(folder):
    action = Actions._fingerprint
    query = outcome_snapshot.fingerprint
    send = EvidenceWriter.emit
    path = folder / "scan-results.json"
    assert not path.exists()
    active = []
    pending = {}
    rows = []

    def scan(*args, **kwargs):
        if not active:
            return query(*args, **kwargs)
        current = active[-1]
        try:
            result = query(*args, **kwargs)
        except Exception:
            current.append("raised")
            raise
        current.append("empty" if result is None else "value")
        return result

    def capture(self, *args, **kwargs):
        current = []
        active.append(current)
        try:
            result = action(self, *args, **kwargs)
        finally:
            active.pop()
        assert self.writer not in pending and len(current) <= 1
        pending[self.writer] = current[0] if current else "other"
        return result

    def emitted(self, kind, *args, **kwargs):
        event = send(self, kind, *args, **kwargs)
        if kind == "step.end" and self in pending:
            rows.append([event.seq, pending.pop(self)])
        return event

    with ExitStack() as stack:
        stack.enter_context(patch.object(Actions, "_fingerprint", capture))
        stack.enter_context(patch.object(outcome_snapshot, "fingerprint", scan))
        stack.enter_context(patch.object(EvidenceWriter, "emit", emitted))
        try:
            yield
        finally:
            assert not pending and not active
            with path.open("x", encoding="utf-8") as file:
                json.dump(rows, file)


def install(session, folder):
    stack = ExitStack()
    session.config.add_cleanup(stack.close)
    stack.enter_context(observe(folder))


def verify(folder, events):
    successful = [e for e in events if e["kind"] == "step.end" and e["status"] == "ok"]
    samples = json.loads((folder / "scan-results.json").read_text(encoding="utf-8"))
    counts = Counter()
    findings = {}
    for (number, state), e in zip(samples, successful, strict=True):
        assert type(number) is int and e["seq"] == number and number not in findings
        assert state in ("empty", "value", "raised", "other")
        present = bool(e.get("fingerprint"))
        if state in ("empty", "raised"):
            assert not present
        counts[state, present] += 1
        findings[number] = state
    print("scan", dict(counts))
    return findings
