"""Engine facade: the only boundary the rest of the framework talks through.

ADR-0001: the browser-driving library is an implementation detail. Nothing outside
``testence.engine`` may import it or accept/return its types. This keeps the door open
for a CDP-native executor (the Stagehand-v3 route) as a future optimization instead
of a rewrite, and lets tests of upper layers use a fake engine.

Kept intentionally small: an entry is added only when a DSL primitive needs it.
CDP-specific abilities must be modeled as optional capabilities, not core methods.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, ContextManager, Literal, Protocol, runtime_checkable

from testence._network_json import network_json

from ._fingerprint import FingerprintFailure
from .ws_match import WsMatch

#: How a Target may address an element. Order reflects preference: semantics first,
#: raw CSS last (heal-diffs and intent caching key off semantic addressing).
TARGET_KINDS = ("role", "label", "text", "testid", "placeholder", "css")


@dataclass(frozen=True)
class Target:
    """Semantic element address. ``kind`` ∈ TARGET_KINDS.

    ``name`` refines role targets (ARIA accessible name); ``nth`` disambiguates
    legitimate repeats. A Target is data, not behavior — engines interpret it.

    ``exact`` controls string matching, and the default is deliberate: identity
    attributes (label, placeholder, role name) match **exactly**, while ``text``
    targets match as a substring. Loose matching on an identifier is a silent
    hazard — a renamed "name" field still matches "full name", so a test keeps
    passing against an element it was never meant to address. Exact matching turns
    that into a visible failure with a heal proposal. Pass ``exact=False``
    explicitly where a label genuinely carries a dynamic part.
    """

    kind: str
    value: str
    name: str | None = None
    nth: int | None = None
    exact: bool | None = None
    within: Target | None = None

    def __post_init__(self) -> None:
        if self.kind not in TARGET_KINDS:
            raise ValueError(f"unknown target kind: {self.kind!r}")
        if self.within is not None and not isinstance(self.within, Target):
            raise TypeError("within must be a Target")

    def matches_exactly(self) -> bool:
        if self.exact is not None:
            return self.exact
        return self.kind != "text"

    def describe(self) -> str:
        result = f"{self.kind}={self.value!r}"
        # An empty accessible name filters by name before nth. None omits the filter.
        if self.name is not None:
            result += f" name={self.name!r}"
        if self.nth is not None:
            result += f" nth={self.nth}"
        if not self.matches_exactly():
            result += " substring"
        if self.within is not None:
            result += f" within=({self.within.describe()})"
        return result


class FingerprintIssue(FingerprintFailure):
    """An empty diagnostic carrying a reason for this call only.

    Existing engine clients still see an empty mapping. Never carry the
    exception or rejected page data into the ledger or fingerprint store.
    """

    def __init__(self, reason: Literal["timeout", "read-error", "invalid"]) -> None:
        super().__init__(invalid=reason == "invalid")
        self.reason = reason


class SplitRow(list[str | None]):
    """Last failing sample when every field matched, but never all at once."""

    __slots__ = ()


@dataclass(frozen=True)
class RowCheck:
    assertion_id: str
    claim_id: str
    method: str
    target: Target
    expected: str | None


@dataclass(frozen=True)
class Box:
    """Where an element is drawn, in CSS pixels of the page's viewport.

    ``ex.box`` and ``ex.boxes`` return it; the coordinates are the ones a pointer
    uses, so a box read from an element inside a frame is already in page terms.
    """

    x: float
    y: float
    width: float
    height: float

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def bottom(self) -> float:
        return self.y + self.height

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.width / 2, self.y + self.height / 2)

    @classmethod
    def of(cls, value: dict[str, Any]) -> Box:
        return cls(
            x=float(value["x"]),
            y=float(value["y"]),
            width=float(value["width"]),
            height=float(value["height"]),
        )


class NetworkCaptureError(RuntimeError):
    """Missing records prevent a reliable conclusion about a network window."""


def network_incomplete(engine: Any, since: int) -> bool:
    """Optional for old engines. A body-only omission is not a missing request."""
    check = getattr(engine, "network_incomplete_since", None)
    return callable(check) and check(since) is not False


@dataclass
class NetRecord:
    """One captured request/response pair (API traffic only, by prefix filter)."""

    method: str
    url: str
    status: int | None
    started_ms: float
    duration_ms: float | None
    request_body: str | None = None
    response_body: str | None = None
    #: Set when the browser never received a response — most often because the
    #: application aborted the request itself (a component unmounting cancels its
    #: in-flight fetch). The server may well have applied the change: a record with
    #: a ``failure`` and no ``status`` means "sent, outcome unobservable here", and
    #: a case must then synchronize on the request or on an API oracle instead.
    #: Without this field such a record simply stayed at ``status=None`` forever and
    #: every ``wait_for_response`` on it burned its whole budget in silence.
    failure: str | None = None
    #: The test answered this request itself (``ex.route``); the server never saw it.
    #: An oracle bound to a mutation must not take such a response for the mutation.
    mocked: bool = False

    def json_body(self) -> Any:
        """Parsed response body, or ``None`` when absent, invalid or ambiguous.

        With body capture enabled, an admitted mutation or error response
        within the size limits can carry the created entity's id. Use it for
        correlation. A response alone does not establish persistence.
        """
        return network_json(self.response_body)


def dump_net(records: list[NetRecord]) -> str:
    """Serialize captured traffic as JSONL for an evidence pack.

    Lives here, next to NetRecord, because it touches only our own types — putting
    it in the Playwright module made the triage layer import from the engine
    implementation, which is exactly what ADR-0001 forbids.
    """
    import json

    lines = []
    for record in records:
        doc: dict[str, Any] = {
            "method": record.method,
            "url": record.url,
            "status": record.status,
            "ms": round(record.duration_ms, 1) if record.duration_ms is not None else None,
        }
        if record.failure:
            doc["failure"] = record.failure
        if record.mocked:
            doc["mocked"] = True
        if record.request_body:
            doc["req"] = record.request_body
        if record.response_body:
            doc["resp"] = record.response_body
        lines.append(json.dumps(doc, ensure_ascii=False))
    return "\n".join(lines)


@runtime_checkable
class Engine(Protocol):
    """Synchronous driving surface. Implementations own waiting semantics:
    every action must wait for actionability internally — DSL code never sleeps."""

    # -- lifecycle -------------------------------------------------------
    def start(self) -> None: ...
    def stop(self, *, keep_browser: bool = False) -> None: ...
    def reset_session(self) -> None:
        """Replace owned per-test state while retaining an owned browser process.

        Engines attached to a foreign session may clear observation buffers but
        must not close or replace the launcher's context.
        """
        ...

    def capabilities(self) -> frozenset[str]: ...

    # -- navigation / actions -------------------------------------------
    def goto(self, url: str) -> None: ...
    def navigate(self, url: str, *, hard: bool = False) -> bool:
        """Reach an in-app route, client-side when possible; True if it was.

        A full document load re-boots the whole application (seconds); the app's
        own router does the same navigation in tens of milliseconds. Since a suite
        navigates constantly, this is the difference between a slow suite and a
        fast one. ``hard=True`` forces a real reload — required when the case's
        subject is first-load behaviour, since client-side routing preserves the
        component state of an already-mounted route.
        """
        ...

    def open(self, url: str) -> str:
        """Open a route: client-side when the application is mounted on this origin,
        otherwise a document load; returns ``"navigate"`` or ``"goto"``."""
        ...

    def click(self, target: Target, *, fast: bool = False) -> None:
        """Click the target. ``fast=True`` skips the actionability checks.

        The checks (visible, enabled, stable, receives-events) cost ~83 ms per
        click and are what turn "an overlay ate the click" into a readable
        timeout. Skip them only where a preceding wait already proved the element
        is present and hittable.
        """
        ...

    def fill(self, target: Target, value: str, *, fast: bool = False) -> None:
        """Fill a form control and dispatch its normal input event.

        ``fast=True`` bypasses actionability checks, like fast click. Keep the
        checked default unless a preceding readiness assertion already proved the
        control visible and editable.
        """
        ...

    def select(self, target: Target, value: str) -> None: ...
    def select_label(self, target: Target, label: str) -> None: ...
    def hover(self, target: Target) -> None: ...
    def drag(self, source: Target, destination: Target) -> None: ...
    def set_checked(self, target: Target, checked: bool) -> None: ...
    def click_with(
        self,
        target: Target,
        *,
        button: str = "left",
        click_count: int = 1,
        modifiers: tuple[str, ...] = (),
    ) -> None:
        """A click with another button, more presses or held modifier keys."""
        ...

    def drag_by(self, target: Target, dx: float, dy: float, *, steps: int = 8) -> None:
        """Press in the middle of ``target``, move by ``dx``/``dy`` and release."""
        ...

    def html5_drag(
        self, source: Target, destination: Target, *, handle: Target | None = None
    ) -> None:
        """Dispatch the HTML5 drag-and-drop events from ``source`` onto ``destination``."""
        ...

    def type_text(self, target: Target, text: str, *, delay_ms: int = 0) -> None: ...
    def set_viewport(self, width: int, height: int) -> None: ...
    def viewport_size(self) -> dict[str, int]: ...
    def reload(self) -> None: ...
    def new_page(self, url: str | None = None) -> None:
        """Open a tab in the same context, make it current and open ``url`` in it."""
        ...

    def press(self, key: str) -> None: ...
    def page_count(self) -> int: ...
    def switch_page_matching(self, url_contains: str, timeout_ms: int | None = None) -> None: ...
    def close_page(self) -> None: ...
    def route(
        self,
        pattern: str,
        *,
        status: int = 200,
        body: str | bytes | None = None,
        headers: dict[str, str] | None = None,
        content_type: str | None = None,
        abort: bool = False,
    ) -> None:
        """Answer requests matching the glob ``pattern`` from the test, not the server.

        Every matching response is marked ``NetRecord.mocked``. ``abort`` fails the
        request instead, as a dropped connection does.
        """
        ...

    def clock_install(self, moment: Any = None) -> None: ...
    def clock_fast_forward(self, ticks: int | str) -> None: ...
    def clock_run_for(self, ticks: int | str) -> None: ...
    def clock_pause_at(self, moment: Any) -> None: ...
    def clock_resume(self) -> None: ...
    def clock_set_fixed_time(self, moment: Any) -> None: ...
    def focus(self, target: Target) -> None: ...
    def scroll_into_view(self, target: Target) -> None: ...
    def upload(self, target: Target, paths: list[str]) -> None: ...
    def click_and_download(self, target: Target, path: str) -> str: ...
    def click_and_popup(self, target: Target) -> None: ...
    def switch_page(self, index: int) -> None: ...
    def click_with_dialog(
        self, target: Target, *, accept: bool = True, prompt: str | None = None
    ) -> str: ...
    def frame(self, target: Target) -> ContextManager[None]:
        """Scope locator actions, JavaScript evaluation, and predicate waits to an iframe."""
        ...

    # -- session ------------------------------------------------------------
    def cookies(self) -> list[dict[str, Any]]: ...
    def add_cookies(self, cookies: list[dict[str, Any]]) -> None: ...
    def set_extra_http_headers(self, headers: dict[str, str]) -> None: ...
    def set_storage_item(self, key: str, value: str, *, session: bool = False) -> None: ...
    def storage_snapshot(self) -> dict[str, str]: ...
    def storage_item(self, key: str, *, session: bool = False) -> str | None: ...
    def storage_keys(self, *, session: bool = False) -> list[str]: ...

    # -- observation ------------------------------------------------------
    def expect_text(
        self, target: Target, text: str, timeout_ms: int | None = None, *, exact: bool = True
    ) -> None:
        """Wait until the target reads `text`. Exact by default — substring
        matching on a value is a silent hazard (see the note in `Target`)."""
        ...

    def expect_visible(self, target: Target, timeout_ms: int | None = None) -> None:
        """Raise AssertionError for unmet visibility; other errors mean unavailable evidence."""
        ...

    # State assertions raise AssertionError when the state never holds; any other
    # error means the evidence was unavailable (see expect_visible).
    def expect_hidden(self, target: Target, timeout_ms: int | None = None) -> None: ...
    def expect_settled(self, target: Target, timeout_ms: int | None = None) -> None:
        """Wait until the target's box is the same two animation frames running and lies
        wholly inside the viewport; AssertionError when it never does."""
        ...

    def expect_value(self, target: Target, value: str, timeout_ms: int | None = None) -> None: ...
    def expect_count(self, target: Target, count: int, timeout_ms: int | None = None) -> None: ...
    def expect_enabled(
        self, target: Target, enabled: bool = True, timeout_ms: int | None = None
    ) -> None: ...
    def expect_checked(
        self, target: Target, checked: bool = True, timeout_ms: int | None = None
    ) -> None: ...
    def expect_attribute(
        self, target: Target, name: str, value: str, timeout_ms: int | None = None
    ) -> None: ...
    def expect_url(
        self,
        *,
        contains: str | None = None,
        equals: str | None = None,
        timeout_ms: int | None = None,
    ) -> None: ...
    def wait_while_visible(self, target: Target, timeout_ms: int | None = None) -> None: ...
    def wait_for_url_contains(self, fragment: str, timeout_ms: int | None = None) -> None: ...
    def wait_until_rendered(self, timeout_ms: int = 2_000) -> bool: ...
    def settle(self, timeout_ms: int = 1_500) -> bool:
        """Best-effort wait for in-flight requests to finish.

        Used before capturing evidence: an application that is still fetching its
        data yields a half-built snapshot, and a half-built snapshot sends a triage
        agent hunting for an element that simply had not arrived yet. Returns
        whether the page went quiet; never raises.
        """
        ...

    def count(self, target: Target) -> int: ...
    def wait_for_count(
        self, target: Target, minimum: int = 1, timeout_ms: int | None = None
    ) -> int:
        """Wait until at least ``minimum`` elements match, then return the count.

        Visibility of one element is not the same as a loaded collection: a data
        grid renders its frame, then remounts its rows when the response lands, so
        a read taken between those moments sees an empty table. This waits for the
        collection instead of for a container, without sleeping.
        """
        ...

    def wait_for_content(
        self, target: Target, minimum: int = 1, timeout_ms: int | None = None
    ) -> int:
        """Wait until at least ``minimum`` matching elements carry actual text.

        The strictest of the three collection waits, and usually the right one. A
        data grid renders skeleton rows first: the elements exist, are visible, and
        are empty. Waiting on their presence hands the test placeholders, so a real
        readiness check waits for content.
        """
        ...

    def read_text(self, target: Target) -> str: ...
    def is_visible(self, target: Target) -> bool: ...
    def read_attribute(self, target: Target, name: str) -> str | None: ...
    def bounding_box(self, target: Target) -> dict[str, float]:
        """The box of the one element ``target`` matches, once it is visible."""
        ...

    def bounding_boxes(self, target: Target) -> list[dict[str, float]]:
        """The boxes of every element ``target`` matches now, invisible ones omitted."""
        ...

    def evaluate(self, function: str, arg: Any = None) -> Any:
        """Call a JavaScript function in the active page or frame with one argument."""
        ...

    def evaluate_on(self, target: Target, function: str, arg: Any = None) -> Any:
        """Call ``function(element, arg)`` on the one element ``target`` matches."""
        ...

    def input_value(self, target: Target) -> str:
        """Read one field, including an empty value; duplicate matches must fail."""
        ...

    def visible_outcomes(self, outcomes: dict[str, Target]) -> list[str]: ...
    def wait_for_outcome(self, outcomes: dict[str, Target], timeout_ms: int) -> str: ...

    def read_all_texts(self, target: Target) -> list[str]:
        """Texts of every element matching the target.

        Exists so ActionMaps can read collections (table rows, list items) through
        semantic addressing instead of raw DOM queries: ARIA roles are largely
        *implicit* (a <th> is a rowheader without saying so), so
        querySelectorAll('[role=...]') finds nothing while the accessibility tree
        clearly shows the element.
        """
        ...

    def aria_snapshot(self, target: Target | None = None) -> str: ...
    def screenshot(self, path: str) -> None: ...
    def current_url(self) -> str: ...
    def eval_js(self, expression: str) -> Any:
        """Evaluate JavaScript in the active page or frame scope."""
        ...

    def element_fingerprint(self, target: Target) -> dict[str, Any]: ...
    def candidate_elements(self) -> list[dict[str, Any]]:
        """Every addressable element on the page: ``{"fingerprint": {...},
        "target": {"kind": ..., "value": ..., "name": ...}}``.

        Used only on failure, to look for where a drifted element went. Proposing
        Target addressing (not raw DOM) keeps heal proposals expressible as edits
        to test code.
        """
        ...

    def wait_for_request(
        self,
        url_contains: str,
        *,
        method: str | None = None,
        since: int = 0,
        timeout_ms: int | None = None,
    ) -> bool:
        """Wait until the application sends a request matching URL and method.

        Debounced inputs make "typed the query" and "searched" different events, and
        asserting on the table between them reports a false failure. This also lets a
        test prove the negative case — that a client-side validation stopped a
        request from ever leaving.

        ``url_contains`` is matched against the URL and ``method`` against the
        verb; the two are not interchangeable, and passing a verb as the fragment
        raises rather than never matching. Proving a negative costs the full
        timeout by construction, so give such calls a small explicit budget.
        A capture gap can raise NetworkCaptureError instead of proving absence.
        """
        ...

    def net_mark(self) -> int:
        """Position marker in the capture buffer, for scoping response waits.

        Use a non-negative position up to the current log length. A mark is
        local to one capture and expires at reset. Take it *before* the
        action, pass it to ``wait_for_response`` as
        ``since`` — otherwise an earlier request to the same endpoint (a list
        refetch, a previous save) satisfies the wait and the test synchronizes on
        the wrong round-trip.
        """
        ...

    def wait_for_response(
        self,
        url_contains: str,
        *,
        method: str | None = None,
        since: int = 0,
        timeout_ms: int | None = None,
        predicate: Callable[[NetRecord], bool] | None = None,
    ) -> NetRecord | None:
        """Wait for a *completed* response matching the fragment (and method).

        The network tap is the synchronization primitive for UI mutations: every
        mutation has exactly one network consequence, and its response is the
        moment the outcome exists — before the DOM re-renders and before a list
        endpoint would show it. Waiting on anything else (network quiet, fixed
        sleeps, polling an oracle) is a race dressed up as a wait. Returns the
        record — its ``json_body()`` typically carries the created/updated entity —
        or ``None`` on timeout. The budget includes driver dispatch, body
        capture and predicate evaluation during the wait. A late match does
        not confirm a response. ``predicate`` binds same-endpoint traffic to an
        entity, correlation id, or GraphQL operation instead of accepting the first
        coincidental response. Playwright counts page preparation, delivery and
        filtering against the deadline. The returned object is the same record
        as in the capture log, updated in place. A capture reset ends the wait.
        If the tap lost requests and no match is available,
        NetworkCaptureError distinguishes missing evidence.
        """
        ...

    def wait_for_value(self, target: Target, timeout_ms: int | None = None) -> str:
        """Wait until an input carries a non-empty value, and return it.

        The form-control counterpart of ``wait_for_content``: an ``<input>``'s
        value is not a text node, so content waits never see it — while a panel
        that renders before its record arrives shows exactly such empty inputs.
        """
        ...

    def ws_mark(self) -> int:
        """Position marker in the WebSocket frame buffer (see ``net_mark``)."""
        ...

    def wait_for_ws(
        self, payload_contains: str | WsMatch, *, since: int = 0, timeout_ms: int | None = None
    ) -> dict[str, Any] | None:
        """Wait for a delivered WebSocket frame matching a fragment or structured filter.

        Live-update events (``...Created``/``...Updated`` pushed by the server) are
        the only push signal for changes made by another session — the correct
        thing to synchronize a live-update case on, instead of sleeping and hoping.
        Both filters require complete text frames. Use a positive millisecond
        budget. Capture time determines eligibility, including frames already
        buffered after the mark. Return None on timeout. A capture limit
        leaves absence unknown and raises if no match was observed.
        """
        ...

    def wait_for_view(self, checks: list[dict[str, Any]], *, timeout_ms: int = 3000) -> None:
        """Observe all declared DOM conditions in one sample of the active frame."""
        ...

    def wait_for_predicate_js(self, expression: str, timeout_ms: int | None = None) -> bool:
        """Wait until a JS predicate holds (rAF-driven); returns whether it did.

        The escape hatch for readiness no locator expresses — "every visible row
        matches the filter". It evaluates in the active page or frame scope. Prefer
        the specific waits above when one fits.
        """
        ...

    # -- evidence taps ----------------------------------------------------
    def network_log(self) -> list[NetRecord]: ...
    def console_log(self) -> list[dict[str, Any]]: ...
    def ws_log(self) -> list[dict[str, Any]]:
        """Captured WebSocket frames: ``{url, at_ms, payload}``."""
        ...

    def wait_ledger(self) -> list[dict[str, Any]]:
        """Every timed action/wait this test performed: ``{op, detail, ms, ok}``.

        The run's honest time budget. When a suite is slow, the answer is here:
        which waits burned the time, on what, and whether they even succeeded.
        """
        ...

    def reset_taps(self) -> None:
        """Clear per-test capture buffers (called between tests by the runner)."""
        ...

    # -- triage hand-off --------------------------------------------------
    def browser_manifest(self) -> dict[str, Any]:
        """Where a triage agent can attach: cdp endpoint, page url, liveness."""
        ...
