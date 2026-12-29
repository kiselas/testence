"""Exercise interrupted retry chains across real, interleaved local /2 ledgers."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from itertools import count, zip_longest
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
from xml.etree import ElementTree

from testence.assurance import POLICY_DIGEST
from testence.ci import QUALITY_FAILURE_EXIT, evaluate_ci
from testence.controls import iter_proof_attempts
from testence.evidence import EvidenceWriter
from testence.evidence.reconcile import reconcile_events
from testence.export import LoadedRun, export_run
from testence.identity import proof_id
from testence.metrics import aggregate, read_raw_run
from testence.report.html import render_report
from testence.timing import load as timing

NAME = "masked.py:<redacted>"
WORKERS = ("gw0", "gw1", "gw2", "gw3")
DIGEST = "sha256:" + "a" * 64
DISPATCH = dict(xdist_dist="each", xdist_workers=len(WORKERS))


def item(variant):
    return dict(
        project_id="shop", case_id="save", variant_id=variant, nodeid=NAME, display_name=variant
    )


@dataclass
class Attempt:
    worker: str
    variant: str
    aid: str
    proof: str
    status: str
    omit: bool = False
    previous: list[str] = field(default_factory=list)

    @property
    def verdict(self):
        return (
            "unverified"
            if self.omit
            else {"failed": "violated", "passed": "verified", "aborted": "inconclusive"}[
                self.status
            ]
        )

    @property
    def marker(self):
        return f"{self.variant}/{self.aid}"


class Schedule:
    def __init__(self, run, blocks, damaged):
        self.run = run
        self.inventory = []
        self.rows = {worker: [] for worker in WORKERS}
        self.by_proof = {}
        self.nested = set()
        self.missing = Counter()
        self.issues = Counter()
        numbers = Counter()

        def add(worker, variant, status, *, previous=(), omit=False):
            numbers[worker, variant] += 1
            aid = f"attempt-{worker}-{numbers[worker, variant]}"
            proof = proof_id(run, "save", variant, aid)
            assert proof not in self.by_proof
            record = Attempt(worker, variant, aid, proof, status, omit, list(previous))
            self.rows[worker].append(record)
            self.by_proof[proof] = record
            self.nested.update(previous)
            return proof

        for i in range(blocks):
            a, b = f"a{i}", f"b{i}"
            self.inventory.extend(map(item, (a, b, a, a)))
            for j, worker in enumerate(WORKERS):
                mode = (i + j) % 4 if damaged else 3
                depth = i % 4 + 1
                chain = [add(worker, a, "failed") for _ in range(depth)]
                if mode == 3:
                    add(worker, a, "passed", previous=chain)
                else:
                    self.issues["incomplete_retry"] += 1
                    self.missing[worker, a] += 1
                    if mode in (0, 1):
                        self.issues["overlapping_attempt"] += 1
                    if mode == 1:
                        add(worker, a, "aborted", previous=chain)
                add(worker, b, "aborted" if mode == 0 else "passed")
                fresh = [add(worker, a, "failed")] if j % 2 else []
                add(worker, a, "passed", previous=fresh, omit=damaged and i == 0 and j == 1)
                if mode == 3:
                    add(worker, a, "passed")
        # A long terminal chain has no next selection to flush it.
        self.inventory.append(item("tail"))
        for worker in WORKERS:
            chain = [add(worker, "tail", "failed") for _ in range(32)]
            if damaged:
                self.issues["incomplete_retry"] += 1
            else:
                add(worker, "tail", "passed", previous=chain)

    def write(self, root, reverse):
        run = self.run
        order = WORKERS[::-1] if reverse else WORKERS
        start = datetime(2026, 12, 26, tzinfo=timezone.utc)
        ticks = count()

        def clock():
            return (
                (start + timedelta(milliseconds=next(ticks)))
                .isoformat(timespec="milliseconds")
                .replace("+00:00", "Z")
            )

        with patch("testence.evidence.events._utc_now_iso", clock), ExitStack() as stack:

            def create(worker):
                stream = stack.enter_context(
                    EvidenceWriter(root, run_id=run, worker=worker, project_id="shop")
                )
                stream.emit("run.start", **DISPATCH)
                return stream

            controller = create("")
            streams = {worker: create(worker) for worker in order}
            for w in streams.values():
                w.emit(
                    "collection.end",
                    **DISPATCH,
                    cases=self.inventory,
                    selected=len(self.inventory),
                    nodeids=[NAME] * len(self.inventory),
                )
            for batch in zip_longest(*(self.rows[owner] for owner in order)):
                active = [row for row in batch if row]
                # All starts precede all steps. Ends arrive in reverse order.
                for row in active:
                    w = streams[row.worker]
                    identity = dict(item(row.variant), attempt_id=row.aid, proof_id=row.proof)
                    w.bind_test(
                        NAME,
                        identity=identity,
                        plan=dict(id="shop.save", digest=DIGEST),
                        plan_digest=DIGEST,
                        test_digest=DIGEST,
                        policy_digest=POLICY_DIGEST,
                        claims=["save"],
                        assertions=[dict(claim_id="save", id="stored", oracle="custom")],
                    )
                    w.emit("test.start", test=NAME, code="same")
                for row in active:
                    w = streams[row.worker]
                    w.emit("step.start", test=NAME, step="s1", intent=row.marker)
                    w.emit("step.end", test=NAME, step="s1", status="ok", duration_ms=2)
                    if not row.omit:
                        failed = row.status == "failed"
                        w.emit(
                            "assertion",
                            test=NAME,
                            claim_id="save",
                            assertion_id="stored",
                            oracle_kind="custom",
                            source="synthetic",
                            expected=row.marker,
                            actual="mismatch" if failed else row.marker,
                            outcome="failed" if failed else "passed",
                        )
                for row in reversed(active):
                    w = streams[row.worker]
                    if row.status != "aborted":
                        flags = {}
                        if row.previous:
                            flags.update(retries=len(row.previous), flaky=True)
                        if row.status == "failed":
                            flags.update(rerun=True)
                        w.emit(
                            "test.end",
                            test=NAME,
                            status=row.status,
                            duration_ms=60 if row.status == "passed" else 5,
                            **flags,
                        )
                    w.unbind_test(NAME)
            for w in streams.values():
                w.emit("run.end", run_status="passed", duration_ms=59000)
                w.close()
            controller.emit("run.end", run_status="passed", duration_ms=60000)
        return root / run

    def verify(self, directory):
        raw = read_raw_run(directory)
        assert not any(e["kind"] == "ledger.damage" for e in raw)
        events = reconcile_events(raw)
        assert reconcile_events(events) == events
        run = LoadedRun.from_events(events, directory)
        assert run.events == events
        final = events[-1]
        assert run.run_status == ("incomplete" if self.issues else "passed")
        errors = Counter(x["code"] for x in run.integrity_errors)
        assert errors == self.issues, (errors, self.issues)
        ends = [e for e in events if e["kind"] == "test.end"]
        missing = Counter((e["worker"], e["variant_id"]) for e in ends if e["status"] == "not_run")
        assert missing == self.missing, (missing - self.missing, self.missing - missing)
        counts = Counter(r.status for r in self.by_proof.values())
        assert (final["passed"], final["aborted"], final["reruns"], final["not_run"]) == (
            counts["passed"],
            counts["aborted"],
            counts["failed"],
            missing.total(),
        )
        assert (
            final["failed"] == final["broken"] == final["skipped"] == 0 and run.duration_ms == 60000
        )
        assert Counter(e["proof_id"] for e in ends if e["status"] != "not_run") == Counter(
            self.by_proof.keys()
        )
        for event in ends:
            if event["status"] == "not_run":
                assert event["observed_required_assertions"] == 0
                continue
            row = self.by_proof[event["proof_id"]]
            assert (event["worker"], event["variant_id"], event["attempt_id"]) == (
                row.worker,
                row.variant,
                row.aid,
            )
            assert event["observed_required_assertions"] == int(
                not row.omit and row.status != "failed"
            )
        assertions = [e for e in events if e["kind"] == "assertion"]
        assert Counter(e["proof_id"] for e in assertions) == Counter(
            r.proof for r in self.by_proof.values() if not r.omit
        )
        assert all(e["expected"] == self.by_proof[e["proof_id"]].marker for e in assertions)
        observed = []
        for test, control in zip(run.tests, iter_proof_attempts(run), strict=True):
            if test.status == "not_run":
                assert (
                    not test.steps
                    and not test.reruns
                    and not control.required_ids
                    and not control.failed_ids
                )
                continue
            row = self.by_proof[test.proof_id]
            assert [r.proof_id for r in test.reruns] == row.previous
            assert control.required_ids == {"save": {"stored"}}
            assert control.failed_ids == ({"save": {"stored"}} if row.status == "failed" else {})
            for result in [test, *test.reruns]:
                r = self.by_proof[result.proof_id]
                assert (result.variant_id, result.attempt_id, result.status, result.assurance) == (
                    r.variant,
                    r.aid,
                    r.status,
                    r.verdict,
                )
                assert [s.intent for s in result.steps] == [r.marker]
                observed.append(r.proof)
        assert Counter(observed) == Counter(self.by_proof.keys())
        assert len(run.tests) == len(self.by_proof) - len(self.nested) + missing.total()
        metrics = aggregate([directory])
        assert metrics["incomplete_runs"] == ([self.run] if self.issues else [])
        assert metrics["case_duration_s"] == dict(n=counts["passed"], p50=0.06, p95=0.06)
        assert metrics["step_latency_ms"] == dict(n=len(self.by_proof), p50=2, p95=2)
        assert metrics["suite_duration_min"] == dict(n=1, p50=1)
        expected = Counter(r.verdict for r in self.by_proof.values() if r.status != "failed")
        expected["inconclusive"] += missing.total()
        assert Counter(metrics["assurance"]) == expected
        (stability,) = metrics["stability"]["runs"]
        assert stability["reruns"] == counts["failed"]
        assert stability["passed_after_retry"] == sum(
            bool(r.previous) and r.status == "passed" for r in self.by_proof.values()
        )
        assert ("incomplete_run" in stability["reasons"]) == bool(self.issues)
        assert metrics["stability"]["ordinary"]["rate"] is None
        report = timing(directory)
        assert report["wall_ms"] == 60000
        if self.issues:
            assert report["attempt_timing"] is None
        else:
            assert report["attempt_timing"]["completed"] == len(self.by_proof)
            assert report["attempt_timing"]["ms"] == counts["passed"] * 60 + counts["failed"] * 5
        exits = [
            evaluate_ci(run_dir=directory, run_id=self.run, test_exit=0, quality_mode=mode)[
                "final_exit"
            ]
            for mode in ("execution", "assurance")
        ]
        assert exits == [QUALITY_FAILURE_EXIT if self.issues else 0] * 2
        print(
            self.run,
            len(raw),
            "events",
            len(self.by_proof),
            "starts",
            dict(counts),
            "missing",
            missing.total(),
            "nested",
            len(self.nested),
            "issues",
            dict(errors),
            "legacy flake",
            metrics["interaction_flake_rate"],
            "assurance",
            dict(expected),
            "exits",
            exits,
            flush=True,
        )
        return run

    def xml(self, directory, run):
        out = directory / "junit"
        export_run(directory, "junit", out, attachments="none")
        root = ElementTree.parse(out / "junit.xml")
        assert root.getroot().get("time") == "60.000"
        cases = root.findall(".//testcase")
        assert len(cases) == len(run.tests)
        by_id = Counter()
        losses = Counter()
        for case in cases:
            props = case.findall("./properties/property")
            data = {p.get("name"): p.get("value") for p in props}
            proof = data["testence.proof_id"]
            if case.find("skipped") is not None:
                assert proof == "unknown" and not case.findtext("system-out")
                losses[data["testence.variant_id"]] += 1
                continue
            row = self.by_proof[proof]
            by_id[proof] += 1
            assert case.findtext("system-out") == row.marker
            assert (
                data["testence.variant_id"] == row.variant
                and data["testence.assurance"] == row.verdict
            )
            assert (case.find("failure") is not None) == (row.status == "failed")
            assert (case.find("error") is not None) == (row.status == "aborted")
            assert [p.get("value") for p in props if p.get("name") == "testence.rerun"] == [
                self.by_proof[key].aid + ": failed" for key in row.previous
            ]
        assert by_id == Counter(self.by_proof.keys() - self.nested)
        assert losses == Counter(v for _, v in self.missing.elements())
        print("junit", len(cases), "cases", flush=True)

    def html(self, directory, page):
        path = render_report(directory, directory / "report.html")
        page.goto(path.as_uri())
        cards = page.locator("#tests .test").evaluate_all("""all => all.map(card => [
            card.querySelector(".chip").textContent.trim().toLowerCase(),
            card.querySelectorAll(".chip")[1].textContent.trim().toLowerCase(),
            card.querySelector("td")?.textContent ?? ""
        ])""")
        expected = Counter((r.status, r.verdict, r.marker) for r in self.by_proof.values())
        expected["not_run", "inconclusive", ""] += self.missing.total()
        assert Counter(map(tuple, cards)) == expected
        assert page.locator("#integrity").is_visible() == bool(self.issues)
        print("html", len(cards), "cards", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--blocks", type=int, default=64)
    parser.add_argument("--browser", action="store_true")
    args = parser.parse_args()
    args.directory.mkdir()
    with ExitStack() as stack:
        page = None
        if args.browser:
            from playwright.sync_api import sync_playwright

            pw = stack.enter_context(sync_playwright())
            browser = pw.chromium.launch(headless=True)
            stack.callback(browser.close)
            page = browser.new_page()
        for label, damaged, reverse in [
            ("control", False, False),
            ("forward", True, False),
            ("reverse", True, True),
        ]:
            plan = Schedule(label, args.blocks, damaged)
            start = perf_counter()
            directory = plan.write(args.directory.resolve(), reverse)
            written = perf_counter()
            run = plan.verify(directory)
            verified = perf_counter()
            plan.xml(directory, run)
            exported = perf_counter()
            if page:
                plan.html(directory, page)
            print(
                "seconds write/check/xml/html",
                *[
                    round(b - a, 3)
                    for a, b in (
                        (start, written),
                        (written, verified),
                        (verified, exported),
                        (exported, perf_counter()),
                    )
                ],
                flush=True,
            )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
