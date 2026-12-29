"""Private timers for the post-step fingerprint, one sequential Testence worker."""

import json
from contextlib import ExitStack, contextmanager
from time import perf_counter_ns
from unittest.mock import patch

from testence.dsl.steps import Actions
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore


@contextmanager
def observe(folder):
    path = folder / "fingerprints-cost.json"
    assert not path.exists()
    rows = []
    flushes = []
    active = []
    pending = {}
    diagnostic = Actions._fingerprint
    emit = EvidenceWriter.emit
    flush = FingerprintStore.flush

    def inner(function, field):
        def measured(self, *args, **kwargs):
            if not active:
                return function(self, *args, **kwargs)
            row = active[-1]
            assert row[field] == 0
            start = perf_counter_ns()
            value = function(self, *args, **kwargs)
            row[field] = perf_counter_ns() - start
            return value

        return measured

    def capture(self, intent, target, **kwargs):
        kind = target.kind if target else "none"
        row = dict(
            selector=kind
            if kind in {"none", "css", "role", "testid", "text", "label"}
            else "other",
            scoped=bool(target and target.within),
            snapshot=kwargs.get("snapshot") is not None,
            store=self.store is not None,
            read=0,
            record=0,
        )
        active.append(row)
        try:
            start = perf_counter_ns()
            result = diagnostic(self, intent, target, **kwargs)
            row["ns"] = perf_counter_ns() - start
            row["present"] = bool(result[0])
            assert self.writer not in pending
            pending[self.writer] = row
            return result
        finally:
            active.pop()

    def emitted(self, kind, *args, **kwargs):
        if kind != "step.end" or self not in pending:
            return emit(self, kind, *args, **kwargs)
        row = pending.pop(self)
        start = perf_counter_ns()
        event = emit(self, kind, *args, **kwargs)
        row["emit"] = perf_counter_ns() - start
        row["seq"] = event.seq
        rows.append(row)
        return event

    def flushed(self):
        dirty = self._dirty
        start = perf_counter_ns()
        result = flush(self)
        flushes.append([dirty, perf_counter_ns() - start])
        return result

    with ExitStack() as stack:
        stack.enter_context(patch.object(Actions, "_fingerprint", capture))
        stack.enter_context(patch.object(EvidenceWriter, "emit", emitted))
        stack.enter_context(patch.object(FingerprintStore, "flush", flushed))
        for cls, attr, field in (
            (FingerprintStore, "record", "record"),
            (PlaywrightCdpEngine, "element_fingerprint", "read"),
        ):
            stack.enter_context(patch.object(cls, attr, inner(getattr(cls, attr), field)))
        try:
            yield
        finally:
            with path.open("x", encoding="utf-8") as file:
                json.dump(dict(rows=rows, flushes=flushes, unmatched=len(pending)), file)


def install(session, folder):
    stack = ExitStack()
    session.config.add_cleanup(stack.close)
    stack.enter_context(observe(folder))
