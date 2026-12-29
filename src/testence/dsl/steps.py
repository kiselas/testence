"""Step primitives: every action is logged with its *intent*.

The intent (a human sentence: "open the host panel", "save the subnet form") is not
decoration. It is (a) what a triage agent reads instead of replaying the run,
(b) the future cache key for AI-materialized steps (``ai_step`` escape hatch),
(c) what a heal-diff preserves when a locator drifts. Project ActionMaps compose
these primitives; test cases should read as 5–15 intent-bearing lines.
"""

from __future__ import annotations

import re
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Iterator
from uuid import uuid4

from testence.engine import (
    Box,
    Capability,
    Engine,
    NetRecord,
    Target,
    UnsupportedCapability,
    _step_locator,
    engine_capabilities,
    require_capabilities,
    secondary_waits,
)
from testence.engine._fingerprint import (
    FieldSample,
    FingerprintFailure,
    field_sample,
    private_target,
)
from testence.engine.conditions import validate_network_wait
from testence.engine.network import capture_mark
from testence.engine.protocol import FingerprintIssue, NetworkCaptureError, network_incomplete
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore

if TYPE_CHECKING:
    from collections.abc import Mapping

    from testence.api import Response
    from testence.contracts import PlanSpec
    from testence.oracle import ExpectedState, OracleObservation
    from testence.persistence import PersistenceTracker


class StepFailed(AssertionError):
    def __init__(
        self, intent: str, cause: Exception, target: Target | None = None, matches: str = ""
    ) -> None:
        # What the target matched goes before the cause: Playwright appends a
        # multi-line call log to its message, and the answer should not sit under it.
        found = f": {matches}" if matches else ""
        super().__init__(f"step failed: {intent}{found} ({cause.__class__.__name__}: {cause})")
        self.intent = intent
        self.cause = cause
        self.target = target
        #: What the target resolved to when the step failed, or "" if unknown.
        self.matches = matches
        # A previous hard failure can be obscured by a later cleanup exception.
        # Keep only a ledger reference, never its message, target or traceback.
        self.earlier_step: int | None = None


@dataclass
class StepFailure:
    """What the runner needs to reason about a failure after the fact."""

    intent: str
    target: Target | None
    error: str


class SoftAssertionsFailed(AssertionError):
    """Checks that failed inside ``with ex.soft(...)``, raised once at its end."""

    def __init__(self, intent: str, failures: list[StepFailure]) -> None:
        self.intent = intent
        self.failures = list(failures)
        listed = "\n".join(f"  - {failure.intent}: {failure.error}" for failure in failures)
        count = len(failures)
        super().__init__(
            f"{count} check{'s' if count != 1 else ''} failed in {intent!r}:\n{listed}"
        )


def describe_matches(engine: Any, target: Target) -> str:
    """The engine's account of what ``target`` matches now; "" if it has none.

    A failed step puts it in its message; the MCP click and fill tools answer with it
    too, so an agent exploring a page reads the same hint as one running a test.
    """
    describe = getattr(engine, "describe_matches", None)
    if not callable(describe):
        return ""
    try:
        return str(describe(target))
    except Exception:  # noqa: BLE001 - a diagnostic never replaces the failure
        return ""


_UNSET: Any = object()


class ExpectedRequest:
    """What ``ex.expect_request`` found; ``record`` is set when the block ends."""

    def __init__(self, label: str) -> None:
        self.label = label
        self.record: NetRecord | None = None

    @property
    def response(self) -> NetRecord:
        """The completed record; raises before the block has finished or found one."""
        if self.record is None:
            raise RuntimeError(f"no response for {self.label} yet: read it after the block")
        return self.record


@dataclass
class ExpectedOutcome:
    name: str | None = None


@dataclass
class _EngineOperation:
    """DSL producer metadata, not an attestation of browser-side dispatch."""

    producer: str
    engine_type: str
    method: str
    dispatch: str = "not_called"
    together: str | None = None
    browser_context: str | None = None
    ticks: int | str | None = None
    preset: bool | None = None
    has_paths: bool | None = None
    by: str | None = None
    # A table or visible field can supply its fingerprint in the exact same sample.
    # Never carry it to another step or serialize it as operation metadata.
    snapshot: dict[str, Any] | None = None

    def to_json(self) -> dict[str, Any]:
        fields: dict[str, Any] = {
            "producer": self.producer,
            "engine_type": self.engine_type,
            "method": self.method,
            "dispatch": self.dispatch,
        }
        if self.together:
            fields["together"] = self.together
        if self.browser_context:
            fields["browser_context"] = self.browser_context
        if self.ticks is not None:
            fields["ticks"] = self.ticks
        if self.preset is not None:
            fields["preset"] = self.preset
        if self.has_paths is not None:
            fields["has_paths"] = self.has_paths
        if self.by is not None:
            fields["by"] = self.by
        return fields

    def invoke(self, method: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        try:
            result = method(*args, **kwargs)
        except Exception:
            self.dispatch = "raised"
            raise
        self.dispatch = "returned"
        return result


#: How often a green step's element fingerprint is taken (``evidence.fingerprints``).
FINGERPRINT_POLICIES = ("every-green", "once")


def _step_source(test_id: str) -> dict[str, int]:
    """Keep only the calling line in the test module, never stack data or source."""
    filename = test_id.partition("::")[0].replace("\\", "/")
    if not filename.endswith(".py"):
        return {}
    try:
        frame = sys._getframe(1)
        for _ in range(16):
            path = frame.f_code.co_filename.replace("\\", "/")
            if path == filename or path.endswith("/" + filename):
                return {"source_line": frame.f_lineno}
            if frame.f_back is None:
                break
            frame = frame.f_back
    except Exception:  # Frame access can be disabled by the runtime.
        return {}
    return {}


def _check_minimum(reader: str, minimum: Any) -> None:
    if isinstance(minimum, bool) or not isinstance(minimum, int) or minimum < 0:
        raise ValueError(f"{reader} minimum must be a non-negative integer")


class Actions:
    """Engine + evidence, bound to one test. Projects build ActionMaps on top."""

    def __init__(
        self,
        engine: Engine,
        writer: EvidenceWriter,
        test_id: str,
        store: FingerprintStore | None = None,
        *,
        fingerprints: str = "every-green",
        persistence: PersistenceTracker | None = None,
        plan: PlanSpec | None = None,
    ) -> None:
        if fingerprints not in FINGERPRINT_POLICIES:
            raise ValueError(f"fingerprints must be one of {', '.join(FINGERPRINT_POLICIES)}")
        self.engine = engine
        self._secondary_waits: tuple[Engine, list[dict[str, Any]]] | None = None
        self.writer = writer
        self.test_id = test_id
        self.store = store
        #: ``every-green``: a fingerprint after every green step with a target, so the
        #: store holds the last green run; ``once``: only when the store lacks it.
        self.fingerprints = fingerprints
        self._persistence = persistence
        self._plan = plan
        self._contexts: list[tuple[Engine, str]] | None = None
        if plan is not None:
            rules = (plan.extensions or {}).get("x-testence-ui")
            if isinstance(rules, dict) and any(
                isinstance(v, dict)
                and (
                    "together" in v
                    or any(action["method"] == "upload" for action in v.get("actions", ()))
                )
                for v in rules.values()
            ):
                self._contexts = []
        #: Set when a step raises; the runner reads it to build a heal proposal.
        self.last_failure: StepFailure | None = None
        self._first_failed_step: int | None = None
        self._step_no = 0
        #: Child counters, one per open step. An ActionMap method composes
        #: primitives, so steps nest — and a composite step's duration *contains*
        #: its children's. Recording how many children each step had is what lets
        #: `metrics.py` average leaves only: summing every step.end double-counted
        #: half of them (48 of 95 step starts in a recent run were nested, and the
        #: step total came out larger than the test total, which cannot be true).
        self._children: list[int] = []
        #: Fields the open steps add to their ``step.end`` (innermost last).
        self._annotations: list[dict[str, Any]] = []
        #: Failed checks collected by the open ``ex.soft`` block, if any.
        self._soft: list[StepFailure] | None = None
        self._soft_depth = 0
        observer = getattr(engine, "set_native_mock_observer", None)
        if callable(observer):
            observer(lambda **data: self.writer.emit("network.mocked", test=self.test_id, **data))
        # A goto's render probe waits for the first step that has no element to
        # wait for; a step with a target waits for its own element (B3).
        if hasattr(engine, "defer_render_probe"):
            engine.defer_render_probe = True
        #: Gates opened by ``ws_gate``; each is summarized when the test ends.
        self._ws_gates: list[WebSocketGate] = []
        gate_observer = getattr(engine, "set_ws_gate_observer", None)
        if callable(gate_observer):
            gate_observer(
                lambda **data: self.writer.emit(
                    "websocket.gated",
                    test=self.test_id,
                    browser_context=self._context_id(engine),
                    **data,
                )
            )

    # -- core wrapper ------------------------------------------------------

    @contextmanager
    def step(
        self,
        intent: str,
        target: Target | None = None,
        *,
        weakenings: tuple[str, ...] = (),
        check: bool = False,
        destination: Target | None = None,
        _operation: _EngineOperation | None = None,
        _absence: bool = False,
        _private_value: bool = False,
    ) -> Iterator[None]:
        """One recorded step. ``check=True`` marks an assertion, which an open
        ``ex.soft`` block records and lets the test continue past. ``destination``
        is a second element the step acts on; a failure describes it too."""
        self._step_no += 1
        step_id = f"s{self._step_no}"
        depth = len(self._children)
        if self._children:
            self._children[-1] += 1
        self._children.append(0)
        self._annotations.append({})
        # A nested step can switch back to the primary browser temporarily.
        capture = self._secondary_waits
        token = None
        if capture is not None and self.engine is not capture[0]:
            token = secondary_waits.active.set((self.engine, capture[1]))
        elif secondary_waits.active.get() is not None:
            token = secondary_waits.active.set(None)
        started = None
        slot = None
        locator_token = None
        try:
            # Absence on an unrendered page proves nothing. Probe as for
            # a step without a target before starting the step timer.
            self._render_probe(None if _absence else target)
            self.writer.emit(
                "step.start",
                test=self.test_id,
                step=step_id,
                intent=intent,
                target=target.describe() if target else None,
                weakenings=list(weakenings),
                depth=depth,
                **_step_source(self.test_id),
                **({"operation": _operation.to_json()} if _operation else {}),
            )
            private_field = _private_value or (
                _operation is not None
                and _operation.method in ("expect_value", "expect_table", "upload")
            )
            selection = _operation is not None and _operation.method == "select"
            if target is not None and _step_locator.reusable(target):
                slot = _step_locator.StepLocator(self.engine, target)
            if slot is not None or _step_locator.active.get() is not None:
                locator_token = _step_locator.active.set(slot)
            started = time.perf_counter()
            yield
        except Exception as exc:
            if slot is not None:
                slot.clear()
            if started is None:  # Render or writer failure before the step began.
                raise
            matches = (
                self._describe_matches(target)
                if not private_field
                and target is not None
                and not isinstance(exc, UnsupportedCapability)
                else ""
            )
            if destination is not None and not isinstance(exc, UnsupportedCapability):
                there = self._describe_matches(destination)
                if there:
                    matches = f"source: {matches or 'unknown'}; destination: {there}"
            if _private_value:
                # The native assertion may print both field values. Preserve
                # its exception for the caller, outside the step record.
                error = f"{exc.__class__.__name__}: exact field value not confirmed"
            elif selection and _operation is not None:
                # The call log and the matched select's inner text can list options.
                # Keep the original exception for the caller, out of the step record.
                error = f"{exc.__class__.__name__}: select by {_operation.by} failed"
                if matches and not matches.startswith("no element matches"):
                    matches = ""
            else:
                error = f"{exc.__class__.__name__}: {exc}"
            if matches:
                error = f"{error} [{matches}]"
            self.last_failure = StepFailure(intent=intent, target=target, error=error)
            # Only a completed check that disagreed is softened: an action that failed,
            # an unavailable engine or a broken browser still stops the test.
            from testence.oracle import OracleInconclusive

            softened = (
                check
                and self._soft is not None
                and isinstance(exc, AssertionError)
                and not isinstance(exc, (UnsupportedCapability, StepFailed, OracleInconclusive))
            )
            self._annotations.pop()
            self.writer.emit(
                "step.end",
                test=self.test_id,
                step=step_id,
                status="fail",
                duration_ms=round((time.perf_counter() - started) * 1000, 1),
                error=error,
                depth=depth,
                children=self._children.pop(),
                **({"soft": True} if softened else {}),
                **({"operation": _operation.to_json()} if _operation else {}),
            )
            if softened:
                assert self._soft is not None
                self._soft.append(self.last_failure)
                return
            number = int(step_id[1:])
            if self._first_failed_step is None:
                self._first_failed_step = number
            if isinstance(exc, UnsupportedCapability):
                raise
            failure = StepFailed(intent, exc, target, matches)
            # A parent starts before its children. Propagating the same failure
            # through it does not mean that two independent steps failed.
            if number > self._first_failed_step or (
                isinstance(exc, StepFailed) and exc.earlier_step == self._first_failed_step
            ):
                failure.earlier_step = self._first_failed_step
            raise failure from exc
        else:
            # Keep diagnostics outside the secondary wait ledger and the
            # action failure handler, but inside the locator's lifetime.
            if token is not None:
                secondary_waits.active.reset(token)
                token = None
            fingerprint, reason = self._fingerprint(
                intent,
                target,
                private_field=private_field
                or selection
                or (_operation is not None and _operation.method == "fill"),
                snapshot=_operation.snapshot if _operation else None,
            )
        finally:
            if slot is not None:
                slot.clear()
            if locator_token is not None:
                _step_locator.active.reset(locator_token)
            if token is not None:
                secondary_waits.active.reset(token)
        if reason == "stored":
            self._annotations[-1]["fingerprint_kept"] = reason
        elif reason:
            self._annotations[-1]["fingerprint_status"] = reason
        if (
            _operation is not None
            and _operation.method == "expect_value"
            and _operation.snapshot is not None
            and reason != "stored"
        ):
            self._annotations[-1]["fingerprint_source"] = "visible_value"
        self.writer.emit(
            "step.end",
            test=self.test_id,
            step=step_id,
            status="ok",
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
            fingerprint=fingerprint or None,
            depth=depth,
            children=self._children.pop(),
            **self._annotations.pop(),
            **({"operation": _operation.to_json()} if _operation else {}),
        )

    def _fingerprint(
        self,
        intent: str,
        target: Target | None,
        *,
        private_field: bool = False,
        snapshot: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        """The element's fingerprint after a green step, and why none was taken.

        It is the baseline a heal proposal is measured against. By default
        (``every-green``) it is taken after every green step with a target, so the
        store holds the last green run. With ``evidence.fingerprints: once`` a store
        that already holds it for the same step and target is not asked again
        (``"stored"``): one browser round trip saved per step on every green replay,
        and the baseline is the first green run of that step and target.
        """
        if target is None:
            return None, ""
        if (
            self.fingerprints == "once"
            and self.store is not None
            and self.store.holds(self.test_id, intent, target.describe())
        ):
            return None, "stored"
        if snapshot is not None:
            fingerprint = snapshot
        else:
            token = private_target.set(target) if private_field else None
            try:
                started = time.perf_counter_ns()
                fingerprint = self.engine.element_fingerprint(target)
                elapsed = time.perf_counter_ns() - started
            finally:
                if token is not None:
                    private_target.reset(token)
            # Only time the fresh engine call. A stored baseline or a snapshot
            # from an assertion incurred no separate diagnostic read.
            if self._annotations:
                self._annotations[-1]["fingerprint_read_us"] = elapsed // 1000
        if isinstance(fingerprint, FingerprintIssue) and self._annotations:
            self._annotations[-1]["fingerprint_issue"] = fingerprint.reason
        if isinstance(fingerprint, FingerprintFailure):
            return None, "invalid" if fingerprint.invalid else "error"
        # Older adapters can return None for an empty read. Never publish an
        # unexpected scalar or derive a reason from untrusted diagnostic text.
        if fingerprint is not None and not isinstance(fingerprint, dict):
            return None, "invalid"
        if not fingerprint:
            return None, "empty"
        if private_field:
            # Text can include initial textarea content, a filled editable
            # element's live value, or the labels of select options.
            fingerprint = {**fingerprint, "text": ""}
        if self.store is not None:
            # Remember what "working" looked like: the only baseline a heal
            # proposal can honestly be measured against.
            self.store.record(self.test_id, intent, target.describe(), fingerprint)
        return fingerprint, ""

    def _render_probe(self, target: Target | None) -> None:
        """Settle a goto's deferred render probe before this step starts.

        A step that needs its element present waits for it, which is a stronger
        readiness signal than "the app painted something"; a step without a target (a
        URL check, a screenshot, raw access, an oracle) and a check that passes on an
        absent element (``expect_hidden``, ``expect_count(..., 0)``) get the probe.
        """
        due = getattr(self.engine, "render_probe_due", None)
        if not callable(due) or not due():
            return
        if target is not None:
            self.engine.skip_render_probe()  # type: ignore[attr-defined]
        else:
            self.engine.flush_render_probe()  # type: ignore[attr-defined]

    def finish(self) -> None:
        """End of the test: a deferred render probe still due runs now.

        After a failed step it is dropped instead: it would only wait out its timeout
        on a page that broke, and evidence code that reads the page runs it anyway.
        """
        due = getattr(self.engine, "render_probe_due", None)
        if callable(due) and due():
            if self.last_failure is not None:
                self.engine.skip_render_probe()  # type: ignore[attr-defined]
            else:
                self.engine.flush_render_probe()  # type: ignore[attr-defined]
        self._finish_ws_gates()

    def _describe_matches(self, target: Target) -> str:
        return describe_matches(self.engine, target)

    def _engine_method(self, name: str) -> Callable[..., Any]:
        """An engine operation added after the first Engine protocol.

        A third-party engine written earlier may not have it; it then gets the same
        UnsupportedCapability as a missing capability, naming the operation, rather
        than an AttributeError from deep inside a step.
        """
        method = getattr(self.engine, name, None)
        if not callable(method):
            raise UnsupportedCapability(
                name,
                {f"{name} (not implemented by {type(self.engine).__name__})"},
                set(engine_capabilities(self.engine)),
            )
        return method  # type: ignore[no-any-return]

    # -- primitives ------------------------------------------------------------

    def record_browser_context(self) -> str:
        """Enable context IDs on subsequent typed operations and return the current ID.

        Call before the first action to correlate. IDs follow engine instances
        within this Actions object. Tabs on one engine share an ID. The ID
        identifies neither a user nor an authenticated session.
        """
        return self._context_id(self.engine)

    def _context_id(self, engine: Engine) -> str:
        """One opaque identity per engine in this test, even when switching back."""
        if self._contexts is None:
            self._contexts = []
        for known, name in self._contexts:
            if known is engine:
                return name
        name = uuid4().hex
        self._contexts.append((engine, name))
        return name

    def _operation(self, method: str) -> _EngineOperation:
        engine_type = type(self.engine)
        return _EngineOperation(
            producer=f"testence.dsl.steps.Actions.{method}",
            engine_type=f"{engine_type.__module__}.{engine_type.__qualname__}",
            method=method,
            browser_context=self._context_id(self.engine) if self._contexts is not None else None,
        )

    def goto(self, url: str, intent: str | None = None) -> None:
        with self.step(intent or f"open {url}"):
            require_capabilities(self.engine, "goto", Capability.NAVIGATION)
            self.engine.goto(url)

    def navigate(self, url: str, intent: str | None = None, *, hard: bool = False) -> bool:
        """Reach a route the fast way (client-side routing) — see Engine.navigate.

        Prefer this over ``goto`` for in-app navigation: a full reload costs
        seconds per call, the app's router costs milliseconds. Use ``hard=True``
        only when the case is *about* a fresh page load.
        """
        with self.step(intent or f"go to {url}"):
            require_capabilities(self.engine, "navigate", Capability.NAVIGATION)
            return self.engine.navigate(url, hard=hard)

    def open(self, route: str, intent: str | None = None) -> str:
        """Open a route the fastest correct way: the app's own router when the
        application is mounted on this origin, a document load otherwise (the first
        navigation, another origin, a route outside ``base_url``).

        Returns ``"navigate"`` or ``"goto"``, and the step's ``step.end`` records it as
        ``navigation``. Client-side navigation keeps mounted state: a case about a
        first load uses ``goto``.
        """
        with self.step(intent or f"open {route}"):
            require_capabilities(self.engine, "open", Capability.NAVIGATION)
            opener = getattr(self.engine, "open", None)
            if callable(opener):
                path = str(opener(route))
            else:  # engines written before open(): a document load, said so
                self.engine.goto(route)
                path = "goto"
            self._annotations[-1]["navigation"] = path
            return path

    def click(
        self,
        target: Target,
        intent: str | None = None,
        *,
        fast: bool = False,
        modifiers: list[str] | tuple[str, ...] | None = None,
    ) -> None:
        """Click. ``fast=True`` drops the actionability checks — see Engine.click.

        Worth it in a loop over rows that a readiness wait has already proved are
        rendered; never worth it on the first interaction with a screen, where the
        checks are the only thing that reports an overlay swallowing the click.
        ``modifiers=["Control"]`` holds keys during the click (``Alt``, ``Control``,
        ``ControlOrMeta``, ``Meta``, ``Shift``): a second row of a selection.
        """
        if modifiers:
            if fast:
                raise ValueError("click takes fast= or modifiers=, not both")
            held = "+".join(modifiers)
            self._click_with(
                target, intent or f"{held}+click {target.describe()}", modifiers=tuple(modifiers)
            )
            return
        weakening = ("fast-actionability",) if fast else ()
        operation = self._operation("click")
        with self.step(
            intent or f"click {target.describe()}",
            target,
            weakenings=weakening,
            _operation=operation,
        ):
            require_capabilities(self.engine, "click", Capability.DOM)
            if self._persistence is not None:
                mark = self.engine.net_mark()
                capture = capture_mark(self.engine)
            operation.invoke(self.engine.click, target, fast=fast)
            if self._persistence is not None:
                self._persistence.clicked(
                    f"s{self._step_no}",
                    target.describe(),
                    mark,
                    self.engine.net_mark(),
                    engine=self.engine,
                    capture=capture,
                )

    def _click_with(
        self,
        target: Target,
        intent: str,
        *,
        button: str = "left",
        click_count: int = 1,
        modifiers: tuple[str, ...] = (),
    ) -> None:
        operation = self._operation("click_with")
        with self.step(intent, target, _operation=operation):
            require_capabilities(self.engine, "click", Capability.DOM)
            operation.invoke(
                self._engine_method("click_with"),
                target,
                button=button,
                click_count=click_count,
                modifiers=modifiers,
            )

    def double_click(self, target: Target, intent: str | None = None) -> None:
        """Double-click: open a node of a diagram, select a word, reset a column."""
        self._click_with(target, intent or f"double-click {target.describe()}", click_count=2)

    def right_click(self, target: Target, intent: str | None = None) -> None:
        """Click with the right button, which opens a context menu."""
        self._click_with(target, intent or f"right-click {target.describe()}", button="right")

    def type(
        self, target: Target, text: str, intent: str | None = None, *, delay_ms: int = 0
    ) -> None:
        """Type ``text`` key by key at the caret, after what the field holds.

        For what a whole-value ``fill`` does not reach: a code editor, a masked
        input, a field that reacts to each key. The text is not echoed in the ledger.
        """
        with self.step(intent or f"type into {target.describe()}", target):
            require_capabilities(self.engine, "type", Capability.DOM, Capability.KEYBOARD)
            self._engine_method("type_text")(target, text, delay_ms=delay_ms)

    def fill(
        self, target: Target, value: str, intent: str | None = None, *, fast: bool = False
    ) -> None:
        """Fill a control, preserving application input events.

        ``fast=True`` skips actionability checks only. Use it for repeated fields
        after a readiness assertion, never as a way around a disabled or covered
        control.
        """
        weakening = ("fast-actionability",) if fast else ()
        operation = self._operation("fill")
        with self.step(
            intent or f"fill {target.describe()}",
            target,
            weakenings=weakening,
            _operation=operation,
        ):
            require_capabilities(self.engine, "fill", Capability.DOM)
            if fast:
                operation.invoke(self.engine.fill, target, value, fast=True)
            else:
                # Keep the default call compatible with existing Engine adapters
                # whose pre-fast signature accepted only target and value.
                operation.invoke(self.engine.fill, target, value)

    def select(
        self,
        target: Target,
        value: str | None = None,
        intent: str | None = None,
        *,
        label: str | None = None,
    ) -> None:
        """Choose an option by its ``value`` attribute, or by the ``label`` people read."""
        if (value is None) == (label is None):
            raise ValueError("select takes exactly one of value or label=")
        operation = self._operation("select")
        operation.by = "label" if label is not None else "value"
        with self.step(
            intent or f"select by {operation.by} in {target.describe()}",
            target,
            _operation=operation,
        ):
            require_capabilities(self.engine, "select", Capability.DOM)
            if label is not None:
                operation.invoke(self._engine_method("select_label"), target, label)
            else:
                operation.invoke(self.engine.select, target, str(value))

    def press(self, key: str, target: Target | None = None, intent: str | None = None) -> None:
        """Press a key (``"Enter"``, ``"Control+A"``), on ``target`` when given.

        With a target the control is focused first, so the key lands where the test
        says rather than wherever focus happens to be.
        """
        where = f" in {target.describe()}" if target is not None else ""
        with self.step(intent or f"press {key}{where}", target):
            if target is not None:
                require_capabilities(self.engine, "press", Capability.DOM, Capability.KEYBOARD)
                self.engine.focus(target)
            else:
                require_capabilities(self.engine, "press", Capability.KEYBOARD)
            self.engine.press(key)

    def check(self, target: Target, intent: str | None = None) -> None:
        with self.step(intent or f"check {target.describe()}", target):
            require_capabilities(self.engine, "check", Capability.DOM)
            self._engine_method("set_checked")(target, True)

    def uncheck(self, target: Target, intent: str | None = None) -> None:
        with self.step(intent or f"uncheck {target.describe()}", target):
            require_capabilities(self.engine, "uncheck", Capability.DOM)
            self._engine_method("set_checked")(target, False)

    def hover(self, target: Target, intent: str | None = None) -> None:
        with self.step(intent or f"hover {target.describe()}", target):
            require_capabilities(self.engine, "hover", Capability.DOM)
            self._engine_method("hover")(target)

    def drag(
        self,
        source: Target,
        destination: Target,
        intent: str | None = None,
        *,
        html5: bool = False,
        handle: Target | None = None,
    ) -> None:
        """Drag ``source`` onto ``destination``: a sortable list, a kanban card, a
        drop zone. The step's fingerprint is the source's, the element that moves.

        A real pointer drags by default. ``html5=True`` dispatches the HTML5
        drag-and-drop events instead, one frame apart and with one ``DataTransfer``:
        for rows outside the viewport, which a pointer drag does not scroll to, and
        for a ``draggable`` that turns on only after a mousedown on ``handle``.
        """
        if handle is not None and not html5:
            raise ValueError("drag handle= needs html5=True")
        described = f"drag {source.describe()} to {destination.describe()}"
        with self.step(intent or described, source, destination=destination):
            require_capabilities(self.engine, "drag", Capability.DOM)
            if html5:
                self._engine_method("html5_drag")(source, destination, handle=handle)
            else:
                self._engine_method("drag")(source, destination)

    def drag_by(
        self,
        target: Target,
        dx: float,
        dy: float = 0,
        intent: str | None = None,
        *,
        steps: int = 8,
    ) -> None:
        """Press in the middle of ``target``, move by ``dx``/``dy`` CSS pixels and
        release: the edge of a resizable panel, a column border, a slider.

        Read the result with ``ex.box`` afterwards; the drag itself asserts nothing.
        """
        if isinstance(steps, bool) or not isinstance(steps, int) or steps < 1:
            raise ValueError("drag_by steps must be a positive integer")
        with self.step(intent or f"drag {target.describe()} by {dx:+g}, {dy:+g}", target):
            require_capabilities(self.engine, "drag_by", Capability.DOM)
            self._engine_method("drag_by")(target, float(dx), float(dy), steps=steps)

    def _ui_check(
        self,
        method: str,
        target: Target,
        intent: str,
        expected: dict[str, Any],
        check: Callable[[], Any],
        assertion_id: str | None,
        claim_id: str | None,
    ) -> None:
        from testence.oracle import _assertion_identity, _emit_assertion, _source_location

        bound = _assertion_identity(assertion_id, claim_id)
        operation = self._operation(method) if bound else None
        with self.step(intent, target, check=True, _operation=operation):
            require_capabilities(self.engine, method, Capability.DOM)
            if operation is None:
                check()
                return
            source = _source_location(depth=3)
            step = f"s{self._step_no}"
            expected = {"target": target.describe(), **expected}
            outcome = "passed"
            actual = (
                {"target": target.describe(), "matched": True}
                if method == "expect_text"
                else expected
            )
            if method == "expect_value":
                actual = {"target": target.describe(), "matched": True, "visible": True}
            if method == "expect_text" and expected.get("unique") is True:
                actual["unique"] = True

            def observe() -> None:
                if method == "expect_value" and self.fingerprints == "every-green":
                    sample = FieldSample(self.engine, target)
                    token = field_sample.set(sample)
                    try:
                        check()
                    finally:
                        field_sample.reset(token)
                    operation.snapshot = sample.snapshot
                    return
                button_state = method in ("expect_enabled", "expect_disabled")
                if button_state:
                    self.engine.expect_visible(target)
                observed = check()
                if method == "expect_table":
                    if not isinstance(observed, dict) or observed.get("tag") != "table":
                        raise RuntimeError("table observation unavailable")
                    operation.snapshot = observed
                # The control may have disappeared while its state was pending.
                # Do not let a later reappearance stand in for the observed result.
                if button_state and not self.engine.is_visible(target):
                    raise AssertionError(f"{method}: target no longer visible: {target.describe()}")

            try:
                operation.invoke(observe)
            except Exception as exc:
                # A broken transport cannot establish a product violation.
                outcome = "failed" if isinstance(exc, AssertionError) else "inconclusive"
                actual = {"error": str(exc)}
                raise
            finally:
                if operation.dispatch != "not_called":
                    _emit_assertion(
                        self.writer,
                        self.test_id,
                        assertion_id=str(assertion_id),
                        claim_id=str(claim_id),
                        oracle_kind="ui",
                        expected=expected,
                        actual=actual,
                        diffs=[],
                        source=source,
                        outcome=outcome,
                        step=step,
                    )

    def expect_table(
        self,
        target: Target,
        intent: str | None = None,
        *,
        assertion_id: str,
        claim_id: str,
        timeout_ms: int = 3000,
    ) -> None:
        """Check all visible body rows together using the exact columns and rows in the plan."""
        from testence.engine.conditions import validate_wait
        from testence.table import bind, declaration

        validate_wait(timeout_ms=timeout_ms)
        rule = bind(self._plan, target, assertion_id, claim_id)
        self._ui_check(
            "expect_table",
            target,
            intent or f"expect exact table at {target.describe()}",
            declaration(rule),
            lambda: self._engine_method("expect_table")(
                target, rule["columns"], rule["rows"], timeout_ms
            ),
            assertion_id,
            claim_id,
        )

    def expect_together(
        self,
        group: str,
        targets: Mapping[str, Target],
        intent: str | None = None,
        *,
        timeout_ms: int = 3000,
    ) -> None:
        """Check all declared properties of a group in the same browser sample.

        Keys are the assertion IDs in the plan's together group. Each target
        must have the same direct within parent, use document CSS paths
        for a counted list, or address distinct headings by exact accessible
        name and matching text. The plan supplies exact text, button state or
        a visible row count of one. A counted list waits through an outgoing
        screen. A duplicate row or accessible heading fails immediately.
        """
        from testence.engine.conditions import validate_wait
        from testence.engine.protocol import SplitRow
        from testence.oracle import _emit_assertion, _source_location
        from testence.together import bind, expected_ui, observed_ui, result_conflict

        validate_wait(timeout_ms=timeout_ms)
        row, checks = bind(self._plan, group, targets)
        op = self._operation("expect_together")
        op.together = group
        with self.step(intent or f"expect {group} together", row, check=True, _operation=op):
            require_capabilities(self.engine, "expect_together", Capability.DOM)
            observe = self._engine_method("observe_together")
            source = _source_location()
            step = f"s{self._step_no}"
            results: list[str | None] = ["unavailable"] * len(checks)

            def read() -> list[str | None]:
                values = observe(row, checks, timeout_ms)
                if (
                    not isinstance(values, list)
                    or len(values) != len(checks)
                    or any(
                        v is not None and (type(v) is not str or v not in ("mismatch", "ambiguous"))
                        for v in values
                    )
                    or (
                        isinstance(values, SplitRow)
                        and ("mismatch" not in values or "ambiguous" in values)
                    )
                ):
                    raise RuntimeError("invalid row results")
                if any(values):
                    conflict = result_conflict(
                        [
                            (item.method, item.target.describe(), value)
                            for item, value in zip(checks, values, strict=True)
                        ]
                    )
                    if conflict:
                        raise RuntimeError(conflict)
                return values

            try:
                results = op.invoke(read)
            finally:
                for item, reason in zip(checks, results, strict=True):
                    expected = expected_ui(
                        group, item.method, item.target.describe(), item.expected
                    )
                    _emit_assertion(
                        self.writer,
                        self.test_id,
                        assertion_id=item.assertion_id,
                        claim_id=item.claim_id,
                        oracle_kind="ui",
                        expected=expected,
                        actual=observed_ui(expected, reason),
                        diffs=[],
                        source=source,
                        step=step,
                        outcome="inconclusive"
                        if reason == "unavailable"
                        else "failed"
                        if reason
                        else "passed",
                    )
            failures = [
                f"{item.assertion_id} ({reason})"
                for item, reason in zip(checks, results, strict=True)
                if reason
            ]
            if failures:
                detail = f"{group} did not hold together: {', '.join(failures)}"
                if isinstance(results, SplitRow):
                    detail += (
                        ". Each field matched separately, but no sample matched the entire group."
                    )
                raise AssertionError(detail)

    def expect_text(
        self,
        target: Target,
        text: str,
        intent: str | None = None,
        *,
        exact: bool = True,
        unique: bool = False,
        assertion_id: str | None = None,
        claim_id: str | None = None,
    ) -> None:
        """Use unique=True to require one target and one match per within scope."""
        if not isinstance(unique, bool):
            raise TypeError("unique must be a boolean")
        if self._plan is not None and assertion_id is not None:
            rules = (self._plan.extensions or {}).get("x-testence-ui")
            rule = rules.get(assertion_id) if isinstance(rules, dict) else None
            if isinstance(rule, dict) and rule.get("unique") is True:
                unique = True
        expected = {"text": text, "exact": exact}
        if unique:
            expected["unique"] = True

        def check() -> None:
            if unique:
                self._engine_method("expect_unique_text")(target, text, exact=exact)
            else:
                self.engine.expect_text(target, text, exact=exact)

        self._ui_check(
            "expect_text",
            target,
            intent or f"expect {text!r} at {target.describe()}",
            expected,
            check,
            assertion_id,
            claim_id,
        )

    def expect_visible(
        self,
        target: Target,
        intent: str | None = None,
        *,
        assertion_id: str | None = None,
        claim_id: str | None = None,
    ) -> None:
        """Assert visibility, optionally binding the observed result to a UI claim."""
        self._ui_check(
            "expect_visible",
            target,
            intent or f"expect {target.describe()} visible",
            {"visible": True},
            lambda: self.engine.expect_visible(target),
            assertion_id,
            claim_id,
        )

    def expect_hidden(self, target: Target, intent: str | None = None) -> None:
        """Check disappearance. The operation describes the DSL call, without binding a claim."""
        operation = self._operation("expect_hidden")
        with self.step(
            intent or f"expect {target.describe()} gone",
            target,
            check=True,
            _absence=True,
            _operation=operation,
        ):
            require_capabilities(self.engine, "expect_hidden", Capability.DOM)
            method = getattr(self.engine, "expect_hidden", None)
            # Keep the wait and its exception semantics on pre-expect_hidden engines.
            operation.invoke(method if callable(method) else self.engine.wait_while_visible, target)

    def reset_storage(
        self, keys: list[str] | tuple[str, ...], intent: str | None = None, *, session: bool = False
    ) -> int:
        """Remove the named keys from the page's ``localStorage`` (``sessionStorage``
        with ``session=True``); returns how many were set. For a page shared with the
        previous test (``page_reuse: module``): clear what that test left behind and
        this test must not read, such as a saved filter or a draft."""
        names = [str(key) for key in keys]
        if not names:
            raise ValueError("reset_storage needs at least one key")
        area = "sessionStorage" if session else "localStorage"
        with self.step(intent or f"reset {area} {', '.join(names)}"):
            require_capabilities(self.engine, "reset_storage", Capability.SESSION)
            return int(self._engine_method("remove_storage_items")(names, session=session))

    def set_storage(
        self, items: dict[str, str], intent: str | None = None, *, session: bool = False
    ) -> None:
        """Set keys of the page's ``localStorage`` (``sessionStorage`` with
        ``session=True``): a saved filter, column widths, a language. Values are not
        echoed in the ledger. Before the first navigation the values are written for
        every document the page loads."""
        if not items or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in items.items()
        ):
            raise ValueError("set_storage takes a non-empty mapping of strings to strings")
        area = "sessionStorage" if session else "localStorage"
        with self.step(intent or f"set {area} {', '.join(items)}"):
            require_capabilities(self.engine, "set_storage", Capability.SESSION)
            for key, value in items.items():
                self.engine.set_storage_item(key, value, session=session)

    def set_viewport(self, width: int, height: int, intent: str | None = None) -> None:
        """Resize the page's viewport for this test: a narrow window, a scrollbar case.

        The page is then not handed to the next test (``page_reuse: module``)."""
        for value in (width, height):
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 4096:
                raise ValueError("set_viewport takes integer width and height in 1..4096")
        with self.step(intent or f"set the window to {width}x{height}"):
            require_capabilities(self.engine, "set_viewport", Capability.EMULATION)
            self._engine_method("set_viewport")(width, height)

    def viewport(self, intent: str | None = None) -> tuple[int, int]:
        """The page's viewport as ``(width, height)``."""
        with self.step(intent or "read the window size"):
            require_capabilities(self.engine, "viewport", Capability.EMULATION)
            size = self._engine_method("viewport_size")()
            return int(size["width"]), int(size["height"])

    def reload(self, intent: str | None = None) -> None:
        """Load the current page again: what survives a refresh (stored widths, a
        draft, a session). Waits for the application to draw, as ``goto`` does."""
        with self.step(intent or "reload the page"):
            require_capabilities(self.engine, "reload", Capability.NAVIGATION)
            self._engine_method("reload")()

    def new_page(self, url: str | None = None, intent: str | None = None) -> None:
        """Open a second tab of the same login and continue on it: another client of
        the same user, with its own document, history and sockets (a case about two
        windows). ``url`` is opened in it like ``goto``. Return with
        ``ex.switch_page(0)`` or ``ex.close_page()``. The page is then not handed on."""
        with self.step(intent or f"open a new tab{' at ' + url if url else ''}"):
            require_capabilities(self.engine, "new_page", Capability.POPUPS)
            self._engine_method("new_page")(url)

    def expect_settled(
        self, target: Target, intent: str | None = None, *, timeout_ms: int | None = None
    ) -> None:
        """Wait until the target has stopped moving: the same box two frames running,
        wholly inside the viewport. Use it before reading the geometry of anything that
        animates in (a drawer, a sliding panel), whose size mid-transition is not the
        size it keeps."""
        with self.step(intent or f"expect {target.describe()} settled", target, check=True):
            require_capabilities(self.engine, "expect_settled", Capability.DOM)
            self._engine_method("expect_settled")(target, timeout_ms=timeout_ms)

    # -- readers ------------------------------------------------------------------
    #
    # A reader returns what the page shows to the test, which then asserts on it.
    # The step adds the read's size to the ledger, not its value: text on a page can
    # be a secret. (The element's fingerprint, taken after every green step with a
    # target, keeps its first 80 characters, redacted like all evidence.) Unlike
    # ``ex.native`` a reader leaves the page fit to hand on to the next test
    # (``page_reuse: module``).

    def _read(self, **size: Any) -> None:
        self._annotations[-1]["read"] = size

    def text(self, target: Target, intent: str | None = None) -> str:
        """The visible text of the one element ``target`` matches, once it exists.

        Two matches fail the step, naming both: a reader is as strict as a click.
        """
        with self.step(intent or f"read the text of {target.describe()}", target):
            require_capabilities(self.engine, "text", Capability.DOM)
            value = str(self.engine.read_text(target))
            self._read(chars=len(value))
            return value

    def texts(self, target: Target, intent: str | None = None, *, minimum: int = 1) -> list[str]:
        """The texts of every element ``target`` matches, in document order.

        Waits until at least ``minimum`` elements exist, so a list read right after a
        navigation is not read empty. ``minimum=0`` reads what is there now, which may
        be nothing.
        """
        _check_minimum("texts", minimum)
        with self.step(
            intent or f"read the texts of {target.describe()}", target, _absence=minimum == 0
        ):
            require_capabilities(self.engine, "texts", Capability.DOM)
            if minimum and callable(getattr(type(self.engine), "read_texts_at_least", None)):
                raw = self._engine_method("read_texts_at_least")(target, minimum)
            else:
                if minimum:
                    self.engine.wait_for_count(target, minimum)
                raw = self.engine.read_all_texts(target)
            values = [str(value) for value in raw]
            if len(values) < minimum:
                raise AssertionError(f"expected at least {minimum} elements, read {len(values)}")
            self._read(items=len(values), chars=sum(len(value) for value in values))
            return values

    def count(self, target: Target, intent: str | None = None) -> int:
        """How many elements ``target`` matches now. No waiting: to wait for a
        number, use ``expect_count``."""
        with self.step(intent or f"count {target.describe()}", target, _absence=True):
            require_capabilities(self.engine, "count", Capability.DOM)
            found = int(self.engine.count(target))
            self._read(items=found)
            return found

    def is_visible(self, target: Target, intent: str | None = None) -> bool:
        """Whether the element is visible now, without waiting for it either way.

        For a branch the product really has (a banner that may or may not be shown);
        a check that the element appears or goes is ``expect_visible`` or
        ``expect_hidden``.
        """
        with self.step(intent or f"is {target.describe()} visible", target, _absence=True):
            require_capabilities(self.engine, "is_visible", Capability.DOM)
            visible = bool(self._engine_method("is_visible")(target))
            self._read(visible=visible)
            return visible

    def attribute(self, target: Target, name: str, intent: str | None = None) -> str | None:
        """The attribute ``name`` of the one element ``target`` matches, or None."""
        with self.step(intent or f"read [{name}] of {target.describe()}", target):
            require_capabilities(self.engine, "attribute", Capability.DOM)
            value = self._engine_method("read_attribute")(target, name)
            self._read(chars=len(value) if value is not None else None)
            return None if value is None else str(value)

    def box(self, target: Target, intent: str | None = None, *, settled: bool = False) -> Box:
        """Where the element is drawn, once it is visible.

        ``settled=True`` first waits until it has stopped moving (``expect_settled``):
        a panel that slides in has its final width only at the end of the slide.
        """
        with self.step(intent or f"measure {target.describe()}", target):
            require_capabilities(self.engine, "box", Capability.DOM)
            if settled and callable(getattr(type(self.engine), "settled_bounding_box", None)):
                raw = self._engine_method("settled_bounding_box")(target)
            else:
                if settled:
                    self._engine_method("expect_settled")(target, timeout_ms=None)
                raw = self._engine_method("bounding_box")(target)
            box = Box.of(raw)
            self._read(width=round(box.width, 1), height=round(box.height, 1))
            return box

    def boxes(self, target: Target, intent: str | None = None, *, minimum: int = 1) -> list[Box]:
        """Where every visible element ``target`` matches is drawn, in document order:
        the headers of a table, the cards of a board. The minimum counts
        matching elements, including those with no drawable box."""
        _check_minimum("boxes", minimum)
        with self.step(
            intent or f"measure every {target.describe()}", target, _absence=minimum == 0
        ):
            require_capabilities(self.engine, "boxes", Capability.DOM)
            if minimum and callable(getattr(type(self.engine), "bounding_boxes_at_least", None)):
                raw = self._engine_method("bounding_boxes_at_least")(target, minimum)
            else:
                if minimum:
                    self.engine.wait_for_count(target, minimum)
                raw = self._engine_method("bounding_boxes")(target)
            found = [Box.of(box) for box in raw]
            self._read(items=len(found))
            return found

    def url(self, intent: str | None = None) -> str:
        """The address of the current page. To wait for one, use ``expect_url``."""
        with self.step(intent or "read the page address"):
            require_capabilities(self.engine, "url", Capability.NAVIGATION)
            return str(self.engine.current_url())

    def storage_item(
        self, key: str, intent: str | None = None, *, session: bool = False
    ) -> str | None:
        """One value of the page's ``localStorage`` (``sessionStorage`` with
        ``session=True``), or None when it is not set."""
        area = "sessionStorage" if session else "localStorage"
        with self.step(intent or f"read {area} {key}"):
            require_capabilities(self.engine, "storage_item", Capability.SESSION)
            value = self._engine_method("storage_item")(key, session=session)
            self._read(chars=len(value) if value is not None else None)
            return None if value is None else str(value)

    def read_js(
        self, intent: str, function: str, arg: Any = None, *, target: Target | None = None
    ) -> Any:
        """Call a JavaScript function that reads the page, and return its result.

        ``ex.read_js("read the stored widths", "key => JSON.parse(localStorage[key])",
        "widths")``. For what no reader above expresses: a computed style, a value
        the product keeps in a global. With ``target`` the function is called as
        ``function(element, arg)`` on the one element it matches, waiting for it like
        a click. It is one recorded step and, unlike ``ex.native``, does not stop the
        page from being handed to the next test: the function must only read.
        Anything that acts on the page belongs in an action or in ``ex.native``.
        """
        if not isinstance(intent, str) or not intent.strip():
            raise ValueError("ex.read_js needs an intent saying what the function reads")
        if not isinstance(function, str) or not function.strip():
            raise ValueError("ex.read_js needs the JavaScript function as a string")
        with self.step(intent, target):
            require_capabilities(self.engine, "read_js", Capability.JAVASCRIPT)
            if target is not None:
                result = self._engine_method("evaluate_on")(target, function, arg)
            else:
                result = self._engine_method("evaluate")(function, arg)
            self._read(type=type(result).__name__)
            return result

    # -- state assertions --------------------------------------------------------
    #
    # Exact by default, like expect_text. A state that never holds is a failed
    # assertion (AssertionError), which reports file as ``failed``.

    def input_value(self, target: Target, intent: str | None = None) -> str:
        """Read a field once. Use expect_value first when waiting for an app suggestion.

        The value is returned to test code, never included in the step ledger.
        """
        with self.step(intent or f"read value of {target.describe()}", target):
            return self.engine.input_value(target)

    def expect_value(
        self,
        target: Target,
        value: str,
        intent: str | None = None,
        *,
        assertion_id: str | None = None,
        claim_id: str | None = None,
    ) -> None:
        """Exact field value. Bound UI proof also requires a single visible control."""
        if assertion_id is not None or claim_id is not None:
            if not isinstance(value, str):
                raise TypeError("expect_value requires a string")
            reviewed = False
            if self._plan is not None and assertion_id is not None:
                rules = (self._plan.extensions or {}).get("x-testence-ui")
                rule = rules.get(assertion_id) if isinstance(rules, dict) else None
                if isinstance(rule, dict) and rule.get("check") == "expect_value":
                    reviewed = any(
                        spec.id == assertion_id
                        and spec.claim_id == claim_id
                        and spec.expected == value
                        for spec in self._plan.assertions
                    )
                    if not reviewed:
                        raise ValueError("expect_value differs from the exact plan value")
            self._ui_check(
                "expect_value",
                target,
                intent or f"expect exact visible value at {target.describe()}",
                {"exact": True, "visible": True, "value_from_plan": reviewed},
                lambda: self._engine_method("expect_visible_value")(target, value),
                assertion_id,
                claim_id,
            )
            return
        with self.step(
            intent or f"expect exact value at {target.describe()}",
            target,
            check=True,
            _private_value=True,
        ):
            require_capabilities(self.engine, "expect_value", Capability.DOM)
            self._engine_method("expect_value")(target, value)

    def expect_count(self, target: Target, count: int, intent: str | None = None) -> None:
        with self.step(
            intent or f"expect {count} of {target.describe()}",
            target,
            check=True,
            _absence=count == 0,
        ):
            require_capabilities(self.engine, "expect_count", Capability.DOM)
            self._engine_method("expect_count")(target, count)

    def expect_enabled(
        self,
        target: Target,
        intent: str | None = None,
        *,
        assertion_id: str | None = None,
        claim_id: str | None = None,
    ) -> None:
        self._ui_check(
            "expect_enabled",
            target,
            intent or f"expect {target.describe()} enabled",
            {"enabled": True},
            lambda: self._engine_method("expect_enabled")(target, True),
            assertion_id,
            claim_id,
        )

    def expect_disabled(
        self,
        target: Target,
        intent: str | None = None,
        *,
        assertion_id: str | None = None,
        claim_id: str | None = None,
    ) -> None:
        self._ui_check(
            "expect_disabled",
            target,
            intent or f"expect {target.describe()} disabled",
            {"enabled": False},
            lambda: self._engine_method("expect_enabled")(target, False),
            assertion_id,
            claim_id,
        )

    def expect_checked(
        self, target: Target, intent: str | None = None, *, checked: bool = True
    ) -> None:
        state = "checked" if checked else "unchecked"
        with self.step(intent or f"expect {target.describe()} {state}", target, check=True):
            require_capabilities(self.engine, "expect_checked", Capability.DOM)
            self._engine_method("expect_checked")(target, checked)

    def expect_attribute(
        self, target: Target, name: str, value: str, intent: str | None = None
    ) -> None:
        with self.step(
            intent or f"expect {target.describe()} [{name}] == {value!r}", target, check=True
        ):
            require_capabilities(self.engine, "expect_attribute", Capability.DOM)
            self._engine_method("expect_attribute")(target, name, value)

    def expect_url(
        self,
        *,
        contains: str | None = None,
        equals: str | None = None,
        intent: str | None = None,
    ) -> None:
        """The page URL contains ``contains``, or equals ``equals`` (relative to base_url)."""
        if (contains is None) == (equals is None):
            raise ValueError("expect_url takes exactly one of contains= or equals=")
        shown = f"to contain {contains!r}" if contains is not None else f"to be {equals!r}"
        with self.step(intent or f"expect the URL {shown}", check=True):
            require_capabilities(self.engine, "expect_url", Capability.NAVIGATION)
            self._engine_method("expect_url")(contains=contains, equals=equals)

    def expect_screenshot(
        self,
        baseline: str,
        *,
        baseline_digest: str,
        assertion_id: str,
        claim_id: str,
        intent: str = "Viewport matches the accepted visual baseline",
    ) -> dict[str, Any]:
        """Bound visual UI assertion; unusable evidence is inconclusive, never green."""
        from pathlib import Path

        from testence.oracle import _emit_assertion, _source_location
        from testence.visual import compare_baseline

        source = _source_location()
        expected = {"baseline_digest": baseline_digest}
        operation = self._operation("expect_screenshot")
        with self.step(intent, check=True, _operation=operation):
            step = f"s{self._step_no}"
            try:
                result: dict[str, Any] = operation.invoke(
                    compare_baseline,
                    self.engine,
                    Path(baseline),
                    self.writer.test_dir(self.test_id) / "pack",
                    baseline_digest=baseline_digest,
                )
            except Exception as exc:
                _emit_assertion(
                    self.writer,
                    self.test_id,
                    assertion_id=assertion_id,
                    claim_id=claim_id,
                    oracle_kind="ui",
                    expected=expected,
                    actual={"error": str(exc)},
                    diffs=[],
                    source=source,
                    outcome="inconclusive",
                    step=step,
                )
                raise
            _emit_assertion(
                self.writer,
                self.test_id,
                assertion_id=assertion_id,
                claim_id=claim_id,
                oracle_kind="ui",
                expected=expected,
                actual=result,
                diffs=[]
                if result["outcome"] == "passed"
                else [{"field": "viewport", "visual": result}],
                source=source,
                outcome=result["outcome"],
                step=step,
            )
            if result["outcome"] != "passed":
                raise AssertionError(f"visual mismatch: {result['changed_pixels']} pixels changed")
            return result

    def focus(self, target: Target, intent: str | None = None) -> None:
        with self.step(intent or f"focus {target.describe()}", target):
            require_capabilities(self.engine, "focus", Capability.DOM, Capability.KEYBOARD)
            self.engine.focus(target)

    def scroll_into_view(self, target: Target, intent: str | None = None) -> None:
        with self.step(intent or f"scroll to {target.describe()}", target):
            require_capabilities(self.engine, "scroll_into_view", Capability.DOM)
            self.engine.scroll_into_view(target)

    def upload(self, target: Target, paths: list[str], intent: str | None = None) -> None:
        operation = self._operation("upload")
        # set_input_files([]) clears a picker. Never record the names or contents.
        operation.has_paths = bool(paths) and all(paths)
        with self.step(
            intent or f"upload file through {target.describe()}", target, _operation=operation
        ):
            require_capabilities(self.engine, "upload", Capability.DOM, Capability.FILES)
            try:
                operation.invoke(self.engine.upload, target, paths)
            except UnsupportedCapability:
                raise
            except Exception as exc:
                # A browser or filesystem error can echo an absolute path.
                raise RuntimeError(f"file selection failed ({type(exc).__name__})") from None

    def download(self, target: Target, path: str, intent: str | None = None) -> str:
        with self.step(intent or f"download from {target.describe()}", target):
            require_capabilities(self.engine, "download", Capability.DOM, Capability.FILES)
            return self.engine.click_and_download(target, path)

    def popup(self, target: Target, intent: str | None = None) -> None:
        with self.step(intent or f"open popup from {target.describe()}", target):
            require_capabilities(self.engine, "popup", Capability.DOM, Capability.POPUPS)
            self.engine.click_and_popup(target)

    def dialog(
        self,
        target: Target,
        intent: str | None = None,
        *,
        accept: bool = True,
        prompt: str | None = None,
    ) -> str:
        with self.step(intent or f"handle dialog from {target.describe()}", target):
            require_capabilities(self.engine, "dialog", Capability.DOM, Capability.DIALOGS)
            return self.engine.click_with_dialog(target, accept=accept, prompt=prompt)

    @contextmanager
    def frame(self, target: Target, intent: str | None = None) -> Iterator[None]:
        with self.step(intent or f"enter frame {target.describe()}", target):
            require_capabilities(self.engine, "frame", Capability.DOM, Capability.FRAMES)
            with self.engine.frame(target):
                yield

    @contextmanager
    def soft(self, intent: str) -> Iterator[None]:
        """Run every check in the block, then fail once listing the ones that failed.

        ``with ex.soft("the order summary"):`` suits a screen of independent facts —
        totals, badges, labels — where the first wrong one should not hide the rest.
        Each failed check is still its own failed step in the ledger (marked
        ``soft``). Actions, unavailable engines and browser errors are not softened:
        they stop the test at once, as outside the block. Blocks do not nest.
        For independent bound mapping comparisons use ``verify(..., collect=True)``
        directly in this group. Plain ``verify`` still stops at the first mismatch.
        """
        if not isinstance(intent, str) or not intent.strip():
            raise ValueError("ex.soft needs an intent naming what the checks describe")
        if self._soft is not None:
            raise RuntimeError("ex.soft blocks do not nest")
        with self.step(intent):
            self._soft = []
            self._soft_depth = len(self._children)
            try:
                yield
            finally:
                failures, self._soft = self._soft, None
                self._soft_depth = 0
            if failures:
                raise SoftAssertionsFailed(intent, failures)

    def switch_page(
        self,
        index: int | None = None,
        intent: str | None = None,
        *,
        url_contains: str | None = None,
    ) -> None:
        """Continue on another open page (tab): by position, or by part of its URL.

        ``url_contains`` waits for a tab the application is still opening.
        """
        if (index is None) == (url_contains is None):
            raise ValueError("switch_page takes exactly one of index or url_contains=")
        shown = f"page {index}" if index is not None else f"the page at {url_contains!r}"
        with self.step(intent or f"switch to {shown}"):
            require_capabilities(self.engine, "switch_page", Capability.POPUPS)
            if index is not None:
                self.engine.switch_page(index)
            else:
                self._engine_method("switch_page_matching")(url_contains)

    def close_page(self, intent: str | None = None) -> None:
        """Close the current page and continue on the most recently opened one left."""
        with self.step(intent or "close the current page"):
            require_capabilities(self.engine, "close_page", Capability.POPUPS)
            self._engine_method("close_page")()

    @property
    def clock(self) -> Clock:
        """Fake time for the page: ``ex.clock.install(...)``, ``fast_forward``, ..."""
        return Clock(self)

    @contextmanager
    def native(self, intent: str) -> Iterator[Any]:
        """Hand the engine's own page object to code the DSL does not express.

        ``with ex.native("sign on the pad") as page: page.mouse...`` runs as one
        recorded step: its intent, duration and failure land in the ledger like any
        other, and a ``native.used`` event marks that the interactions inside were not
        recorded one by one. Healing is not proposed for a failure inside, because no
        target was addressed through the DSL. An engine without the ``browser.native``
        capability refuses before the block runs (ADR-0027).
        """
        if not isinstance(intent, str) or not intent.strip():
            raise ValueError("ex.native needs an intent saying what the native code does")
        with self.step(intent):
            require_capabilities(self.engine, "native", Capability.NATIVE)
            provider = getattr(self.engine, "native_page", None)
            if not callable(provider):
                raise UnsupportedCapability(
                    "native",
                    {Capability.NATIVE.value},
                    set(engine_capabilities(self.engine)) - {Capability.NATIVE.value},
                )
            self.writer.emit("native.used", test=self.test_id, intent=intent)
            yield provider()

    def verify(
        self,
        name: str,
        expected: dict[str, Any],
        actual: dict[str, Any],
        *,
        assertion_id: str | None = None,
        claim_id: str | None = None,
        oracle_kind: str = "api",
        collect: bool = False,
    ) -> None:
        """Compare fields of two mappings and optionally satisfy a PlanSpec assertion.

        For ordered lists, pass {"items": rows} on each side.
        Set collect=True directly inside ex.soft for independent, bound API
        or custom comparisons. The group fails after recording all mismatches.
        """

        from testence.oracle import _record_comparison, _source_location

        if not isinstance(collect, bool):
            raise ValueError("verify collect must be a boolean")
        if collect:
            if self._soft is None or len(self._children) != self._soft_depth:
                raise ValueError("verify collect=True belongs directly inside ex.soft")
            if oracle_kind not in ("api", "custom") or not all(
                isinstance(key, str) and key.strip() for key in (assertion_id, claim_id)
            ):
                raise ValueError("verify collect=True requires a bound api or custom assertion")
            if self._plan is not None and not any(
                spec.id == assertion_id and spec.claim_id == claim_id and spec.oracle == oracle_kind
                for spec in self._plan.assertions
            ):
                raise ValueError("verify collect=True differs from the planned assertion")

        failure = _record_comparison(
            self.writer,
            self.test_id,
            name,
            expected,
            actual,
            assertion_id=assertion_id,
            claim_id=claim_id,
            oracle_kind=oracle_kind,
            source=_source_location() if assertion_id is not None else None,
        )
        if failure is not None:
            if not collect or self._soft is None:
                raise failure
            self.last_failure = StepFailure(name, None, f"OracleFailed: {failure}")
            self._soft.append(self.last_failure)

    def verify_state(
        self,
        name: str,
        read: Callable[[], Response],
        expected: ExpectedState,
        *,
        deadline_ms: int = 3_000,
        poll_ms: int = 100,
        assertion_id: str | None = None,
        claim_id: str | None = None,
    ) -> OracleObservation:
        """Poll a fresh authoritative read until the declared state is stable."""

        from testence.oracle import _source_location, verify_expected_state

        return verify_expected_state(
            self.writer,
            self.test_id,
            name,
            read,
            expected,
            _guard=self._persistence.begin(
                assertion_id, self.engine, self.writer, self.test_id, pending_ms=deadline_ms
            )
            if self._persistence
            else None,
            deadline_ms=deadline_ms,
            poll_ms=poll_ms,
            assertion_id=assertion_id,
            claim_id=claim_id,
            source=_source_location() if assertion_id is not None else None,
        )

    def settle(self, timeout_ms: int = 1_500) -> bool:
        """Wait for in-flight requests. Not a step: it records nothing and asserts
        nothing, it just stops the test from reading a half-loaded page."""
        require_capabilities(self.engine, "settle", Capability.NETWORK)
        return self.engine.settle(timeout_ms)

    def attach(
        self,
        name: str,
        data: bytes | str | Path,
        *,
        media_type: str | None = None,
    ) -> None:
        """Keep a file with this test's evidence and ship it in every export.

        A payload the test built, a server log excerpt, a picture: ``data`` is text,
        bytes or a path. Text is redacted like all evidence; a binary file cannot be
        and is stored as given (``redaction: none``), so only a ``full`` export carries
        it. ``media_type`` defaults from the name's extension.
        """
        content = data.read_bytes() if isinstance(data, Path) else data
        self.writer.attach(self.test_id, name, content, media_type)

    def wait_for_view(
        self, checks: list[dict[str, Any]], *, timeout_ms: int = 3000, intent: str | None = None
    ) -> None:
        """Synchronize on one coherent DOM sample, including after component replacement."""
        from testence.engine.view import validate_view

        validate_view(checks, timeout_ms)
        with self.step(intent or f"wait for {len(checks)} view conditions together"):
            require_capabilities(self.engine, "wait_for_view", Capability.DOM)
            self.engine.wait_for_view(checks, timeout_ms=timeout_ms)

    def wait_for(
        self,
        target: Target,
        *,
        state: str = "visible",
        text: str | None = None,
        count: int | None = None,
        timeout_ms: int = 3_000,
        intent: str | None = None,
    ) -> None:
        """Synchronize with a DOM condition; this does not bind an assertion."""
        from testence.engine.conditions import validate_wait, wait_for

        validate_wait(state=state, text=text, count=count, timeout_ms=timeout_ms)
        with self.step(
            intent or f"wait for {state}",
            target,
            _absence=state == "hidden" or (state == "count" and count == 0),
        ):
            require_capabilities(self.engine, "wait_for", Capability.DOM)
            wait_for(
                self.engine, target, state=state, text=text, count=count, timeout_ms=timeout_ms
            )

    @contextmanager
    def expect_ws(
        self,
        payload_contains: str | None = None,
        *,
        path: str | None = None,
        fields: dict[str, Any] | None = None,
        event: str | None = None,
        namespace: str | None = None,
        timeout_ms: int = 3_000,
        intent: str | None = None,
    ) -> Iterator[None]:
        """Mark before the action and wait for a matching WebSocket message after the mark."""
        from testence.engine.conditions import validate_wait
        from testence.engine.ws_match import WsMatch

        validate_wait(timeout_ms=timeout_ms)
        matcher = WsMatch(
            path=path,
            payload_contains=payload_contains,
            fields=fields,
            event=event,
            namespace=namespace,
        )
        require_capabilities(self.engine, "expect_ws", Capability.WEBSOCKET)
        with self.step(intent or "wait for a WebSocket message"):
            try:
                mark = self.engine.ws_mark()
            except Exception:
                raise RuntimeError("could not mark WebSocket messages") from None
            yield
            try:
                message = self.engine.wait_for_ws(matcher, since=mark, timeout_ms=timeout_ms)
            except Exception:
                raise RuntimeError("could not wait for WebSocket message") from None
            if message is None:
                raise AssertionError("no matching WebSocket message arrived before timeout")

    @contextmanager
    def expect_request(
        self,
        request: str | Any,
        *,
        method: str | None = None,
        timeout_ms: int = 3_000,
        intent: str | None = None,
    ) -> Iterator[ExpectedRequest]:
        """The request this block causes, and its response.

        ``with ex.expect_request("/api/widgets", method="POST") as sent: ex.click(SAVE)``
        marks the network log before the block, runs it, then waits for the completed
        response that belongs to it (an earlier list or save cannot satisfy it). Read
        the outcome from ``sent.record`` after the block: ``sent.record.status``,
        ``sent.record.json_body()``, ``sent.record.mocked``. A request that was never
        sent, or was cut off before a response, fails the block rather than passing
        silently. ``request`` is a URL fragment or a ``RequestExpectation`` (method,
        origin, correlation id, GraphQL operation), which also fixes the method.
        A network log, when provided, must expose the same captured record
        after the mark. A mocked response retains its diagnostic flag.
        """
        from testence.oracle import RequestExpectation

        engine = self.engine
        require_capabilities(engine, "expect_request", Capability.NETWORK)
        verb: str | None
        predicate: Callable[[NetRecord], bool] | None
        accepted: NetRecord | None = None
        snapshot: NetRecord | None = None
        if isinstance(request, RequestExpectation):
            fragment, verb = request.path, request.method
            if method is not None and (
                not isinstance(method, str) or method.upper() != verb.upper()
            ):
                raise ValueError("method conflicts with RequestExpectation")
            matches = request._for_wait()

            def observed(entry: NetRecord) -> bool:
                nonlocal accepted, snapshot
                matched = matches(entry)
                if matched and entry.status is not None:
                    # Check the adapter's result without running user code again.
                    accepted, snapshot = entry, replace(entry)
                return matched

            predicate = observed
        else:
            fragment, verb, predicate = request, method, None
        validate_network_wait("expect_request", fragment, verb, timeout_ms)
        if isinstance(request, RequestExpectation):
            request._check_capture(engine)
        if verb is not None:
            verb = verb.upper()
        label = f"{verb + ' ' if verb else ''}{fragment}"
        holder = ExpectedRequest(label)
        with self.step(intent or f"the block sends {label}"):
            mark = engine.net_mark()
            if type(mark) is not int or mark < 0:
                raise NetworkCaptureError("invalid network capture position")
            yield holder
            record = engine.wait_for_response(
                fragment, method=verb, since=mark, timeout_ms=timeout_ms, predicate=predicate
            )
            if network_incomplete(engine, mark):
                raise NetworkCaptureError("incomplete network capture during request wait")
            log = getattr(engine, "network_log", None)
            if record is not None:
                if (
                    not isinstance(record, NetRecord)
                    or not isinstance(record.url, str)
                    or fragment not in record.url
                    or not isinstance(record.method, str)
                    or not record.method
                    or (verb is not None and record.method.upper() != verb)
                    or type(record.status) is not int
                    or not 100 <= record.status <= 599
                    or record.failure is not None
                    or (predicate is not None and (record is not accepted or record != snapshot))
                ):
                    raise NetworkCaptureError("adapter returned an invalid or unmatched response")
                if callable(log):
                    rows = log()
                    if not any(rows[i] is record for i in range(mark, len(rows))):
                        raise NetworkCaptureError("response outside the marked request window")
                holder.record = record
                return
            # Inspect the completed window without starting another driver wait.
            # A different GraphQL operation may use the very same URL and method.
            if callable(log):
                sent = any(
                    predicate(entry)
                    if predicate is not None
                    else (
                        fragment in entry.url and (not verb or entry.method.upper() == verb.upper())
                    )
                    for entry in log()[mark:]
                )
            elif predicate is not None:
                raise AssertionError(
                    f"no completed response matching {label}; request identity unknown"
                )
            else:
                sent = engine.wait_for_request(fragment, method=verb, since=mark, timeout_ms=1)
            if sent:
                raise AssertionError(
                    f"{label} was sent but no response arrived within {timeout_ms} ms "
                    "(aborted by the page, or slow): the server may have applied it, "
                    "ask an oracle"
                )
            raise AssertionError(
                f"the block sent no request matching {label} in the captured network log"
            )

    @contextmanager
    def expect_outcome(
        self,
        outcomes: dict[str, Target],
        *,
        expected: str | None = None,
        timeout_ms: int = 3_000,
        intent: str | None = None,
    ) -> Iterator[ExpectedOutcome]:
        """Send the action once, then observe one declared UI result within a deadline.

        Existing visible results and conflicting results fail explicitly. No result
        means unobserved, not evidence of silent rejection.
        """
        if not outcomes or not all(
            isinstance(k, str) and k and isinstance(v, Target) for k, v in outcomes.items()
        ):
            raise ValueError("outcomes must map non-empty names to Targets")
        if type(timeout_ms) is not int or timeout_ms <= 0:
            raise ValueError("timeout_ms must be a positive integer")
        if expected is not None and expected not in outcomes:
            raise ValueError("expected outcome must be declared")
        outcomes = dict(outcomes)
        holder = ExpectedOutcome()
        with self.step(intent or "observe the action's UI outcome"):
            check = getattr(self.engine, "preexisting_outcomes", None)
            existing = (check or self.engine.visible_outcomes)(outcomes)
            if existing:
                raise AssertionError(f"outcomes already visible before the action: {existing}")
            yield holder
            holder.name = self.engine.wait_for_outcome(outcomes, timeout_ms)
            self.writer.emit(
                "note", test=self.test_id, text="UI outcome observed", outcome=holder.name
            )
            if expected is not None and holder.name != expected:
                raise AssertionError(f"expected outcome {expected!r}, observed {holder.name!r}")

    def rewrite_response(
        self,
        pattern: str,
        transform: Callable[[Any], Any],
        *,
        method: str | None = None,
        intent: str | None = None,
    ) -> None:
        """Adapt a JSON response after the original browser request is sent once.

        Chromium/CDP only. Responses are mocked evidence, never proof of persistence.
        """
        rewrite = getattr(self.engine, "rewrite_response", None)
        if not callable(rewrite):
            raise UnsupportedCapability("rewrite_response", {"browser.response-rewrite"}, set())
        require_capabilities(self.engine, "rewrite_response", Capability.RESPONSE_REWRITE)
        with self.step(intent or f"adapt JSON responses for {pattern}"):
            rewrite(pattern, transform, method=method)

    def route(
        self,
        pattern: str,
        *,
        status: int = 200,
        json: Any = _UNSET,
        body: str | bytes | None = None,
        headers: dict[str, str] | None = None,
        content_type: str | None = None,
        abort: bool = False,
        intent: str | None = None,
    ) -> None:
        """Answer requests matching ``pattern`` (a URL glob such as ``**/api/widgets*``)
        from the test: a canned ``json`` or ``body`` with ``status``, or ``abort=True``
        to drop the connection.

        Recorded as a ``network.mocked`` event, and every response it produces is marked
        ``mocked``: it never reached the server, so ``save_and_verify_state`` refuses to
        take it for the mutation. Use it for the UI's behaviour on an error, an empty
        list or a slow answer; prove persistence against the real backend.
        """
        if abort and (json is not _UNSET or body is not None):
            raise ValueError("ex.route: abort has no response body")
        if json is not _UNSET and body is not None:
            raise ValueError("ex.route: give json or body, not both")
        payload: str | bytes | None = body
        kind = content_type
        if json is not _UNSET:
            import json as _json

            payload = _json.dumps(json)
            kind = kind or "application/json"
        outcome = "abort" if abort else str(status)
        with self.step(intent or f"answer {pattern} from the test ({outcome})"):
            require_capabilities(self.engine, "route", Capability.NETWORK_MOCK)
            self.writer.emit(
                "network.mocked",
                test=self.test_id,
                pattern=pattern,
                outcome=outcome,
                content_type=kind,
                size=len(payload) if payload is not None else 0,
            )
            self.engine.route(
                pattern,
                status=status,
                body=payload,
                headers=headers,
                content_type=kind,
                abort=abort,
            )

    def ws_gate(
        self,
        pattern: str | re.Pattern[str],
        *,
        protocol: str = "socket.io",
        drop: Callable[[Any], bool] | None = None,
        offline: bool = False,
        intent: str | None = None,
    ) -> WebSocketGate:
        """Gate the WebSockets matching ``pattern`` so this tab can miss server pushes.

        ``pattern`` is a URL glob (``**/socket.io/**``) or a compiled regex. Install it
        before the page connects: a gate applies only to sockets opened after it, and
        one installed over an open socket fails. The gate covers every page of the
        session. Client frames always pass; server frames pass until
        ``gate.go_offline()``. Offline, ``protocol="socket.io"`` holds back event
        packets and keeps pings, pongs and acknowledgements flowing, so the socket
        stays open and the tab goes stale; ``"raw"`` holds back every server frame;
        ``drop`` replaces the rule with a predicate over one frame.

        A held frame never reaches ``wait_for_ws``. Each change of state is a step and a
        ``websocket.gated`` event. What the UI shows while offline is its behaviour on
        stale data; the server's state still needs an independent read (ADR-0035).
        """
        gate_factory = getattr(self.engine, "ws_gate", None)
        if not callable(gate_factory):
            raise UnsupportedCapability(
                "ws_gate",
                {Capability.WEBSOCKET_MOCK.value},
                set(engine_capabilities(self.engine)) - {Capability.WEBSOCKET_MOCK.value},
            )
        label = pattern.pattern if isinstance(pattern, re.Pattern) else pattern
        state = "offline" if offline else "online"
        with self.step(intent or f"gate the WebSockets at {label} ({protocol}, {state})"):
            require_capabilities(self.engine, "ws_gate", Capability.WEBSOCKET_MOCK)
            engine_gate = gate_factory(pattern, protocol=protocol, drop=drop, offline=offline)
            gate = WebSocketGate(self, engine_gate)
            self.writer.emit(
                "websocket.gated",
                test=self.test_id,
                action="installed",
                browser_context=gate.browser_context,
                pattern=engine_gate.label,
                protocol=protocol,
                custom_drop=drop is not None,
                offline=offline,
            )
        self._ws_gates.append(gate)
        return gate

    def _finish_ws_gates(self) -> None:
        """Summarize every gate of this test in the ledger, once, at its end."""
        gates, self._ws_gates = self._ws_gates, []
        for gate in gates:
            self.writer.emit(
                "websocket.gated",
                test=self.test_id,
                action="summary",
                browser_context=gate.browser_context,
                **gate.engine_gate.summary(),
            )

    def note(self, text: str, **data: Any) -> None:
        self.writer.emit("note", test=self.test_id, text=text, **data)


class WebSocketGate:
    """The handle ``ex.ws_gate`` returns: switch the gate, read its counters.

    ``go_offline()`` and ``go_online()`` are recorded steps. Before switching, each
    makes one round trip to the browser, so frames already waiting are decided under
    the state they arrived in: the sync driver runs the gate only while the test is
    inside a browser call, and a frame the server pushed while the test was busy
    with its own HTTP client is still queued. If the expected frame count is known,
    call ``wait_for_dropped`` before going online. ``drain_ms`` adds a fixed delay.
    """

    def __init__(self, actions: Actions, engine_gate: Any) -> None:
        self._actions = actions
        self.engine_gate = engine_gate
        # A caller can switch back to another engine before toggling or finishing.
        self.browser_context = actions._context_id(actions.engine)

    @property
    def pattern(self) -> str:
        return str(self.engine_gate.label)

    @property
    def is_offline(self) -> bool:
        return bool(self.engine_gate.offline)

    @property
    def dropped(self) -> int:
        """Server frames held back so far."""
        return int(self.engine_gate.dropped)

    @property
    def delivered(self) -> int:
        """Server frames that reached the page so far."""
        return int(self.engine_gate.delivered)

    def wait_for_dropped(self, minimum: int = 1, *, timeout_ms: int = 3000) -> int:
        """Wait for held frames in this offline window before going online."""
        with self._actions.step(f"wait for at least {minimum} dropped WebSocket frames"):
            return int(self.engine_gate.wait_for_dropped(minimum, timeout_ms=timeout_ms))

    def go_offline(self, intent: str | None = None, *, drain_ms: int = 0) -> None:
        """Start holding back server frames; the socket stays open."""
        actions = self._actions
        with actions.step(intent or f"hold back server frames of {self.pattern}"):
            self.engine_gate.set_offline(True, drain_ms)
            actions.writer.emit(
                "websocket.gated",
                test=actions.test_id,
                action="offline",
                browser_context=self.browser_context,
                pattern=self.pattern,
                drain_ms=drain_ms,
            )

    def go_online(self, intent: str | None = None, *, drain_ms: int = 0) -> int:
        """Deliver server frames again; return how many were held back while offline.

        Held frames are gone, as for a tab that missed them: the page only gets what
        the server sends from now on.
        """
        actions = self._actions
        with actions.step(intent or f"deliver server frames of {self.pattern} again"):
            held = int(self.engine_gate.set_offline(False, drain_ms))
            actions.writer.emit(
                "websocket.gated",
                test=actions.test_id,
                action="online",
                browser_context=self.browser_context,
                pattern=self.pattern,
                dropped=held,
                drain_ms=drain_ms,
            )
        return held


class Clock:
    """``ex.clock``: the page's fake timers, each call a recorded step.

    Install before the page reads the time (before ``goto`` for a page that renders
    it on load). ``run_for`` advances time and fires every timer on the way,
    including ones those timers schedule — a countdown of ``setTimeout(tick, 1000)``
    reaches zero. ``fast_forward`` jumps, like a laptop lid closed and opened: each
    due timer fires at most once, so a chain started during the jump does not finish
    until real time catches up. ``pause_at`` stops time at a moment; ``set_fixed_time`` pins ``Date.now()``
    while timers keep running. Times are Playwright's: an ISO string, a
    ``datetime`` or epoch milliseconds; ticks are milliseconds or ``"mm:ss"``.
    """

    def __init__(self, actions: Actions) -> None:
        self._actions = actions

    def _run(self, intent: str, operation: str, *args: Any) -> None:
        actions = self._actions
        engine_type = type(actions.engine)
        op = _EngineOperation(
            producer=f"testence.dsl.steps.Clock.{operation.removeprefix('clock_')}",
            engine_type=f"{engine_type.__module__}.{engine_type.__qualname__}",
            method=operation,
            browser_context=actions._context_id(actions.engine),
        )
        if operation in {"clock_fast_forward", "clock_run_for"}:
            ticks = args[0]
            # Keep the original duration form. Never copy arbitrary arguments or dates.
            if (isinstance(ticks, int) and not isinstance(ticks, bool)) or (
                isinstance(ticks, str) and re.fullmatch(r"[0-9]{1,2}(?::[0-9]{2}){0,2}", ticks)
            ):
                op.ticks = ticks
        elif operation == "clock_install":
            op.preset = args[0] is not None
        with actions.step(intent, _operation=op):
            require_capabilities(actions.engine, operation, Capability.CLOCK)
            op.invoke(actions._engine_method(operation), *args)

    def install(self, time: Any = None, intent: str | None = None) -> None:
        shown = f" at {time!r}" if time is not None else ""
        self._run(intent or f"install the clock{shown}", "clock_install", time)

    def fast_forward(self, ticks: int | str, intent: str | None = None) -> None:
        self._run(intent or f"fast-forward the clock by {ticks!r}", "clock_fast_forward", ticks)

    def run_for(self, ticks: int | str, intent: str | None = None) -> None:
        self._run(intent or f"run the clock for {ticks!r}", "clock_run_for", ticks)

    def pause_at(self, time: Any, intent: str | None = None) -> None:
        self._run(intent or f"pause the clock at {time!r}", "clock_pause_at", time)

    def resume(self, intent: str | None = None) -> None:
        self._run(intent or "resume the clock", "clock_resume")

    def set_fixed_time(self, time: Any, intent: str | None = None) -> None:
        self._run(intent or f"fix the time at {time!r}", "clock_set_fixed_time", time)
