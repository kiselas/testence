"""API-oracle helpers: the FE/BE-divergence detector.

The single most valuable practice from manual agent-driven runs: after every UI save,
re-read the entity through the API and diff it against what the UI claims. It catches
both silent misclicks (panel closed without saving, looking like success) and the bug
class UI tests exist for — client logic diverging from server logic.
"""

from __future__ import annotations

import inspect
import json
import time
import urllib.parse
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from testence._evidence_json import decode_evidence
from testence.api import Response
from testence.engine import NetRecord
from testence.engine.network import capture_incomplete, capture_mark, network_since
from testence.evidence import EvidenceWriter

if TYPE_CHECKING:
    from testence.persistence import ReadGuard

_NEXT_UI_COMMIT = """() => new Promise(resolve => {
    requestAnimationFrame(() => requestAnimationFrame(() => resolve(true)));
})"""


def diff_views(ui_view: dict[str, Any], api_view: dict[str, Any]) -> list[dict[str, Any]]:
    """Compare only keys the UI claims to display; extra API fields are not drift."""
    for side, view in (("expected", ui_view), ("actual", api_view)):
        if not isinstance(view, Mapping):
            raise TypeError(
                f"{side} view must be a mapping, got {type(view).__name__}. "
                'Wrap lists as {"items": rows} on both sides.'
            )
    diffs: list[dict[str, Any]] = []
    for key, ui_value in ui_view.items():
        api_value = api_view.get(key, "<missing>")
        if key not in api_view or not _same(ui_value, api_value):
            diffs.append({"field": key, "ui": ui_value, "api": api_value})
    return diffs


def _same(ui: Any, api: Any) -> bool:
    """Equal as the product means it, at every depth.

    Surrounding whitespace in text is presentation. A boolean is not a number,
    although Python says ``True == 1``: a backend that starts answering ``1`` for
    ``true`` has changed its contract, and that is what an oracle is for.
    """
    if isinstance(ui, bool) or isinstance(api, bool):
        return type(ui) is type(api) and ui == api
    if isinstance(ui, str) and isinstance(api, str):
        return ui.strip() == api.strip()
    if isinstance(ui, dict) and isinstance(api, dict):
        return ui.keys() == api.keys() and all(_same(ui[key], api[key]) for key in ui)
    if isinstance(ui, (list, tuple)) and isinstance(api, (list, tuple)):
        return len(ui) == len(api) and all(_same(a, b) for a, b in zip(ui, api))
    return bool(ui == api)


def _field_diffs(expected: dict[str, Any], actual: Any) -> list[dict[str, Any]]:
    if not isinstance(actual, dict):
        return [{"field": "<body>", "ui": "an object", "api": type(actual).__name__}]
    return diff_views(expected, actual)


def _describe_diffs(diffs: list[dict[str, Any]]) -> str:
    def shown(value: Any) -> str:
        return "missing" if value == "<missing>" else repr(value)

    return "fields differ: " + "; ".join(
        f"{d['field']} expected {shown(d['ui'])}, the API has {shown(d['api'])}" for d in diffs
    )


class OracleFailed(AssertionError):
    def __init__(
        self,
        name: str,
        diffs: list[dict[str, Any]],
        detail: str | None = None,
        *,
        oracle_kind: str = "api",
    ) -> None:
        fields = ", ".join(d["field"] for d in diffs)
        suffix = f" ({detail})" if detail else ""
        super().__init__(
            f"oracle {name!r} ({oracle_kind}): expected and actual differ on {fields}{suffix}"
        )
        self.oracle_kind = oracle_kind
        self.diffs = diffs


class OracleInconclusive(AssertionError):
    """The authoritative source could not produce usable evidence."""


def _origin(url: str) -> tuple[str, str, int | None]:
    parsed = urllib.parse.urlsplit(url)
    scheme = parsed.scheme.lower()
    port = parsed.port or (443 if scheme == "https" else 80 if scheme == "http" else None)
    return scheme, (parsed.hostname or "").lower(), port


def _contains_scalar(value: Any, wanted: str) -> bool:
    if isinstance(value, dict):
        return any(_contains_scalar(item, wanted) for item in value.values())
    if isinstance(value, list):
        return any(_contains_scalar(item, wanted) for item in value)
    return str(value) == wanted


@dataclass(frozen=True)
class RequestExpectation:
    """Identity of the one mutation response that belongs to an action."""

    path: str
    method: str
    origin: str | None = None
    correlation_id: str | None = None
    graphql_operation: str | None = None
    predicate: Callable[[NetRecord], bool] | None = None

    def __post_init__(self) -> None:
        if not self.path.startswith("/"):
            raise ValueError("request expectation path must start with '/'")
        if urllib.parse.urlsplit(self.path).query or urllib.parse.urlsplit(self.path).fragment:
            raise ValueError("request expectation path cannot contain query or fragment")
        if not self.method or self.method.upper() == "GET":
            raise ValueError("request expectation must name a mutation method")
        if self.origin is not None:
            scheme, host, _port = _origin(self.origin)
            if scheme not in {"http", "https"} or not host:
                raise ValueError("request expectation origin must be absolute HTTP(S)")
        if self.correlation_id == "" or self.graphql_operation == "":
            raise ValueError("request correlation and GraphQL operation cannot be empty")

    def matches(self, record: NetRecord) -> bool:
        return self._match(record) is True

    def _match(self, record: NetRecord) -> bool | None:
        """None means the route matched but the mutation identity was ambiguous."""
        parsed = urllib.parse.urlsplit(record.url)
        if parsed.path != self.path or record.method.upper() != self.method.upper():
            return False
        if self.origin is not None and _origin(record.url) != _origin(self.origin):
            return False
        if self.graphql_operation is not None or self.correlation_id is not None:
            try:
                if not self._matches_identity(record, parsed.query):
                    return False
            except (ValueError, RecursionError):
                return None
        return bool(self.predicate(record)) if self.predicate is not None else True

    def _matches_identity(self, record: NetRecord, query: str) -> bool:
        body: Any = None
        if record.request_body:
            try:
                body = decode_evidence(record.request_body)
            except json.JSONDecodeError:
                # A non-JSON request can carry a plain text correlation id.
                body = record.request_body
        if self.graphql_operation is not None:
            if not isinstance(body, dict) or body.get("operationName") != self.graphql_operation:
                return False
        if self.correlation_id is None:
            return True
        if query and _contains_scalar(urllib.parse.parse_qs(query), self.correlation_id):
            return True
        if body is not None and _contains_scalar(body, self.correlation_id):
            return True
        if not record.response_body:
            return False
        try:
            response = decode_evidence(record.response_body)
        except json.JSONDecodeError:
            return False
        return response is not None and _contains_scalar(response, self.correlation_id)


_MISSING = object()


class _PredicateError(Exception):
    pass


def _at(document: Any, path: str) -> Any:
    if not path:
        return document
    if path.startswith("/"):
        parts = [part.replace("~1", "/").replace("~0", "~") for part in path[1:].split("/")]
    else:
        parts = path.split(".")
    current = document
    for part in parts:
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            return _MISSING
    return current


@dataclass(frozen=True)
class ExpectedState:
    """Predicate and bindings for a fresh authoritative product-state read."""

    description: str
    predicate: Callable[[Any], bool]
    entity_id: Any = None
    entity_path: str = "id"
    actor_role: str | None = None
    role_path: str = "role"
    correlation_id: str | None = None
    correlation_path: str = "correlation_id"
    minimum_revision: int | float | str | None = None
    revision_path: str = "revision"
    stability_ms: int = 0
    accepted_statuses: tuple[int, ...] = (200,)
    #: The state is that nothing is there: a 404 that is not an HTML page, or an
    #: empty JSON value, is the observation rather than an inconclusive read.
    empty_is_state: bool = False
    #: Set by ``fields``: the failure names each field that differs.
    expected_fields: dict[str, Any] | None = None

    @classmethod
    def fields(cls, description: str, expected: dict[str, Any], **bindings: Any) -> ExpectedState:
        """The stored entity holds these values (extra fields of the entity are fine).

        The common case needs no predicate: ``ExpectedState.fields("widget saved",
        {"name": name, "state": "saved"}, entity_id=widget_id)``. A mismatch names each
        field with what was expected and what the API holds, so a false green reads as
        "state: expected 'saved', the API says 'draft'" rather than a bare failure.
        """
        if not expected:
            raise ValueError("ExpectedState.fields needs at least one field")
        fields = deepcopy(expected)
        return cls(
            description,
            lambda actual: not _field_diffs(fields, actual),
            expected_fields=fields,
            **bindings,
        )

    @classmethod
    def absent(cls, description: str, **bindings: Any) -> ExpectedState:
        """The entity is gone: deleted, revoked, never created.

        "The UI says deleted, the row is still there" is a false green an ordinary
        read cannot prove wrong, because an empty answer used to be inconclusive. An
        unauthenticated read (401/403), an HTML page and a non-empty body still are.
        """
        return cls(description, _is_absent, empty_is_state=True, **bindings)

    def __post_init__(self) -> None:
        if not self.description.strip():
            raise ValueError("expected state needs a description")
        if not callable(self.predicate):
            raise TypeError("expected-state predicate must be callable")
        if self.stability_ms < 0:
            raise ValueError("stability_ms cannot be negative")
        if not self.accepted_statuses or any(
            not isinstance(status, int) or not 100 <= status <= 599
            for status in self.accepted_statuses
        ):
            raise ValueError("accepted_statuses must contain valid HTTP statuses")

    def evaluate(self, actual: Any) -> tuple[bool, str]:
        if self.empty_is_state and _is_absent(actual):
            # Nothing is there: an empty answer carries no id, role or correlation to
            # bind, and the read that returned it already names the entity. A body that
            # is still there is checked below, bindings first.
            return True, "matched"
        bindings = (
            (self.entity_id, self.entity_path, "entity"),
            (self.actor_role, self.role_path, "role"),
            (self.correlation_id, self.correlation_path, "correlation"),
        )
        for expected, path, label in bindings:
            if expected is None:
                continue
            observed = _at(actual, path)
            # Bindings are identities: preserve exact strings, and do not let
            # Python's True == 1 bind a different entity or correlation.
            if (
                observed is _MISSING
                or isinstance(observed, bool) != isinstance(expected, bool)
                or observed != expected
            ):
                return False, f"wrong {label} binding at {path!r}"
        if self.minimum_revision is not None:
            observed = _at(actual, self.revision_path)
            if observed is _MISSING:
                return False, f"missing revision at {self.revision_path!r}"
            if isinstance(observed, bool) or isinstance(self.minimum_revision, bool):
                fresh = type(observed) is type(self.minimum_revision) and (
                    observed == self.minimum_revision
                )
            elif isinstance(observed, (int, float)) and isinstance(
                self.minimum_revision, (int, float)
            ):
                fresh = observed >= self.minimum_revision
            else:
                fresh = observed == self.minimum_revision
            if not fresh:
                return False, f"stale revision at {self.revision_path!r}"
        try:
            matches = bool(self.predicate(actual))
        except Exception as exc:  # noqa: BLE001 - a broken predicate cannot prove state
            raise _PredicateError(
                f"expected-state predicate raised {exc.__class__.__name__}: {exc}"
            ) from exc
        if matches:
            return True, "matched"
        if self.expected_fields is not None:
            return False, _describe_diffs(_field_diffs(self.expected_fields, actual))
        return False, "expected predicate did not match"

    def public(self) -> dict[str, Any]:
        document: dict[str, Any] = {"description": self.description}
        for key in ("entity_id", "actor_role", "correlation_id", "minimum_revision"):
            value = getattr(self, key)
            if value is not None:
                document[key] = value
        if self.stability_ms:
            document["stability_ms"] = self.stability_ms
        if self.expected_fields is not None:
            document["fields"] = deepcopy(self.expected_fields)
        if self.empty_is_state:
            document["absent"] = True
        return document


@dataclass(frozen=True)
class OracleObservation:
    outcome: str
    reason: str
    actual: Any
    attempts: int
    elapsed_ms: float


def _is_absent(value: Any) -> bool:
    return value in (None, "", [], {})


def _authoritative_value(response: Any, expected: ExpectedState) -> tuple[Any, str | None]:
    if not isinstance(response, Response):
        return None, "authoritative read must return testence.api.Response"
    html = "text/html" in (response.header("content-type") or "").lower() or (
        response.body.lstrip().lower().startswith("<!doctype html")
    )
    if expected.empty_is_state and response.status == 404 and not html:
        return None, None  # the authoritative answer to "is it there?"
    if response.status not in expected.accepted_statuses:
        reason = f"authoritative read returned HTTP {response.status}"
        if response.status in (401, 403):
            # The oracle reads as the test's session: cookies and API headers. A
            # single-page app that keeps its token in browser storage sends neither.
            reason += (
                "; the read carries the test's cookies and API headers only — a token "
                "the app keeps in browser storage needs api_auth_from_storage (auth.md)"
            )
        return None, reason
    if html:
        return None, "authoritative read returned HTML"
    try:
        value = decode_evidence(response.body) if response.body else None
    except json.JSONDecodeError:
        value = None
    except (ValueError, RecursionError):
        return None, "authoritative read returned ambiguous or unsupported JSON"
    if expected.empty_is_state and value is None and response.body.strip():
        return None, "authoritative read returned non-JSON content"
    if value in (None, "", [], {}) and not expected.empty_is_state:
        return None, "authoritative read returned empty or non-JSON content"
    return value, None


def _check_observation_window(expected: ExpectedState, deadline_ms: int, poll_ms: int) -> None:
    """Refuse an observation that cannot be proved, before anything is mutated."""
    if deadline_ms < 0 or poll_ms <= 0:
        raise ValueError("deadline_ms must be non-negative and poll_ms must be positive")
    if expected.stability_ms and expected.stability_ms >= deadline_ms:
        raise ValueError(
            f"stability_ms={expected.stability_ms} must be shorter than "
            f"deadline_ms={deadline_ms}: a window the deadline cannot hold is never observed"
        )


def observe_expected_state(
    read: Callable[[], Response],
    expected: ExpectedState,
    *,
    deadline_ms: int = 3_000,
    poll_ms: int = 100,
    _guard: ReadGuard | None = None,
) -> OracleObservation:
    """Repeat safe reads until state matches for the required observation window.

    The reads are recorded as the first and the last call with the number of attempts:
    a three-second poll is one fact, and thirty identical calls would push the test's
    seeds out of the failure pack and bury the step tree in Allure.
    """
    from testence.api import polling

    with polling(_guard):
        guarded = (lambda: _guard.observe(read)) if _guard is not None else read
        return _observe_expected_state(guarded, expected, deadline_ms=deadline_ms, poll_ms=poll_ms)


def _observe_expected_state(
    read: Callable[[], Response],
    expected: ExpectedState,
    *,
    deadline_ms: int,
    poll_ms: int,
) -> OracleObservation:
    """Repeat safe reads until state matches for the required observation window.

    A positive window passes only when it is observed inside the deadline and at
    least one matching read falls strictly between its first and last read. Two reads
    at the edges of a window say nothing about the time the scheduler slept through.
    """
    _check_observation_window(expected, deadline_ms, poll_ms)
    started = time.monotonic()
    deadline = started + deadline_ms / 1_000
    stable_since: float | None = None
    stable_reads = 0
    attempts = 0
    actual: Any = None
    last_reason = "deadline elapsed before a usable observation"
    saw_valid = False
    last_was_valid = False
    while True:
        attempts += 1
        try:
            response = read()
            actual, invalid = _authoritative_value(response, expected)
        except Exception as exc:  # noqa: BLE001 - unavailable oracle is inconclusive
            invalid = f"authoritative read raised {exc.__class__.__name__}: {exc}"
        now = time.monotonic()
        if invalid is not None:
            last_reason = invalid
            stable_since = None
            stable_reads = 0
            last_was_valid = False
        else:
            try:
                matches, last_reason = expected.evaluate(actual)
            except _PredicateError as exc:
                last_reason = str(exc)
                stable_since = None
                stable_reads = 0
                last_was_valid = False
            else:
                saw_valid = True
                last_was_valid = True
                if matches:
                    if stable_since is None:
                        stable_since = now
                    stable_reads += 1
                    # A positive window has to be observed inside the deadline. A
                    # read the host scheduler delayed past it (a 1 ms sleep lasts
                    # ~15 ms on Windows Python 3.10 and 5 ms can exceed 20 ms on a
                    # macOS runner) must not complete a window the deadline cannot
                    # hold: that would be a pass nobody sampled for.
                    in_deadline = expected.stability_ms == 0 or now <= deadline
                    sampled = expected.stability_ms == 0 or stable_reads >= 3
                    if (
                        in_deadline
                        and sampled
                        and (now - stable_since) * 1_000 >= expected.stability_ms
                    ):
                        return OracleObservation(
                            "passed",
                            "matched expected state",
                            actual,
                            attempts,
                            (time.monotonic() - started) * 1_000,
                        )
                else:
                    stable_since = None
                    stable_reads = 0
        if now >= deadline:
            break
        time.sleep(min(poll_ms / 1_000, max(0.0, deadline - now)))
    if stable_since is not None:
        last_reason = f"state did not remain stable for {expected.stability_ms}ms"
        outcome = "inconclusive"
    else:
        outcome = "failed" if saw_valid and last_was_valid else "inconclusive"
    return OracleObservation(
        outcome, last_reason, actual, attempts, (time.monotonic() - started) * 1_000
    )


def _relative_source(source: Path) -> Path:
    try:
        resolved = source.resolve(strict=True)
    except (OSError, ValueError):
        # Generated code can name a non-existent file. Its unresolved suffix
        # tells us nothing about the real location of the working directory.
        return source.resolve().relative_to(Path.cwd().resolve())

    cwd = Path.cwd()
    # A fully resolved file already resolves every directory in its prefix.
    # Compare whole parts exactly, even on case-insensitive platforms. A
    # junction or another spelling of cwd still needs independent resolution.
    if resolved.parts[: len(cwd.parts)] != cwd.parts:
        cwd = cwd.resolve()
    return resolved.relative_to(cwd)


def _source_location(depth: int = 2) -> str:
    frame = inspect.currentframe()
    try:
        for _ in range(depth):
            frame = frame.f_back if frame is not None else None
        if frame is None:
            return "unknown"
        source = Path(frame.f_code.co_filename)
        try:
            source = _relative_source(source)
        except (OSError, ValueError):
            source = Path(source.name)
        return f"{source.as_posix()}:{frame.f_lineno}"
    finally:
        del frame


def _assertion_identity(assertion_id: str | None, claim_id: str | None) -> bool:
    if (assertion_id is None) != (claim_id is None):
        raise ValueError("assertion_id and claim_id must be supplied together")
    return assertion_id is not None


def _emit_assertion(
    writer: EvidenceWriter,
    test_id: str,
    *,
    assertion_id: str,
    claim_id: str,
    oracle_kind: str,
    expected: Any,
    actual: Any,
    diffs: list[dict[str, Any]],
    source: str,
    outcome: str | None = None,
    step: str | None = None,
    persistence: dict[str, Any] | None = None,
) -> None:
    writer.emit(
        "assertion",
        test=test_id,
        assertion_id=assertion_id,
        claim_id=claim_id,
        oracle_kind=oracle_kind,
        outcome=outcome or ("failed" if diffs else "passed"),
        expected=expected,
        actual=actual,
        diff=diffs or None,
        source=source,
        **({"step": step} if step else {}),
        **({"persistence": persistence} if persistence is not None else {}),
    )


def _emit_observation(
    writer: EvidenceWriter,
    test_id: str,
    name: str,
    expected: ExpectedState,
    observation: OracleObservation,
    *,
    assertion_id: str | None,
    claim_id: str | None,
    source: str,
    operation: dict[str, Any] | None = None,
    guard: ReadGuard | None = None,
) -> None:
    detail = {
        "outcome": observation.outcome,
        "reason": observation.reason,
        "attempts": observation.attempts,
        "elapsed_ms": round(observation.elapsed_ms, 1),
    }
    writer.emit(
        "oracle",
        test=test_id,
        name=name,
        ok=observation.outcome == "passed",
        oracle_kind="api",
        expected=expected.public(),
        actual=observation.actual,
        observation=detail,
        operation=operation,
        **({"persistence": guard.evidence()} if guard else {}),
    )
    if _assertion_identity(assertion_id, claim_id):
        diffs = (
            []
            if observation.outcome == "passed"
            else [
                {
                    "field": "expected_state",
                    "expected": expected.description,
                    "actual": observation.reason,
                }
            ]
        )
        _emit_assertion(
            writer,
            test_id,
            assertion_id=str(assertion_id),
            claim_id=str(claim_id),
            oracle_kind="api",
            expected=expected.public(),
            actual=observation.actual,
            diffs=diffs,
            source=source,
            outcome=observation.outcome,
            persistence=guard.evidence() if guard else None,
        )


def _raise_observation(name: str, observation: OracleObservation) -> None:
    if observation.outcome == "passed":
        return
    if observation.outcome == "inconclusive":
        raise OracleInconclusive(f"oracle {name!r} was inconclusive: {observation.reason}")
    raise OracleFailed(
        name,
        [{"field": "expected_state", "expected": "matched", "api": observation.reason}],
        observation.reason,
    )


def verify_expected_state(
    writer: EvidenceWriter,
    test_id: str,
    name: str,
    read: Callable[[], Response],
    expected: ExpectedState,
    *,
    deadline_ms: int = 3_000,
    poll_ms: int = 100,
    assertion_id: str | None = None,
    claim_id: str | None = None,
    source: str | None = None,
    _guard: ReadGuard | None = None,
) -> OracleObservation:
    """Prove an expected predicate with fresh reads and optional stability window."""
    assertion_source = (source or _source_location()) if assertion_id is not None else ""
    observation = observe_expected_state(
        read,
        expected,
        deadline_ms=deadline_ms,
        poll_ms=poll_ms,
        _guard=_guard,
    )
    _emit_observation(
        writer,
        test_id,
        name,
        expected,
        observation,
        assertion_id=assertion_id,
        claim_id=claim_id,
        source=assertion_source,
        guard=_guard,
    )
    _raise_observation(name, observation)
    return observation


def _creation_value(response: NetRecord) -> Any:
    """One unambiguous response must bind both the read and its expectation."""
    try:
        return decode_evidence(response.response_body) if response.response_body else None
    except (ValueError, RecursionError):
        return None


def save_and_verify_state(
    actions: Any,
    save_target: Any,
    *,
    name: str,
    request: RequestExpectation,
    read: Callable[[], Response] | Callable[[Any], Response],
    expected: ExpectedState | Callable[[Any], ExpectedState],
    request_timeout_ms: int = 3_000,
    deadline_ms: int = 3_000,
    poll_ms: int = 100,
    assertion_id: str | None = None,
    claim_id: str | None = None,
) -> OracleObservation:
    """Perform one mutation, bind its response, then prove stable persisted state.

    ``read`` and ``expected`` may take one argument, the JSON body of the mutation's
    response, to bind the proof to the entity this save created:
    ``read=lambda created: api.get_fresh(f"/api/widgets/{created['id']}")`` and
    ``expected=lambda created: ExpectedState.fields(..., entity_id=created["id"])``.
    An id chosen before the click can only name an entity that already existed.
    """
    bound_assertion = _assertion_identity(assertion_id, claim_id)
    assertion_source = _source_location() if bound_assertion else ""
    # A misconfigured window must fail before the mutation, not after it was sent.
    if isinstance(expected, ExpectedState):
        _check_observation_window(expected, deadline_ms, poll_ms)
    state = (
        expected
        if isinstance(expected, ExpectedState)
        else ExpectedState(
            f"{name}: bound to the response of {request.method.upper()} {request.path}",
            _never,
        )
    )

    # Keep custom matches() overrides as a filter, including for the log scan.
    def classify(record: NetRecord) -> bool | None:
        result = request._match(record)
        if result and type(request).matches is not RequestExpectation.matches:
            return request.matches(record)
        return result

    mark = actions.engine.net_mark()
    capture = capture_mark(actions.engine)
    actions.click(save_target, intent=f"save {name}")
    tracker = getattr(actions, "_persistence", None)
    # Reviewed clicks already retain their own original records. For an
    # unbound helper, also allow requests appended after the click returns.
    if tracker is not None and assertion_id not in tracker.rules:
        tracker = None
    issued = [] if tracker is not None else network_since(actions.engine, mark)
    response = actions.engine.wait_for_response(
        request.path,
        method=request.method,
        since=mark,
        timeout_ms=request_timeout_ms,
        # Stop waiting on an ambiguous candidate too. The full log below
        # distinguishes unreliable evidence from a missing or duplicate save.
        predicate=lambda record: classify(record) is not False,
    )
    records = []
    ambiguous = 0
    tail = network_since(actions.engine, mark)
    for record in tail:
        match = classify(record)
        if match is None:
            ambiguous += 1
        elif match:
            records.append(record)
    operation = {
        "path": request.path,
        "method": request.method.upper(),
        "correlation_id": request.correlation_id,
        "graphql_operation": request.graphql_operation,
        "matching_requests": len(records),
        "status": response.status if response is not None else None,
    }
    incomplete = capture_incomplete(actions.engine, capture)
    if incomplete:
        operation["incomplete_capture"] = True
    if ambiguous:
        operation["ambiguous_requests"] = ambiguous
    guard = None
    if len(records) > 1:
        observation = OracleObservation(
            "failed", "mutation was sent more than once", operation, 0, 0.0
        )
    elif any(getattr(record, "mocked", False) for record in records):
        operation["mocked"] = True
        observation = OracleObservation(
            "failed",
            "matching mutation was answered by ex.route or native Playwright; "
            "a mocked response cannot prove persistence",
            operation,
            0,
            0.0,
        )
    # A recorded HTTP error still disproves the save, even with other records lost.
    elif incomplete and (
        response is None or type(response.status) is not int or 200 <= response.status < 300
    ):
        observation = OracleObservation(
            "inconclusive", "incomplete network capture during mutation", operation, 0, 0.0
        )
    elif ambiguous:
        observation = OracleObservation(
            "inconclusive", "ambiguous JSON in mutation identity", operation, 0, 0.0
        )
    elif response is None:
        if records:
            observation = OracleObservation(
                "inconclusive",
                "matching mutation produced no completed response",
                operation,
                0,
                0.0,
            )
        else:
            observation = OracleObservation(
                "failed", "matching mutation was not sent", operation, 0, 0.0
            )
    elif (
        not records
        or records[0] is not response
        or len(tail) < len(issued)
        or any(tail[i] is not original for i, original in enumerate(issued))
    ):
        observation = OracleObservation(
            "inconclusive", "mutation response does not match the capture log", operation, 0, 0.0
        )
    elif (
        type(response.status) is not int
        or response.failure is not None
        or response.mocked is not False
    ):
        observation = OracleObservation(
            "inconclusive", "matching mutation response was incomplete", operation, 0, 0.0
        )
    elif not 200 <= response.status < 300:
        observation = OracleObservation(
            "failed", f"matching mutation returned HTTP {response.status}", operation, 0, 0.0
        )
    elif (created := _creation_value(response)) in (None, "", [], {}):
        observation = OracleObservation(
            "inconclusive",
            "matching mutation returned empty, ambiguous or non-JSON content",
            operation,
            0,
            0.0,
        )
    elif (
        tracker is not None
        and (
            guard := tracker.begin(
                assertion_id, actions.engine, actions.writer, actions.test_id, confirmed=response
            )
        )
        and guard.error
    ):
        observation = OracleObservation("inconclusive", guard.error, operation, 0, 0.0)
    else:
        bound_read: Callable[[], Response] = (
            (lambda: read(created))  # type: ignore[call-arg]
            if _takes_one_argument(read)
            else read  # type: ignore[assignment]
        )
        if not isinstance(expected, ExpectedState):
            state = expected(created)
            if not isinstance(state, ExpectedState):
                raise TypeError("expected(created) must return an ExpectedState")
            _check_observation_window(state, deadline_ms, poll_ms)
        observation = observe_expected_state(
            bound_read,
            state,
            deadline_ms=deadline_ms,
            poll_ms=poll_ms,
            _guard=guard,
        )
    if tracker is not None and guard is None:
        # Keep the refused link on the assertion without emitting a write.
        from testence.persistence import ReadGuard

        guard = ReadGuard(tracker.base + tracker.rules[assertion_id].read, "", observation.reason)
    _emit_observation(
        actions.writer,
        actions.test_id,
        name,
        state,
        observation,
        assertion_id=assertion_id,
        claim_id=claim_id,
        source=assertion_source,
        operation=operation,
        guard=guard,
    )
    _raise_observation(name, observation)
    return observation


def _never(_value: Any) -> bool:
    return False


def _takes_one_argument(function: Callable[..., Any]) -> bool:
    """Whether ``read`` wants the mutation's response body (``lambda created: ...``)."""
    try:
        parameters = inspect.signature(function).parameters.values()
    except (TypeError, ValueError):
        return False
    required = [
        parameter
        for parameter in parameters
        if parameter.default is inspect.Parameter.empty
        and parameter.kind in (parameter.POSITIONAL_ONLY, parameter.POSITIONAL_OR_KEYWORD)
    ]
    return len(required) == 1


def save_and_verify(
    actions: Any,
    save_target: Any,
    *,
    name: str,
    ui_view: Callable[[], dict[str, Any]],
    api_view: Callable[[], dict[str, Any]],
    expect_request: str | None = None,
    settle_ms: int = 3_000,
    assertion_id: str | None = None,
    claim_id: str | None = None,
    oracle_kind: str = "api",
) -> list[dict[str, Any]]:
    """Click save, then prove the save actually happened and agrees with the UI.

    This is the practice that produced every finding of the manual agent-driven
    runs, turned into one call. It guards two different failures at once:

    - **The click that did nothing.** A panel can close without saving and look
      exactly like success. Re-reading the entity through the API is the only way
      to tell those apart.
    - **Front end and back end disagreeing.** Client-side logic is a copy of
      server-side logic, and copies drift silently. Comparing the two views after
      each save is what makes a UI test worth more than an API test.

    ``expect_request`` additionally scopes a completed response to this click,
    which distinguishes "the server rejected it" from "the front end never
    asked" without waiting for global network quiet. ``settle_ms`` is the response
    budget in that path and the legacy network-idle budget only when no request
    signal is declared. Returns the diff (empty when consistent); raises
    :class:`OracleFailed` on divergence, so a test does not have to remember to
    assert.
    """
    bound_assertion = _assertion_identity(assertion_id, claim_id)
    assertion_source = _source_location() if bound_assertion else ""
    mark = actions.engine.net_mark() if expect_request else 0
    actions.click(save_target, intent=f"save {name}")
    if expect_request:
        # A completed mutation response is the outcome boundary. Waiting for
        # networkidle afterwards adds a mandatory 500 ms even on a quiet page and
        # burns the entire budget on polling/streaming SPAs. Scope the response to
        # this click so an earlier list/save request cannot satisfy it.
        response = actions.engine.wait_for_response(
            expect_request,
            since=mark,
            timeout_ms=settle_ms,
        )
        request_seen = response is not None or actions.engine.wait_for_request(
            expect_request, since=mark, timeout_ms=1
        )
        if not request_seen:
            raise AssertionError(
                f"saving {name} sent no request matching {expect_request!r} — "
                "the UI accepted the click but nothing reached the server"
            )
        if response is not None and getattr(response, "mocked", False):
            raise AssertionError(
                f"saving {name}: the response matching {expect_request!r} came from "
                "ex.route, not the server, so it proves nothing about persistence"
            )
        # A response callback updates React state in a microtask; two animation
        # frames let that local commit render without waiting for unrelated global
        # traffic. Older/custom engines can omit this optional optimization.
        if hasattr(actions.engine, "wait_for_predicate_js"):
            actions.engine.wait_for_predicate_js(
                _NEXT_UI_COMMIT,
                timeout_ms=max(1, min(settle_ms, 250)),
            )
    else:
        # Compatibility path for applications with no declared mutation signal.
        # Prefer expect_request: networkidle is intentionally only a fallback.
        actions.settle(settle_ms)

    observed_ui = ui_view()
    observed_api = api_view()
    diffs = diff_views(observed_ui, observed_api)
    actions.writer.emit(
        "oracle",
        test=actions.test_id,
        name=name,
        ok=not diffs,
        oracle_kind=oracle_kind,
        diff=diffs or None,
        ui=observed_ui,
        api=observed_api,
    )
    if bound_assertion:
        _emit_assertion(
            actions.writer,
            actions.test_id,
            assertion_id=str(assertion_id),
            claim_id=str(claim_id),
            oracle_kind=oracle_kind,
            expected=observed_ui,
            actual=observed_api,
            diffs=diffs,
            source=assertion_source,
        )
    if diffs:
        raise OracleFailed(name, diffs, oracle_kind=oracle_kind)
    return diffs


def verify(
    writer: EvidenceWriter,
    test_id: str,
    name: str,
    ui_view: dict[str, Any],
    api_view: dict[str, Any],
    *,
    assertion_id: str | None = None,
    claim_id: str | None = None,
    oracle_kind: str = "api",
    source: str | None = None,
) -> None:
    """Emit an oracle event; raise OracleFailed on divergence."""
    failure = _record_comparison(
        writer,
        test_id,
        name,
        ui_view,
        api_view,
        assertion_id=assertion_id,
        claim_id=claim_id,
        oracle_kind=oracle_kind,
        source=source,
    )
    if failure is not None:
        raise failure


def _record_comparison(
    writer: EvidenceWriter,
    test_id: str,
    name: str,
    ui_view: dict[str, Any],
    api_view: dict[str, Any],
    *,
    assertion_id: str | None,
    claim_id: str | None,
    oracle_kind: str,
    source: str | None,
) -> OracleFailed | None:
    """Return only a completed mismatch. Comparison and writer errors propagate."""
    bound_assertion = _assertion_identity(assertion_id, claim_id)
    diffs = diff_views(ui_view, api_view)
    writer.emit(
        "oracle", test=test_id, name=name, oracle_kind=oracle_kind, ok=not diffs, diff=diffs or None
    )
    if bound_assertion:
        _emit_assertion(
            writer,
            test_id,
            assertion_id=str(assertion_id),
            claim_id=str(claim_id),
            oracle_kind=oracle_kind,
            expected=ui_view,
            actual=api_view,
            diffs=diffs,
            source=source or _source_location(depth=3),
        )
    return OracleFailed(name, diffs, oracle_kind=oracle_kind) if diffs else None
