"""Opt-in pytest probe for the local ND-058 menu tests only."""

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch

import pytest
from playwright.sync_api import Locator

from testence.dsl.steps import Actions


@dataclass
class Document:
    tab: int
    epoch: int = 0
    reads: int = 0
    roles: int = 0

    def commit(self, event):
        if not event["frame"].get("parentId"):
            self.epoch += 1
            self.reads = self.roles = 0


@pytest.fixture(scope="session")
def role_trace():
    with Path(os.environ["ND_ROLE_TRACE"]).open("x", encoding="utf-8") as stream:
        yield stream


@pytest.fixture(autouse=True)
def observe_menu_clicks(testence_engine, role_trace):
    engine = testence_engine
    assert engine.base_url.rstrip("/") == "http://127.0.0.1:15158"
    documents = {}
    sessions = {}
    taps = engine._attach_taps

    def attach(page):
        if page not in documents:
            doc = documents[page] = Document(len(documents))
            session = sessions[page] = page.context.new_cdp_session(page)
            session.on("Page.frameNavigated", doc.commit)
            session.send("Page.enable")

    def attach_taps(page):
        taps(page)
        attach(page)

    attach(engine._page)
    fingerprint = engine.element_fingerprint
    click = Actions.click
    evaluate = Locator.evaluate_all
    active = None
    samples = []
    in_snapshot = False

    def evaluated(locator, *args, **kwargs):
        if in_snapshot:
            documents[engine._page].reads += 1
        return evaluate(locator, *args, **kwargs)

    def snapshot(target):
        nonlocal in_snapshot
        doc = documents[engine._page]
        before = doc.epoch, doc.reads, doc.roles
        in_snapshot = True
        start = time.perf_counter_ns()
        try:
            result = fingerprint(target)
        finally:
            elapsed = time.perf_counter_ns() - start
            in_snapshot = False
        if target.kind == "role" and doc.epoch == before[0]:
            doc.roles += 1
        if active is not None:
            assert "ns" not in active
            active.update(
                ns=elapsed,
                document=before[0],
                prior_evals=before[1],
                prior_roles=before[2],
                stable=doc.epoch == before[0] and active["tab"] == doc.tab,
                evaluated=doc.reads - before[1] == 1,
                present=bool(result),
            )
        return result

    def timed(actions, target, *args, **kwargs):
        nonlocal active
        assert active is None and actions.engine is engine
        doc = documents[engine._page]
        context = actions.writer.context_for(actions.test_id)
        row = {k: context[k] for k in ("case_id", "variant_id", "attempt_id", "proof_id")}
        row.update(step=f"s{actions._step_no + 1}", kind=target.kind, before=doc.epoch, tab=doc.tab)
        active = row
        start = time.perf_counter_ns()
        try:
            return click(actions, target, *args, **kwargs)
        finally:
            row.update(total=time.perf_counter_ns() - start, after=doc.epoch)
            active = None
            samples.append(row)

    try:
        with (
            patch.object(engine, "_attach_taps", attach_taps),
            patch.object(engine, "element_fingerprint", snapshot),
            patch.object(Locator, "evaluate_all", evaluated),
            patch.object(Actions, "click", timed),
        ):
            yield
    finally:
        for page, session in sessions.items():
            if not page.is_closed():
                session.detach()
        for row in samples:
            print(json.dumps(row, separators=(",", ":")), file=role_trace)
        role_trace.flush()
