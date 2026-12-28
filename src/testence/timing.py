"""Where a run's time went: setup, call and teardown per test, API calls and waits.

``testence timing RUN_DIR`` answers the question a slow suite asks first: is the time
in preparing data (setup), in the case itself (call) or in cleaning up (teardown), how
much of it is the test's own API calls and how much is waiting for the page. With a
second run it compares the two, test by test. Under xdist the phases of the workers
run side by side, so their sum exceeds the wall time; the wall time comes from
``run.end``.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ._repeated_steps import RepeatedSteps, render_repeats
from .timing_attempts import AttemptTimes, render_attempts, render_settle
from .timing_browser import BrowserReads, browser_row, render_browser
from .timing_deadlines import ranked as ranked_deadlines
from .timing_fingerprints import FingerprintReads, render_fingerprints
from .timing_fixtures import fixture_report, render_fixtures
from .timing_groups import failed_groups, render_groups
from .timing_navigation import RouterProbes, probe_row
from .timing_peaks import WaitPeaks, render_peaks
from .timing_polling import Polling, measured_ms, polling_row
from .timing_waits import WaitOutcomes, render_waits, wait_row

SCHEMA = "testence/timing/1"
PHASES = ("setup", "call", "teardown")


@dataclass
class TestTiming:
    test: str
    status: str = ""
    phases: dict[str, float] = field(default_factory=dict)
    api_calls: int = 0
    api_ms: float = 0.0
    waited_ms: float = 0.0
    polling: Polling = field(default_factory=Polling)
    probes: RouterProbes = field(default_factory=RouterProbes)
    waits: WaitOutcomes | None = None
    attempts: AttemptTimes = field(default_factory=AttemptTimes)

    @property
    def total_ms(self) -> float:
        return sum(self.phases.values())


def load(
    run_dir: Path | str,
    *,
    profile_limit: int = 15,
    include_workload: bool = False,
    _repeated: RepeatedSteps | None = None,
) -> dict[str, Any]:
    """Load one run. Request workload checks on both sides of a comparison."""
    from testence.evidence.reconcile import _reconcile
    from testence.metrics import read_raw_run

    raw = read_raw_run(Path(run_dir))
    shards = None
    if include_workload:
        from testence.timing_workload import ShardSummary, describe_shards

        shards = ShardSummary()
    events, shard_ends = _reconcile(
        raw, copy_events=False, observe=shards.observe if shards else None
    )
    del raw
    # Transfer only results from this exact reconciled snapshot. Neither
    # node IDs nor proof IDs identify a row uniquely on damaged ledgers.
    decoded: dict[int, WaitOutcomes] | None = {} if shards is not None else None
    return _from_reconciled(
        run_dir,
        events,
        shard_ends,
        profile_limit=profile_limit,
        workload=describe_shards(shards, events, _decoded=decoded) if shards is not None else None,
        _decoded=decoded,
        _repeated=_repeated,
    )


def _from_reconciled(
    run_dir: Path | str,
    events: list[dict[str, Any]],
    shard_ends: list[dict[str, Any]],
    *,
    profile_limit: int = 15,
    workload: dict[str, Any] | None = None,
    _decoded: dict[int, WaitOutcomes] | None = None,
    _repeated: RepeatedSteps | None = None,
) -> dict[str, Any]:
    """Project one snapshot. A logical end cannot stand in for physical worker ends."""
    from testence.profiling import Profiler

    ends = Counter(str(e.get("worker") or "controller") for e in shard_ends)
    fixtures = [e.get("fixture_timing") for e in shard_ends]
    tests: dict[str, TestTiming] = {}
    browser: dict[str, BrowserReads] = {}
    attempts = AttemptTimes()
    peaks = WaitPeaks(ends, profile_limit)
    wall_ms: float | None = None
    run_id = ""
    starts: Counter[str] = Counter()
    incomplete = ends["controller"] != 1
    group_failures = 0

    def of(event: dict[str, Any]) -> TestTiming | None:
        name = event.get("nodeid") or event.get("test")
        if not name:
            return None
        key = str(name)
        if key not in tests:
            tests[key] = TestTiming(key)
        return tests[key]

    repeated = _repeated if _repeated is not None else RepeatedSteps()
    fingerprints = FingerprintReads()
    profiler = Profiler(profile_limit, repeated=repeated, fingerprints=fingerprints)
    for event in events:
        profiler.feed(event)
        kind = event.get("kind")
        if kind in ("ledger.damage", "worker.crash") or event.get("synthetic"):
            incomplete = True
        if kind == "run.start":
            run_id = str(event.get("run_id") or event.get("run") or run_id)
            starts[str(event.get("worker") or "controller")] += 1
        elif kind == "run.end" and event.get("duration_ms") is not None:
            wall_ms = float(event["duration_ms"])
        elif kind in ("test.start", "test.end"):
            timing = of(event)
            attempts.observe(event, per_test=timing.attempts if timing is not None else None)
            if timing is not None:
                if kind == "test.end":
                    timing.status = str(event.get("status") or "")
                timing.polling.first = None
        elif kind == "test.phase":
            timing = of(event)
            phase = str(event.get("phase") or "")
            if timing is not None and phase in PHASES:
                timing.phases[phase] = timing.phases.get(phase, 0.0) + float(
                    event.get("duration_ms") or 0.0
                )
        elif kind == "net":
            name = str(event.get("nodeid") or event.get("test") or "")
            if name not in browser:
                browser[name] = BrowserReads()
            browser[name].observe(event)
        elif kind == "api.request":
            timing = of(event)
            if timing is not None:
                timing.polling.request(event)
                timing.api_calls += 1
                timing.api_ms += measured_ms(event.get("duration_ms")) or 0.0
        elif kind == "oracle" and "observation" in event:
            timing = of(event)
            if timing is not None:
                timing.polling.observe(event["observation"])
        elif kind == "test.waits":
            timing = of(event)
            parsed = _decoded.pop(id(event), None) if _decoded is not None else None
            valid = False
            if timing is not None:
                timing.probes.observe(event)
                if timing.waits is None and parsed is not None:
                    timing.waits = parsed
                else:
                    # Preserve accumulation and sticky damage across reruns.
                    if timing.waits is None:
                        timing.waits = WaitOutcomes()
                    timing.waits.observe(event)
                valid = not timing.waits.invalid
                timing.waited_ms += measured_ms(event.get("waited_ms")) or 0.0
            peaks.observe(event, attempts, valid=valid)
        elif kind == "step.end" and event.get("status") == "fail":
            op = event.get("operation")
            if isinstance(op, dict) and op.get("method") == "expect_together":
                group_failures += 1
    rows = sorted(tests.values(), key=lambda t: t.total_ms, reverse=True)
    tests.clear()
    complete = (
        not incomplete
        and wall_ms is not None
        and starts == ends
        and all(n == 1 for n in ends.values())
    )
    polling = polling_row([t.polling for t in rows], complete=complete)
    totals = {phase: round(sum(t.phases.get(phase, 0.0) for t in rows), 1) for phase in PHASES}
    profile = profiler.result()
    details: dict[str, Any] = {}
    if group_failures or peaks.present:
        valid = (
            complete
            and not profile["unpaired_or_invalid"]
            and not profile.get("id_collisions")
            and not any(
                e.get("synthetic")
                or e.get("integrity_errors")
                or e.get("run_status") == "incomplete"
                for e in shard_ends
            )
        )
        if group_failures:
            details["failed_groups"] = (
                failed_groups(events, max(1, profile_limit), group_failures, ends)
                if valid
                else None
            )
        if peaks.present:
            details["slowest_waits"] = (
                peaks.result() if valid and not attempts.invalid and not attempts.active else None
            )
    result: dict[str, Any] = {
        "schema": SCHEMA,
        "run_id": run_id,
        "run_dir": str(run_dir),
        "wall_ms": wall_ms,
        "tests": len(rows),
        **({"workload": workload} if workload is not None else {}),
        "phases_ms": totals,
        "attempt_timing": attempts.row(complete=complete),
        "fixture_timing": fixture_report(fixtures, complete=complete, names=True),
        "api": {
            "calls": polling["api_events"],
            "ms": round(sum(t.api_ms for t in rows), 1),
        },
        "polling": polling,
        "browser_reads": browser_row(browser.values(), complete=complete),
        "router_probes": probe_row((t.probes for t in rows), complete=complete),
        "waited_ms": round(sum(t.waited_ms for t in rows), 1),
        "wait_outcomes": wait_row(
            (t.waits for t in rows if t.waits is not None), complete=complete
        ),
        "profile": profile,
        "repeated_steps": repeated.result(max(1, profile_limit)),
        **details,
        "fingerprint_reads": fingerprints.result(
            complete=complete
            and not profile["unpaired_or_invalid"]
            and not profile.get("id_collisions")
        ),
    }
    # All totals are final. Release each accumulator as its report row
    # takes its place, preserving the stable order even for equal times.
    by_test: list[dict[str, Any]] = []
    rows.reverse()
    while rows:
        t = rows.pop()
        by_test.append(
            {
                "test": t.test,
                "status": t.status,
                "ms": round(t.total_ms, 1),
                "attempt_timing": t.attempts.row(complete=complete),
                **{phase: round(t.phases.get(phase, 0.0), 1) for phase in PHASES},
                "api_calls": t.api_calls,
                "browser_reads": browser_row([browser.pop(t.test)], complete=complete)
                if t.test in browser
                else None,
                "polling": polling_row([t.polling], complete=complete),
                "router_probes": probe_row([t.probes], complete=complete),
                "api_ms": round(t.api_ms, 1),
                "waited_ms": round(t.waited_ms, 1),
                "wait_outcomes": wait_row([t.waits], complete=complete)
                if t.waits is not None
                else None,
            }
        )
    result["by_test"] = by_test
    return result


def compare_runs(
    first: Path | str, second: Path | str, *, profile_limit: int = 15
) -> dict[str, Any]:
    """Compare two saved runs without exporting the intermediate step identities."""
    from .timing_changes import ComparedSteps, changes

    before, after = ComparedSteps(), ComparedSteps()
    document = compare(
        load(first, profile_limit=profile_limit, include_workload=True, _repeated=before),
        load(second, profile_limit=profile_limit, include_workload=True, _repeated=after),
    )
    document["step_changes"] = changes(before, after, document, profile_limit)
    return document


def compare(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    """Test by test, what the second run took compared with the first."""
    from testence.timing_workload import comparison

    before = {row["test"]: row for row in first["by_test"]}
    after = {row["test"]: row for row in second["by_test"]}
    rows = []
    for test in sorted(set(before) | set(after)):
        a, b = before.get(test), after.get(test)
        rows.append(
            {
                "test": test,
                "before_ms": a["ms"] if a else None,
                "after_ms": b["ms"] if b else None,
                "delta_ms": round(b["ms"] - a["ms"], 1) if a and b else None,
            }
        )
    rows.sort(key=lambda row: abs(row["delta_ms"] or 0.0), reverse=True)
    fields = (
        "run_id",
        "wall_ms",
        "phases_ms",
        "attempt_timing",
        "fixture_timing",
        "api",
        "waited_ms",
        "wait_outcomes",
        "polling",
        "browser_reads",
        "router_probes",
        "repeated_steps",
        "failed_groups",
        "slowest_waits",
        "fingerprint_reads",
    )
    return {
        "schema": SCHEMA,
        "before": {key: first[key] for key in fields if key in first},
        "after": {key: second[key] for key in fields if key in second},
        "profiles": {"before": first.get("profile"), "after": second.get("profile")},
        **(
            {"workload": comparison(first, second)}
            if "workload" in first and "workload" in second
            else {}
        ),
        "by_test": rows,
    }


def _s(ms: float | None) -> str:
    return "-" if ms is None else f"{ms / 1000:.1f} s"


def _api_line(row: dict[str, Any]) -> str:
    api = row.get("api") or {"calls": row["api_calls"], "ms": row["api_ms"]}
    text = f"{api['calls']} events, {_s(api['ms'])} recorded"
    if poll := row.get("polling"):
        calls = poll["api_calls"]
        text = f"{calls if calls is not None else '?'} calls, " + text
        if poll["observations"]:
            text += f", state checks {_s(poll['elapsed_ms'])} incl. waits"
    return text


def render(document: dict[str, Any], *, top: int = 15) -> str:
    """A terminal view of :func:`load` or :func:`compare`."""
    from testence.profiling import render as render_profile

    lines: list[str] = []
    if "before" in document:
        before, after = document["before"], document["after"]
        lines.append(f"{before['run_id']} -> {after['run_id']}")
        lines.append(f"  wall      {_s(before['wall_ms'])} -> {_s(after['wall_ms'])}")
        lines.append(f"  before    {render_attempts(before.get('attempt_timing'))}")
        lines.append(f"  after     {render_attempts(after.get('attempt_timing'))}")
        lines.extend(render_fixtures(before.get("fixture_timing"), top, "before fixtures"))
        lines.extend(render_fixtures(after.get("fixture_timing"), top, "after fixtures"))
        if workload := document.get("workload"):
            from testence.timing_workload import render_comparison

            lines.extend(render_comparison(workload))
        for phase in PHASES:
            lines.append(
                f"  {phase:<9} {_s(before['phases_ms'][phase])} -> {_s(after['phases_ms'][phase])}"
            )
        lines.append(f"  api       {_api_line(before)} -> {_api_line(after)}")
        if before.get("browser_reads") or after.get("browser_reads"):
            lines.append(
                f"  browser   {render_browser(before.get('browser_reads'))} -> "
                f"{render_browser(after.get('browser_reads'))}"
            )
        lines.append(f"  waits     {_s(before['waited_ms'])} -> {_s(after['waited_ms'])}")
        for label, run in (("before", before), ("after", after)):
            lines.extend(render_fingerprints(run.get("fingerprint_reads"), top, label))
        lines.extend(render_waits(before.get("wait_outcomes"), label="before operations"))
        lines.extend(render_waits(after.get("wait_outcomes"), label="after operations"))
        lines.extend(render_groups(before, top, "before "))
        lines.extend(render_groups(after, top, "after "))
        lines.extend(render_peaks(before, top, "before "))
        lines.extend(render_peaks(after, top, "after "))
        lines.append("largest changes:")
        for row in document["by_test"][:top]:
            delta = row["delta_ms"]
            shown = (
                "new"
                if row["before_ms"] is None
                else "gone"
                if row["after_ms"] is None
                else (f"{delta / 1000:+.1f} s")
            )
            lines.append(
                f"  {shown:>9}  {_s(row['before_ms'])} -> {_s(row['after_ms'])}  {row['test']}"
            )
        if step_changes := document.get("step_changes"):
            from .timing_changes import render_changes

            lines.extend(render_changes(step_changes, top))
        if current := document.get("profiles", {}).get("after"):
            lines.extend(render_profile(current, top=top))
        lines.extend(render_repeats(after.get("repeated_steps", {}), top))
        return "\n".join(lines)
    phases = document["phases_ms"]
    lines.append(f"{document['run_id']}: {document['tests']} tests, wall {_s(document['wall_ms'])}")
    lines.append(f"  {render_attempts(document.get('attempt_timing'))}")
    lines.extend(render_fixtures(document.get("fixture_timing"), top))
    lines.append(
        "  setup {}, call {}, teardown {} (summed over tests)".format(
            _s(phases["setup"]), _s(phases["call"]), _s(phases["teardown"])
        )
    )
    lines.append(f"  api: {_api_line(document)}, waiting for the page: {_s(document['waited_ms'])}")
    if browser := document.get("browser_reads"):
        lines.append(f"  browser   {render_browser(browser)}")
    lines.extend(render_waits(document.get("wait_outcomes")))
    lines.extend(render_groups(document, top))
    lines.extend(render_peaks(document, top))
    lines.extend(render_fingerprints(document.get("fingerprint_reads"), top))
    if (document.get("wait_outcomes") or {}).get("deadlines"):
        lines.extend(ranked_deadlines(document["by_test"], top))
    probes = document.get("router_probes")
    if probes and probes["fallback"]["n"]:
        lines.append(
            f"  open() probes before document loads: {probes['fallback']['n']}, "
            f"{_s(probes['fallback']['ms'])} summed across tests"
        )
        lines.append("  Review goto() for setup requiring a fresh document. Keep UI actions.")
        ranked = sorted(
            (row for row in document["by_test"] if row["router_probes"]["fallback"]["n"]),
            key=lambda row: row["router_probes"]["fallback"]["ms"],
            reverse=True,
        )
        for row in ranked[:top]:
            fallback = row["router_probes"]["fallback"]
            lines.append(f"  {_s(fallback['ms']):>8}  {fallback['n']} probes  {row['test']}")
    if probes and probes["unknown"]["n"]:
        lines.append(f"  open() probes with unknown outcome: {probes['unknown']['n']}")
    lines.append("slowest tests by phase time (setup / call / teardown, api, waits):")
    for row in document["by_test"][:top]:
        attempts = row.get("attempt_timing")
        detail = ""
        if attempts:
            capture = attempts["failure_capture"]
            detail = f", attempt total {_s(attempts['ms'])}"
            if capture["saved"] or capture["failed"] or capture["ms"] is None:
                duration = capture["ms"]
                detail += (
                    ", capture unavailable" if duration is None else f", capture {duration:.1f} ms"
                )
                detail += render_settle(capture)
        lines.append(
            f"  {_s(row['ms']):>8}  {_s(row['setup'])} / {_s(row['call'])} / {_s(row['teardown'])}"
            f"{detail}, api {_api_line(row)}, waits {_s(row['waited_ms'])}"
            f"  {row['test']}"
        )
    if "profile" in document:
        lines.extend(render_profile(document["profile"], top=top))
    lines.extend(render_repeats(document.get("repeated_steps", {}), top))
    return "\n".join(lines)
