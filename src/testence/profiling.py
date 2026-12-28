"""Bounded performance diagnostics from sanitized events. Never decide a verdict."""

from __future__ import annotations

from bisect import insort_right
from collections.abc import Iterable
from dataclasses import dataclass
from heapq import nlargest
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from testence._repeated_steps import RepeatedSteps
    from testence.timing_fingerprints import FingerprintReads

SCHEMA = "testence/profile/1"
SITE_HINTS = {
    "sleep": "Check for ex.wait_for or ex.wait_for_view. Keep deliberate observation windows.",
    "wait_for_timeout": "Wait for a seeded UI state with ex.wait_for_view or a correlated signal.",
    "networkidle": "On polling pages wait for an explicit readiness marker with ex.wait_for.",
    "settle": "Measure network idle and wait for the exact result where possible.",
    "drain_ms": "For a known number of missed frames use gate.wait_for_dropped before go_online.",
}
OP_HINTS = {
    "settle": "Check background polling. Use ex.wait_for_view for the expected UI result.",
    "ws_gate.drain": "If the offline frame count is known use gate.wait_for_dropped.",
    "wait_for_ws": "Check the subscription, mark, event and seeded ID. Do not replay the action.",
    "wait_for_request": "Check whether the action emits this method and path, including any debounce.",
    "wait_for_response": "Compare server latency and the expected request identity.",
    "wait_until_rendered": "Inspect first render and application bootstrap before reducing the budget.",
    "wait_for_view": "Check the seeded state and whether all view conditions can hold at once.",
    "wait_for_content": "Check placeholder rows and whether populated rows disappear after loading.",
    "expect_text": "For a multi-part update try ex.wait_for_view and keep the bound assertion.",
    "click": "Check disabled controls and overlays. Keep actionability checks enabled.",
    "fill": "Check hydration and controlled-input readiness. Keep the real input event.",
    "goto": "Inspect document navigation, redirects and startup.",
    "open(navigate)": "Check router fallbacks in testence timing. Verify the destination on screen.",
    "expect_visible": "Check the target, active frame and loading state.",
    "expect_settled": "Check layout shifts and transitions before measuring geometry.",
    "box": "Check visibility, replacement and movement during the native geometry read.",
    "boxes": "Check list readiness and replacement of matching nodes during geometry reads.",
    "expect_count": "Check placeholders and duplicate elements in the active list.",
    "observe_together": "Check duplicate rows and whether all fields agree in one sample.",
    "expect_table": "Check the visible row count, repeated values and selected columns.",
    "expect_enabled": "Check readiness and validation before the action.",
    "expect_disabled": "Check validation and the expected disabled state.",
    "expect_checked": "Check that the intended control accepted the change.",
    "expect_unchecked": "Check that the intended control accepted the change.",
    "expect_attribute": "Check when the application publishes this state marker.",
    "expect_value": "Check hydration and whether a controlled input resets the value.",
    "wait_for_value": "Check hydration and the state of the intended control.",
    "wait_for_outcome": "Check which outcomes the action can produce. Keep negative controls.",
    "wait_while_visible": "Check whether the loading state can end.",
    "wait_for_url": "Inspect redirects and route changes.",
    "expect_url": "Check the final route and unexpected redirects.",
    "expect_hidden": "Verify that the loading state can end and the intended node disappears.",
    "wait_for_predicate": "Check if the expected view can occur. Prefer a scoped ex.wait_for_view.",
}
REUSE_HINT = (
    "For isolated tests compare --testence-browser-reuse with fresh contexts. Check isolation."
)
PREPARATION = frozenset(
    {
        "context.create",
        "context.configure",
        "trace.start",
        "trace.stop",
        "motion.script",
        "page.create",
        "page.emulation",
        "page.observers",
        "auth",
        "navigation.first",
    }
)
PARENTS = frozenset(
    {
        "browser.start",
        "browser.worker_start",
        "browser.worker_restart",
        "context.fresh",
        "recording",
        "context.configure",
        "auth",
        "goto",
    }
)


def _ms(value: Any) -> float | None:
    if type(value) not in (int, float) or not 0 <= value < 1e15:
        return None
    return float(value)


def _label(value: Any) -> str:
    return " ".join(str(value or "").split())[:240]


@dataclass(slots=True)
class _Step:
    step: str
    line: int | None
    parent: _Step | None
    depth: int
    incomplete: bool
    start: dict[str, Any] | None
    nested_ms: float = 0.0
    children: int = 0


class Profiler:
    """Consume sanitized events in order. Retain only the top N steps."""

    def __init__(
        self,
        limit: int = 15,
        *,
        repeated: RepeatedSteps | None = None,
        fingerprints: FingerprintReads | None = None,
    ) -> None:
        self.limit = max(1, limit)
        self.repeated = repeated
        self.fingerprints = fingerprints
        self.step_count = 0
        # One top frame per active attempt. Never retain an empty stack
        # for an unmatched end, even on a damaged high-cardinality ledger.
        self._tops: dict[tuple[str, str, str], _Step] = {}
        self.steps: list[dict[str, Any]] = []
        self.sites: dict[tuple[str, int, str], dict[str, Any]] = {}
        # Retain exact identities and totals. Build display rows only for
        # groups that reach the cutoff, after all attempts have contributed.
        self.operations: dict[tuple[str, str], tuple[float, int]] = {}
        self.preparation: dict[tuple[str, str, str | None], dict[str, Any]] = {}
        self.launches = 0
        self.launch_workers: set[str] = set()
        self.launch_ms = 0.0
        self.incomplete = 0
        self.id_collisions = 0
        self.ended = False

    def feed(self, event: dict[str, Any]) -> None:
        kind = event.get("kind")
        if kind == "run.end":
            self.ended = True
            return
        if kind == "note":
            phase = event.get("lifecycle_phase")
            if phase == "browser.launch":
                duration = _ms(event.get("duration_ms"))
                if duration is not None:
                    self.launches += 1
                    self.launch_workers.add(str(event.get("worker") or "controller"))
                    self.launch_ms += duration
            elif isinstance(phase, str) and phase in PREPARATION:
                self._preparation(event, phase)
            return
        if kind not in ("step.start", "step.end", "test.waits", "test.start"):
            return
        test = str(event.get("test") or event.get("nodeid") or "")
        if not test:
            return
        if kind == "test.start":
            candidates = event.get("wait_sites")
            if isinstance(candidates, list):
                for site in candidates:
                    if not isinstance(site, dict):
                        continue
                    line = site.get("line")
                    name = str(site.get("kind"))
                    if type(line) is not int or line < 1 or name not in SITE_HINTS:
                        continue
                    file = test.split("::", 1)[0]
                    self.sites[file, line, name] = {
                        "file": _label(file),
                        "line": line,
                        "kind": name,
                        "literal_ms": _ms(site.get("literal_ms")),
                        "duration": "budget" if name in ("networkidle", "settle") else "fixed",
                        "hint": SITE_HINTS[name],
                    }
            return
        if kind == "test.waits":
            stats = event.get("by_op")
            if isinstance(stats, dict):
                for op, values in stats.items():
                    if op not in OP_HINTS or not isinstance(values, dict):
                        continue
                    ms = _ms(values.get("ms"))
                    n = values.get("n")
                    if ms is None or type(n) is not int or n < 1:
                        continue
                    key = (test, op)
                    total, count = self.operations.get(key, (0.0, 0))
                    self.operations[key] = round(total + ms, 1), count + n
            return
        worker = str(event.get("worker") or "controller")
        attempt = str(event.get("attempt_id") or "")
        owner = worker, test, attempt
        frame = self._tops.get(owner)
        step = event.get("step")
        depth = event.get("depth", 0)
        if not isinstance(step, str) or not step.strip() or type(depth) is not int or depth < 0:
            self.incomplete += 1
            if frame is not None:
                frame.incomplete = True
            return
        if kind == "step.start":
            line = event.get("source_line")
            # Use actual nesting for recovery and counts. A missing parent
            # cannot create phantom levels from the reported depth.
            if frame is not None and frame.depth >= depth:
                self.incomplete += frame.depth + 1 - depth
                while frame is not None and frame.depth >= depth:
                    frame = frame.parent
                if frame is not None:
                    frame.incomplete = True
            actual = 0 if frame is None else frame.depth + 1
            self._tops[owner] = _Step(
                step,
                line if type(line) is int and line > 0 else None,
                frame,
                actual,
                depth != actual,
                event if self.repeated is not None or self.fingerprints is not None else None,
            )
            return
        if frame is None:
            self.incomplete += 1
            return
        parent = frame.parent
        if frame.step != step:
            # A shortened display label can conceal a corrupt identity.
            # Preserve the separate omission in the repeat report, but never
            # rank it, charge a child duration or pass it to other observers.
            if _label(frame.step) == _label(step):
                self.id_collisions += 1
                if parent is not None:
                    parent.incomplete = True
                    self._tops[owner] = parent
                else:
                    del self._tops[owner]
                if self.repeated is not None and event.get("status") == "ok":
                    self.repeated.omitted += 1
                return
            self.incomplete += 1
            frame.incomplete = True
            return
        elapsed = _ms(event.get("duration_ms"))
        if parent is None:
            del self._tops[owner]
        else:
            self._tops[owner] = parent
            parent.children += 1
            if elapsed is None:
                parent.incomplete = True
            else:
                parent.nested_ms += elapsed
        children = event.get("children", frame.children)
        if (
            elapsed is None
            or frame.incomplete
            or frame.depth != depth
            or type(children) is not int
            or children != frame.children
            or frame.nested_ms > elapsed + 0.1
        ):
            self.incomplete += 1
            return
        self.step_count += 1
        self_ms = max(0.0, round(elapsed - frame.nested_ms, 1))
        # A frequent short step can miss every individual top-N slot.
        if self.repeated is not None and frame.start is not None:
            self.repeated.add(frame.start, event, self_ms)
        if self.fingerprints is not None and frame.start is not None:
            self.fingerprints.add(frame.start, event, self_ms, frame.children)
        if len(self.steps) == self.limit and self.steps[-1]["self_ms"] >= self_ms:
            return
        # Insert after ties to preserve the first observed examples. Avoid
        # sorting all previously retained steps when one enters the top N.
        insort_right(
            self.steps,
            {
                "test": _label(test),
                "worker": _label(worker),
                "attempt": _label(attempt),
                "step": _label(step),
                "line": frame.line,
                "status": _label(event.get("status")),
                "total_ms": elapsed,
                "self_ms": self_ms,
            },
            key=lambda row: -row["self_ms"],
        )
        if len(self.steps) > self.limit:
            self.steps.pop()

    def _preparation(self, event: dict[str, Any], phase: str) -> None:
        # Only known labels, never a URL, step detail or arbitrary payload.
        ms = _ms(event.get("duration_ms"))
        if ms is None:
            return
        parent = event.get("nested_in")
        if not isinstance(parent, str) or parent not in PARENTS:
            parent = None
        scope = "test" if event.get("test") else "worker"
        key = scope, phase, parent
        row = self.preparation.get(key)
        if row is None:
            row = self.preparation[key] = {
                "scope": scope,
                "phase": phase,
                "nested_in": parent,
                "ms": 0.0,
                "n": 0,
                "failed": 0,
                "skipped": 0,
                "reused": 0,
            }
        if event.get("skipped") is True:
            row["skipped"] += 1
        elif event.get("reused") is True:
            row["reused"] += 1
        else:
            row["n"] += 1
            if event.get("ok") is False:
                row["failed"] += 1
            row["ms"] = round(row["ms"] + ms, 1)

    def result(self) -> dict[str, Any]:
        # nlargest keeps insertion order for equal durations. Counts must
        # never break a tie or displace the first observed operation.
        ranked = nlargest(self.limit, self.operations, key=lambda key: self.operations[key][0])
        ops = []
        for test, op in ranked:
            ms, n = self.operations[test, op]
            ops.append({"test": _label(test), "op": op, "ms": ms, "n": n, "hint": OP_HINTS[op]})
        candidates_sorted = sorted(
            self.sites.values(),
            key=lambda site: (site["duration"] != "fixed", -(site["literal_ms"] or 0)),
        )
        return {
            "schema": SCHEMA,
            "run_end_seen": self.ended,
            "steps": self.step_count,
            "unpaired_or_invalid": self.incomplete + sum(f.depth + 1 for f in self._tops.values()),
            **({"id_collisions": self.id_collisions} if self.id_collisions else {}),
            "slow_steps": [row.copy() for row in self.steps],
            "preparation": [
                row.copy() for row in sorted(self.preparation.values(), key=lambda row: -row["ms"])
            ],
            "operation_groups": len(self.operations),
            "operations": ops,
            "source_candidates": len(self.sites),
            "wait_sites": [row.copy() for row in candidates_sorted[: self.limit]],
            "browser_launches": {
                "n": self.launches,
                "ms": round(self.launch_ms, 1),
                "workers": len(self.launch_workers),
                "hint": REUSE_HINT if self.launches > len(self.launch_workers) else None,
            },
        }


def summarize(
    events: Iterable[dict[str, Any]],
    *,
    limit: int = 15,
    repeated: RepeatedSteps | None = None,
    fingerprints: FingerprintReads | None = None,
) -> dict[str, Any]:
    """Rank exclusive step costs separately from engine operations and source candidates."""
    profile = Profiler(limit, repeated=repeated, fingerprints=fingerprints)
    for event in events:
        profile.feed(event)
    return profile.result()


def render(profile: dict[str, Any], *, top: int = 3) -> list[str]:
    lines = []
    for step in profile["slow_steps"][:top]:
        where = f" line {step['line']}" if step["line"] else ""
        lines.append(
            f"  {step['self_ms']:.1f} ms self / {step['total_ms']:.1f} ms total  "
            f"{step['test']} {step['step']}{where} ({step['status']})"
        )
    launches = profile["browser_launches"]
    if launches["hint"]:
        lines.append(
            f"  browser.launch x{launches['n']}  {launches['ms']:.1f} ms  {launches['hint']}"
        )
    for scope in ("test", "worker"):
        parts = [
            f"{r['phase']} x{r['n']} {r['ms']:.1f} ms"
            for r in profile.get("preparation", [])
            if r["scope"] == scope and r["n"] and r["phase"] != "context.configure"
        ]
        if parts:
            lines.append(f"  {scope} lifecycle  " + ", ".join(parts[:top]))
    for op in profile["operations"][:top]:
        lines.append(f"  {op['op']} x{op['n']}  {op['ms']:.1f} ms  {op['test']}  {op['hint']}")
    for site in profile["wait_sites"][:top]:
        ms = site["literal_ms"]
        value = f"{ms:g} ms" if ms is not None else "dynamic/default"
        lines.append(
            f"  possible {site['kind']} ({site['duration']} {value}, unmeasured)  "
            f"{site['file']}:{site['line']}  {site['hint']}"
        )
    if collisions := profile.get("id_collisions"):
        lines.append(
            f"  Partial timing data. Conflicting step IDs with the same label: {collisions}"
        )
    if profile["unpaired_or_invalid"] or not profile["run_end_seen"]:
        lines.append(
            f"  Partial timing data. Unpaired or invalid steps: {profile['unpaired_or_invalid']}"
        )
    return ["testence profile (overlapping measurements, do not add)", *lines] if lines else []
