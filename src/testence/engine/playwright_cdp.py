"""Playwright-backed Engine implementation.

Two attach modes (ADR-0008):
- ``cdp_url`` given → connect_over_cdp to an already-running headed Chrome
  (developer's profile, existing session cookies, shared triage substrate).
- otherwise → launch a browser (Playwright's bundled ``chromium`` unless
  ``TESTENCE_BROWSER_CHANNEL`` or the caller names another channel), headed by
  default, with ``--remote-debugging-port`` so triage clients can attach later.

On failure the browser is deliberately left running (``keep_browser=True``):
the page at the failure state IS evidence.
"""

from __future__ import annotations

import copy
import math
import os
import re
import shutil
import socket
import tempfile
import threading
import time
import weakref
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path
from typing import Any, Callable, Literal, NamedTuple
from urllib.parse import urlsplit

from playwright.sync_api import (
    Browser,
    BrowserContext,
    ElementHandle,
    FrameLocator,
    Locator,
    Page,
    Playwright,
    sync_playwright,
)
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import expect as pw_expect

from testence._process import ProcessTree
from testence.config import default_browser_channel
from testence.engine import _step_locator, outcome_snapshot, secondary_waits, table
from testence.engine.playwright_wait import (
    has_fixed_visibility_backoff,
    is_default_test_id,
    is_field_css,
    is_scan_css,
    is_scoped_role,
    is_simple_css,
    page_selector,
    select_value,
    text_candidate,
    visible_only,
    wait_text_candidate,
)
from testence.engine.rendered_text import SELECTOR, rendered_text, text_collection

from ._fingerprint import (
    CandidateScanFailure,
    FingerprintFailure,
    field_sample,
    private_target,
    valid_field_fingerprint,
    valid_fingerprint,
)
from .capabilities import Capability
from .conditions import validate_network_wait
from .native_routes import NativeRoutes
from .protocol import Engine, FingerprintIssue, NetRecord, NetworkCaptureError, RowCheck, Target
from .response_rewrites import ResponseRewrites
from .ws_gates import DropRule, WsGate
from .ws_match import WsMatch

_DEFAULT_TIMEOUT_MS = 10_000
_RENDER_TIMEOUT_MS = 2_000
_BODY_CAP_BYTES = 64 * 1024
_WS_FRAME_CAP_BYTES = 8 * 1024
_TAP_RECORD_CAP = 2_000
_TAP_BYTE_CAP = 8 * 1024 * 1024
#: Poll interval for capture-buffer waits. Playwright events are dispatched while
#: ``wait_for_timeout`` yields to its message loop, so this is not a busy Python
#: poll. It is still a floor on how late an already completed mutation is observed:
#: 50 ms was visible on fast React APIs, while 10 ms stays cheap and responsive.
_POLL_MS = 10


class _StateProbes(NamedTuple):
    mismatches: int
    timeouts: int
    pauses: int
    pause_us: int
    native: int


# Read frequently during a short UI update, then ease off while waiting
# for the server. After 1.5 s the native expectation takes over.
_ENABLED_POLL_MS = (15,) * 6 + (30,) * 3 + (60,) * 2 + (120,) * 10
#: How long each step of ``stop()`` (close the context, close the browser, stop the
#: driver) may take before the engine's own processes are killed. Normal closes take
#: well under a second; recorded video can take a few. ``TESTENCE_CLOSE_DEADLINE_S``
#: overrides it for a slow host.
_CLOSE_DEADLINE_S = 20.0
_DEFAULT_TEXT_PREFIX = (15, 85)
_EARLY_TEXT_WINDOWS = _DEFAULT_TEXT_PREFIX
# Playwright 1.62 admits 500 ms polling once a wait reaches 2500 ms.
# Limit the number of additional reads even for caller budgets above 10 s.
_LONG_VISIBILITY_MS = 2450
_LONG_VISIBILITY_WINDOWS = (_LONG_VISIBILITY_MS,) * 3
# The 1.49.0 driver polls at 0, 20, 70, 170 and 270 ms, then every
# 500 ms. Bound the last gap in each slice and cap extra calls at 10 s.
_FIXED_BACKOFF_WINDOWS = (375,) * 21
# Playwright 1.62 introduces a 20 ms pause when a probe reaches
# 100 ms. Keep fast polling while giving an expensive row time to resolve.
# The next two windows stay below the 250 ms threshold for a 50 ms
# pause. This keeps 20 ms polls through a debounced row replacement.
_ROW_TEXT_WINDOWS = (99, 240, 245)
_SHORT_WINDOWS = (100,) * 3 + (250,) * 6
_VISIBILITY_WINDOWS = _SHORT_WINDOWS + _LONG_VISIBILITY_WINDOWS
_FIXED_VISIBLE_WINDOWS = _SHORT_WINDOWS + _FIXED_BACKOFF_WINDOWS
_TEXT_WINDOWS = _EARLY_TEXT_WINDOWS + _VISIBILITY_WINDOWS[1:]
_FIXED_TEXT_WINDOWS = _EARLY_TEXT_WINDOWS + _FIXED_VISIBLE_WINDOWS[1:]
# At 245 ms the 1.62 driver keeps 20 ms polls for delayed outcomes.
_OUTCOME_WINDOWS = (100,) * 3 + (245,) + (250,) * 5
#: Any scheme means the caller addressed a document directly: http(s), file, data,
#: about. Matching only "http"/"file:" prefixed base_url onto everything else.
_URL_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
#: Values of fields that hold a secret by type or autocomplete hint. An ARIA snapshot
#: prints a textbox's value (`textbox "Passwort": s3cret`) whatever its label says.
_SECRET_FIELD_VALUES_JS = """() => {
  const hints = ['current-password', 'new-password', 'one-time-code', 'cc-number', 'cc-csc'];
  return Array.from(document.querySelectorAll('input'))
    .filter((field) => field.type === 'password'
      || (field.autocomplete || '').split(/\\s+/).some((hint) => hints.includes(hint)))
    .map((field) => field.value)
    .filter((value) => value);
}"""

#: Injected into every document when ``reduce_motion`` is on. CSS transitions and
#: entry animations add 150–300 ms to every modal/panel open — pure wait for a
#: deterministic runner, and a common reason "catching the modal" needs padding.
_REDUCE_MOTION_JS = """(() => {
    const inject = () => {
        const style = document.createElement('style');
        style.textContent = '*, *::before, *::after {'
            + ' animation-duration: 0s !important;'
            + ' animation-delay: 0s !important;'
            + ' transition-duration: 0s !important;'
            + ' transition-delay: 0s !important;'
            + ' scroll-behavior: auto !important; }';
        document.documentElement.appendChild(style);
    };
    if (document.documentElement) inject();
    else document.addEventListener('DOMContentLoaded', inject);
})();"""


def _under(url: str, base: str) -> bool:
    """``url`` is ``base`` or a location below it, on the same origin.

    A string prefix is not enough: ``http://localhost:30001`` starts with
    ``http://localhost:3000``, and ``/apple`` starts with ``/app``.
    """
    here, root = urlsplit(url), urlsplit(base)
    if (here.scheme, here.netloc) != (root.scheme, root.netloc) or not url.startswith(base):
        return False
    # A browser resolves parent segments (also encoded dots) and treats
    # backslashes as separators. Leave ambiguous paths to document navigation.
    if root.path and (
        "\\" in here.path
        or any(part.lower().replace("%2e", ".") == ".." for part in here.path.split("/"))
    ):
        return False
    rest = url[len(base) :]
    return not rest or base.endswith("/") or rest[0] in "/?#"


#: An accessibility-tree line such as ``combobox "Show"`` or ``button "Save" [disabled]``.
_ARIA_ENTRY = re.compile(r'^([a-z][a-z-]*) "((?:[^"\\]|\\.)*)"')
#: The snapshot escapes a quote or backslash inside a name with a backslash.
_ARIA_ESCAPE = re.compile(r"\\(.)")


def _clip(text: str, limit: int = 80) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _text_preview(raw: str) -> str:
    """Keep the one-line preview, but disclose spaces hidden by its formatting."""
    display = repr(_clip(" ".join(raw.split())))
    # Never echo additional page text. Only annotate internal separators in
    # the bounded sample, with offsets in the original innerText, not the DOM.
    sample = raw[:80]
    marks = [
        f"innerText[{i}] U+{ord(ch):04X}"
        for i, ch in enumerate(sample)
        if not ch.isascii() and ch.isspace()
    ]
    if not marks:
        return display
    return f"{display} ({', '.join(marks[:3])}; preview uses U+0020)"


def _close_deadline() -> float:
    try:
        value = float(os.environ.get("TESTENCE_CLOSE_DEADLINE_S", ""))
    except ValueError:
        return _CLOSE_DEADLINE_S
    return value if value > 0 else _CLOSE_DEADLINE_S


def _driver_pid(playwright: Any) -> int | None:
    """PID of the node driver this ``sync_playwright().start()`` spawned.

    Playwright publishes no public handle for it; the transport's process is the
    only source, so every step is guarded. ``None`` means "unknown", and a close
    then runs without a deadline, as it did before.
    """
    try:
        connection = playwright._impl_obj._connection
        if connection is None:
            return None
        transport = getattr(connection, "_transport", None)
        if transport is None:
            # In Playwright 1.66 the sync manager owns the client and its
            # pipe. start() binds stop to that manager. Prove both identities
            # before adopting a process that a deadline can later kill.
            manager = playwright.stop.__self__
            client = manager._client
            if manager._playwright is not playwright or client._connection is not connection:
                return None
            transport = client._transport
        process = transport._proc
        if getattr(process, "returncode", None) is not None:
            return None
        pid = process.pid
    except AttributeError:
        return None
    return pid if type(pid) is int and pid > 0 and pid != os.getpid() else None


def _free_tcp_port() -> int:
    """A port the operating system is currently willing to hand out.

    ``--remote-debugging-port=0`` lets the browser choose, but it reports the choice
    only inside its own profile directory, which Playwright creates somewhere the
    caller never learns. The triage manifest then advertises ``127.0.0.1:0``, which no
    CDP client can attach to, and the documented way to run isolated browsers side by
    side silently loses the "attach to the failure" promise. Pick the port here so the
    manifest names an endpoint that works.
    """

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


#: ``evidence.trace`` / ``evidence.video``: never, always, or kept only for a failure.
RECORDING_POLICIES = ("off", "on", "retain-on-failure")

#: How long open() waits for the app's router to change the document after a pushed
#: route; a router reacts in the same task or within a few frames.
_ROUTER_REACTION_MS = 500

#: The page shows a rendered application: a known SPA root (or the body) holds text
#: or a meaningful control. wait_until_rendered waits for it; open() asks it once.
_RENDERED_JS = """() => {
    const body = document.body;
    if (!body) return false;
    const roots = [...document.querySelectorAll(
        '#root, #app, [data-reactroot], [data-react-app]'
    )];
    const scopes = roots.length ? roots : [body];
    return scopes.some(scope => {
        if ((scope.innerText || '').trim().length) return true;
        return !!scope.querySelector(
            'input, textarea, select, button, a[href], img, svg,'
            + ' canvas, video, [role], [aria-label], [contenteditable]'
        );
    });
}"""

# Mount check and dispatch share one document and one Playwright call. Only
# the mount check may fail before dispatch and safely request a document load.
_PUSH_ROUTE_JS = """async ([target, waitMs]) => {
    try {
        if (!(__RENDERED__)()) return 'unmounted';
    } catch {
        return 'unmounted';
    }
    let timer, observer;
    try {
        return await new Promise(resolve => {
            const deadline = performance.now() + waitMs;
            observer = new MutationObserver(() => {
                resolve(performance.now() <= deadline ? 'mutation' : 'fallback');
            });
            observer.observe(document.documentElement,
                {subtree: true, childList: true, characterData: true, attributes: true});
            timer = setTimeout(() => resolve('fallback'), waitMs);
            history.pushState({}, '', target);
            window.dispatchEvent(new PopStateEvent('popstate'));
        });
    } finally {
        observer?.disconnect();
        if (timer !== undefined) clearTimeout(timer);
    }
}""".replace("__RENDERED__", _RENDERED_JS)

#: expect_settled, in the page: resolve once the element's box is the same in two
#: consecutive animation frames and lies wholly inside the viewport. A timer guards
#: the deadline, since a page that paints no frames never runs the callback.
_SETTLED_JS = """(element, timeout) => new Promise((resolve, reject) => {
  const viewport = () => ({width: window.innerWidth, height: window.innerHeight});
  const box = () => {
    const r = Element.prototype.getBoundingClientRect.call(element);
    return {x: r.x, y: r.y, width: r.width, height: r.height};
  };
  // Named form controls can shadow methods on their owner. As in Playwright,
  // opacity alone does not hide a box for this geometry check.
  const owner = Object.getOwnPropertyDescriptor(Node.prototype, "ownerDocument").get;
  const visible = () => owner.call(element) === document
    && getComputedStyle(element).visibility === "visible"
    && (!Element.prototype.checkVisibility || Element.prototype.checkVisibility.call(element));
  const inside = (b) => b.width > 0 && b.height > 0 && b.x >= -0.5 && b.y >= -0.5
    && b.x + b.width <= window.innerWidth + 0.5 && b.y + b.height <= window.innerHeight + 0.5;
  const same = (a, b) => a !== null && ["x", "y", "width", "height"].every(
    (key) => Math.abs(a[key] - b[key]) < 0.01);
  let previous = null;
  let frames = 0;
  let done = false;
  let pending;
  const finish = (result, complete = resolve) => {
    if (done) return;
    done = true;
    clearTimeout(timer);
    cancelAnimationFrame(pending);
    complete(result);
  };
  const guard = callback => () => {
    try { callback(); } catch (error) { finish(error, reject); }
  };
  const deadline = performance.now() + timeout;
  const timer = setTimeout(guard(() => {
    if (done) return;
    const last = box();
    finish({ok: false, rect: last, viewport: viewport(),
      reason: !visible() ? "hidden" : !inside(last) ? "outside" :
        (frames < 2 ? "frames" : "moving")});
  }), timeout);
  const frame = guard(() => {
    if (done) return;
    frames += 1;
    const current = box();
    const eligible = inside(current) && visible();
    if (eligible && same(previous, current)) {
      const ok = performance.now() <= deadline;
      finish({ok, rect: current, viewport: viewport(), frames, reason: ok ? null : "late"});
      return;
    }
    previous = eligible ? current : null;
    if (performance.now() < deadline) pending = requestAnimationFrame(frame);
  });
  pending = requestAnimationFrame(frame);
})"""

# Resolve the locator again in the measurement command. Never let a different
# node inherit visibility, or use a first match to hide a newly ambiguous list.
_SETTLED_MATCH_JS = (
    """(nodes, [element, timeout]) => {
  if (nodes.length > 1) return {ok: false, reason: "ambiguous"};
  if (nodes[0] !== element) return {ok: false, reason: "replaced"};
  return ("""
    + _SETTLED_JS
    + """)(element, timeout);
}"""
)


# A native box uses page coordinates, including frame offsets. Only compare
# the settled rectangle with a fresh rectangle from that same document.
_CONFIRM_BOX_JS = """(nodes, [element, settled]) => {
  if (nodes.length !== 1 || nodes[0] !== element) return false;
  const owner = Object.getOwnPropertyDescriptor(Node.prototype, "ownerDocument").get;
  if (owner.call(element) !== document || getComputedStyle(element).visibility !== "visible"
      || (Element.prototype.checkVisibility && !Element.prototype.checkVisibility.call(element)))
    return false;
  const r = Element.prototype.getBoundingClientRect.call(element);
  if (!(r.width > 0 && r.height > 0)) return false;
  return settled === null || (r.x >= -0.5 && r.y >= -0.5
    && r.right <= window.innerWidth + 0.5 && r.bottom <= window.innerHeight + 0.5
    && ["x", "y", "width", "height"].every(key => Math.abs(r[key] - settled[key]) < 0.01));
}"""


def _box(rect: Any) -> dict[str, float]:
    """Playwright's ``FloatRect`` as the plain mapping the protocol returns."""
    return {key: float(rect[key]) for key in ("x", "y", "width", "height")}


# Re-resolve the original selector once after the native geometry reads.
# Equal lengths alone cannot detect a moved or replaced row.
_SAME_BOX_TARGETS = """(rows, measured) => {
    if (rows.length !== measured.length) return false;
    for (let i = 0; i < rows.length; i++) {
        if (rows[i] !== measured[i]) return false;
    }
    return true;
}"""


#: html5_drag, in the page: the drag events of one gesture share one DataTransfer,
#: and each waits for the next animation frame so a React list re-renders between
#: them, as it does under a hand. ``draggable`` that a product sets only after a
#: mousedown on a handle is covered by pressing the handle first.
_HTML5_DRAG_JS = """async (source, [destination, handle]) => {
  const frame = () => new Promise((done) => {
    requestAnimationFrame(() => done());
    setTimeout(done, 50);
  });
  const data = new DataTransfer();
  const point = (element) => {
    const r = element.getBoundingClientRect();
    return {clientX: r.x + r.width / 2, clientY: r.y + r.height / 2};
  };
  const mouse = (element, type) => element.dispatchEvent(new MouseEvent(type,
    {bubbles: true, cancelable: true, ...point(element)}));
  const drag = (element, type) => element.dispatchEvent(new DragEvent(type,
    {bubbles: true, cancelable: true, dataTransfer: data, ...point(element)}));
  mouse(handle || source, "mousedown");
  await frame();
  drag(source, "dragstart");
  await frame();
  drag(destination, "dragenter");
  drag(destination, "dragover");
  await frame();
  drag(destination, "drop");
  await frame();
  drag(source, "dragend");
  mouse(handle || source, "mouseup");
  await frame();
}"""

#: Engines of this process that started a driver or a browser, so a test deadline
#: can end a call stuck in one (``testence.deadline``).
_STARTED: weakref.WeakSet[PlaywrightCdpEngine] = weakref.WeakSet()


def kill_started_engines() -> int:
    """Kill the driver and browser processes of every engine this process started.

    Only for a test past its deadline whose thread is stuck inside a driver call: the
    call raises once its driver is gone. An attached browser is not in any tree. An
    engine killed this way is marked ``deadline_killed`` and must be started again.
    """
    killed = 0
    for engine in list(_STARTED):
        tree = engine._driver_tree
        if tree is None or engine._shares_driver:
            continue
        with suppress(Exception):
            tree.kill()
            killed += 1
        engine.deadline_killed = True
        if engine._pw is not None:
            # Siblings share this driver: they must not call into it either.
            with suppress(Exception):
                engine._pw._testence_killed = True  # type: ignore[attr-defined]
    return killed


#: The modifier keys a click may hold, as Playwright names them.
_MODIFIERS = frozenset({"Alt", "Control", "ControlOrMeta", "Meta", "Shift"})

_EMULATION_KEYS = frozenset(
    {
        "device",
        "device_scale_factor",
        "locale",
        "timezone_id",
        "geolocation",
        "permissions",
        "color_scheme",
        "user_agent",
    }
)
_COLOR_SCHEMES = ("light", "dark", "no-preference")


def _check_emulation(value: Any) -> dict[str, Any]:
    """Validate the ``emulation`` settings object before any browser starts."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError("emulation must be an object")
    unknown = sorted(set(value) - _EMULATION_KEYS)
    if unknown:
        raise ValueError(
            "unknown emulation field(s): "
            + ", ".join(unknown)
            + "; known: "
            + ", ".join(sorted(_EMULATION_KEYS))
        )
    for key in ("device", "locale", "timezone_id", "user_agent"):
        if key in value and (not isinstance(value[key], str) or not value[key].strip()):
            raise ValueError(f"emulation.{key} must be a non-empty string")
    if "device_scale_factor" in value:
        factor = value["device_scale_factor"]
        if type(factor) not in (int, float) or not 0.5 <= factor <= 4:
            raise ValueError("emulation.device_scale_factor must be a number in 0.5..4")
    if "color_scheme" in value and value["color_scheme"] not in _COLOR_SCHEMES:
        raise ValueError("emulation.color_scheme must be one of " + ", ".join(_COLOR_SCHEMES))
    if "permissions" in value and (
        not isinstance(value["permissions"], list)
        or not all(isinstance(item, str) and item for item in value["permissions"])
    ):
        raise ValueError("emulation.permissions must be a list of permission names")
    if "geolocation" in value:
        position = value["geolocation"]
        if (
            not isinstance(position, dict)
            or not {"latitude", "longitude"}
            <= set(position)
            <= {"latitude", "longitude", "accuracy"}
            or not all(
                isinstance(position[key], (int, float)) and not isinstance(position[key], bool)
                for key in position
            )
            or not -90 <= position["latitude"] <= 90
            or not -180 <= position["longitude"] <= 180
        ):
            raise ValueError(
                "emulation.geolocation needs numeric latitude (-90..90) and longitude "
                "(-180..180), optionally accuracy"
            )
    return dict(value)


def _field_pause_ms(index: int, read_ms: float) -> float:
    """Space poll starts without carrying over delays from an earlier read."""
    gap = _ENABLED_POLL_MS[min(index, len(_ENABLED_POLL_MS) - 1)]
    remaining = gap - read_ms
    # Ignore sub-microsecond rounding residue at an exact boundary.
    return remaining if remaining >= 0.001 else 0.0


def _late_confirmation(
    record: dict[str, Any], budget_ms: int, deadline: float, received: float
) -> bool:
    """Keep the original verdict clock, before cleanup or diagnostic work."""
    if received > deadline:
        return True
    if type(budget_ms) is int and 0 < budget_ms < 10**12:
        record["confirmation"] = (budget_ms, round((deadline - received) * 1_000_000))
    return False


class PlaywrightCdpEngine(Engine):
    def __init__(
        self,
        base_url: str = "",
        *,
        cdp_url: str | None = None,
        headed: bool = True,
        debug_port: int = 0,
        api_prefix: str = "/api/",
        timeout_ms: int = _DEFAULT_TIMEOUT_MS,
        browser_channel: str | None = None,
        ignore_https_errors: bool = False,
        reduce_motion: bool = False,
        user_data_dir: str | None = None,
        test_id_attribute: str = "",
        capture_network_bodies: bool = False,
        capture_screenshots: bool = False,
        admitted_body_content_types: tuple[str, ...] = ("application/json",),
        body_cap_bytes: int = _BODY_CAP_BYTES,
        viewport: dict[str, int] | None = None,
        screenshot_masks: tuple[Target, ...] = (),
        emulation: dict[str, Any] | None = None,
        trace: str = "off",
        video: str = "off",
        credential_origins: tuple[str, ...] = (),
    ) -> None:
        self.base_url = base_url.rstrip("/")
        #: Origins besides ``base_url`` that may receive auth headers (``api_allowed_origins``).
        self.credential_origins = tuple(credential_origins)
        self.cdp_url = cdp_url
        self.headed = headed
        self.debug_port = debug_port
        self.api_prefix = api_prefix
        self.timeout_ms = timeout_ms
        self.browser_channel = browser_channel or default_browser_channel()
        self.ignore_https_errors = ignore_https_errors
        self.reduce_motion = reduce_motion
        self.user_data_dir = user_data_dir
        if viewport is not None and (
            not isinstance(viewport, dict)
            or set(viewport) != {"width", "height"}
            or any(type(v) is not int or not 1 <= v <= 4096 for v in viewport.values())
        ):
            raise ValueError("viewport requires integer width/height in 1..4096")
        if viewport is not None and cdp_url:
            raise ValueError("configure viewport in the owner of an attached browser")
        self.viewport = dict(viewport) if viewport is not None else None
        if trace not in RECORDING_POLICIES or video not in RECORDING_POLICIES:
            raise ValueError("trace and video must be one of " + ", ".join(RECORDING_POLICIES))
        if (trace != "off" or video != "off") and (cdp_url or user_data_dir):
            raise ValueError(
                "trace and video record a browser context Testence owns and closes per test; "
                "an attached browser or a persistent profile is not one"
            )
        #: Playwright trace and video policies (``evidence.trace``/``evidence.video``).
        self.trace = trace
        self.video = video
        self._tracing = False
        self._video_dir: Path | None = None
        #: Context options for device, locale, time zone and the rest (``emulation``).
        self.emulation = _check_emulation(emulation)
        if self.emulation and cdp_url:
            raise ValueError(
                "emulation applies to a browser context Testence creates; configure it in "
                "the owner of an attached browser"
            )
        #: Painted over in every screenshot: text redaction cannot reach pixels.
        self.screenshot_masks = tuple(screenshot_masks)
        #: DOM attribute that ``Target("testid", ...)`` resolves against. Apps
        #: rarely ship `data-testid`; they do ship something stable (this project's
        #: tables carry `data-key` with the row's id). Pointing the test-id
        #: selector at it buys a measured 215 ms per row click against 261-332 ms
        #: for `:has()`/xpath addressing — not because resolution is slow (1.7-3.5
        #: ms either way) but because Playwright re-evaluates the selector on every
        #: actionability retry, and a flat attribute match is the cheapest one.
        self.test_id_attribute = test_id_attribute
        if body_cap_bytes < 0 or body_cap_bytes > _BODY_CAP_BYTES:
            raise ValueError(f"body_cap_bytes must be between 0 and {_BODY_CAP_BYTES}")
        self.capture_network_bodies = capture_network_bodies
        self.capture_screenshots = capture_screenshots
        self.admitted_body_content_types = tuple(
            value.strip().lower() for value in admitted_body_content_types if value.strip()
        )
        self.body_cap_bytes = body_cap_bytes
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._scope: Any | None = None
        self._js_scope: Any | None = None
        self._net: list[NetRecord] = []
        self._response_rewrites: ResponseRewrites | None = None
        self._pending: dict[Any, NetRecord] = {}
        self._console: list[dict[str, Any]] = []
        self._ws: list[dict[str, Any]] = []
        #: Pages whose events already reach the buffers. Kept as objects, not ids: a
        #: closed page's id can be reused by the next one.
        self._tapped_pages: list[Any] = []
        #: What a test changed in this context that a next test sharing the page
        #: (page_reuse: module) would inherit: routes, a fake clock, raw access.
        self._sticky: set[str] = set()
        #: Defer the render probe of goto to the next step that has no target
        #: (set by the DSL); a step with a target waits for its element instead.
        self.defer_render_probe = False
        self._render_due = False
        self._capture_omissions: dict[str, int] = {}
        self.network_generation = 0
        self._capture_bytes = 0
        self._last_network_drop = -1
        #: Wait ledger: every wait/action records {op, detail, ms, ok}. This is the
        #: run's honest time budget — the answer to "where did 39 seconds go" is
        #: here, not in a profiler. Cleared per test with the other taps.
        self._waits: list[dict[str, Any]] = []
        self._launched_here = False
        #: The driver this engine started and, when it also launched the browser, the
        #: browser below it. The only processes ``stop()`` may kill.
        self._driver_tree: ProcessTree | None = None
        self.close_deadline_s = _close_deadline()
        #: Set when a test deadline killed this engine's processes; start() clears it.
        self.deadline_killed = False
        # A CDP client normally borrows the launcher's default context. Closing
        # that context from pytest can discard the logged-in session the launcher
        # exists to preserve. The exceptional no-context attach creates one and
        # therefore owns it; locally launched and persistent contexts are owned too.
        self._owns_context = False
        self._extra_headers: dict[str, str] = {}
        #: The context whose requests carry ``_extra_headers``, through a route.
        self._headers_routed: Any = None
        #: A sibling borrows its parent's driver and browser and owns only its context.
        self._shares_driver = False
        #: Requests answered by ``route``, so their records say the server never saw them.
        self._mocked: set[Any] = set()
        self._native_routes: NativeRoutes | None = None
        self._native_mock_observer: Callable[..., None] | None = None
        #: WebSocket gates of this context (ADR-0035) and the socket URLs whose
        #: page-bound frames a gate or native handler records instead of the tap.
        self._ws_gates: list[WsGate] = []
        self._ws_owned: set[str] = set()
        self._open_ws: list[Any] = []
        self._ws_gate_observer: Callable[..., None] | None = None

    # -- lifecycle -------------------------------------------------------

    def start(self) -> None:
        self._start(browser_only=False)

    def start_worker_browser(self) -> None:
        """Launch a worker owner. Only its isolated siblings need pages."""
        self._start(browser_only=True)

    def _start(self, *, browser_only: bool) -> None:
        """A pytest reuse owner launches Chromium. Only its siblings need contexts."""
        if browser_only and (self.cdp_url or self.user_data_dir or self._shares_driver):
            raise RuntimeError("a browser owner requires an isolated, locally launched browser")
        # Keep ownership correct if an embedding application deliberately reuses
        # one engine object for more than one start/stop cycle.
        self._launched_here = False
        self.deadline_killed = False
        self._owns_context = False
        try:
            if browser_only:
                self._open_session(browser_only=True)
            else:
                self._open_session()
        except BaseException:
            # A start that fails halfway still owns a driver process, and often a
            # browser: the channel is unavailable, the debug port is taken, the
            # browser was never installed. Callers put `engine.stop()` in a finally
            # that only guards a successful start, so without this the processes
            # outlive every failed run and accumulate across a suite.
            self.stop()
            self._pw = None
            self._browser = None
            self._context = None
            raise

    def _open_session(self, *, browser_only: bool = False) -> None:
        if not self.cdp_url and self.debug_port == 0:
            self.debug_port = _free_tcp_port()
        with self._timed("driver.start"):
            playwright = sync_playwright().start()
        self._pw = playwright
        driver = _driver_pid(playwright)
        if driver is not None:
            # An attached browser belongs to its launcher: only the driver itself
            # is ours, never anything it could be connected to.
            self._driver_tree = ProcessTree(driver, descendants=not self.cdp_url)
            _STARTED.add(self)
        if self.test_id_attribute:
            playwright.selectors.set_test_id_attribute(self.test_id_attribute)
        if self.cdp_url:
            with self._timed("browser.connect"):
                self._browser = playwright.chromium.connect_over_cdp(self.cdp_url)
        # CDP adopts existing contexts. Register once they are connected, before
        # the first locator initializes Playwright's script on the open page.
        playwright.selectors.register("testence_rendered", SELECTOR, content_script=True)
        playwright.selectors.register(
            "testence_scan",
            outcome_snapshot.SELECTOR.replace("__CURRENT_FINGERPRINT__", self._CURRENT_FINGERPRINT),
            content_script=True,
        )
        playwright.selectors.register(
            "testence_table",
            table.SELECTOR.replace("__FINGERPRINT__", self._FINGERPRINT_FN),
            content_script=True,
        )
        if self.cdp_url:
            assert self._browser is not None
            # The context with pages in it is the one that is logged in. Taking
            # contexts[0] blindly can hand back a pristine default context whose
            # cookie jar is empty, which surfaces as "attached browser has no
            # session cookie" while the real session sits in the next context over.
            contexts = sorted(self._browser.contexts, key=lambda c: -len(c.pages))
            if contexts:
                self._context = contexts[0]
            else:
                with self._timed("context.create"):
                    self._context = self._browser.new_context()
                self._owns_context = True
        elif self.user_data_dir:
            # Persistent profile. Required for the long-lived dev browser: a
            # context created with new_context() is invisible to a later
            # connect_over_cdp (which only ever sees the *default* context), so a
            # session established in one would be unreachable by the runs meant to
            # reuse it. A profile on disk is the default context, and it also
            # survives restarts of the browser itself.
            with self._timed("browser.persistent_launch"):
                self._context = playwright.chromium.launch_persistent_context(
                    self.user_data_dir,
                    channel=self.browser_channel,
                    headless=not self.headed,
                    args=[f"--remote-debugging-port={self.debug_port}"],
                    ignore_https_errors=self.ignore_https_errors,
                    **self._context_options(),
                )
            self._browser = self._context.browser
            self._launched_here = True
            self._owns_context = True
        else:
            with self._timed("browser.launch"):
                self._browser = playwright.chromium.launch(
                    channel=self.browser_channel,
                    headless=not self.headed,
                    args=[f"--remote-debugging-port={self.debug_port}"],
                )
            self._launched_here = True
            if browser_only:
                return
            with self._timed("context.create"):
                self._context = self._browser.new_context(
                    ignore_https_errors=self.ignore_https_errors, **self._context_options()
                )
            self._owns_context = True
        with self._timed("context.configure"):
            self._configure_context()

    def _context_options(self) -> dict[str, Any]:
        """``new_context`` keyword arguments for the configured emulation.

        A named ``device`` expands to Playwright's descriptor (viewport, user agent,
        scale factor, touch, mobile); explicit keys override it. Geolocation is useless
        without the permission, so it is granted along with the position.
        """
        options: dict[str, Any] = {}
        if self.video != "off":
            if self._video_dir is None:
                self._video_dir = Path(tempfile.mkdtemp(prefix="testence-video-"))
            options["record_video_dir"] = str(self._video_dir)
        if not self.emulation:
            return options
        device = self.emulation.get("device")
        if device:
            devices = self._pw.devices if self._pw is not None else {}
            if device not in devices:
                close = sorted(name for name in devices if device.lower() in name.lower())[:5]
                hint = f"; did you mean {', '.join(close)}" if close else ""
                raise ValueError(f"unknown emulation device {device!r}{hint}")
            options.update(devices[device])
            options.pop("default_browser_type", None)
        for key in ("locale", "timezone_id", "color_scheme", "user_agent", "device_scale_factor"):
            if self.emulation.get(key):
                options[key] = self.emulation[key]
        permissions = list(self.emulation.get("permissions") or [])
        if self.emulation.get("geolocation"):
            options["geolocation"] = dict(self.emulation["geolocation"])
            if "geolocation" not in permissions:
                permissions.append("geolocation")
        if permissions:
            options["permissions"] = permissions
        return options

    def _configure_context(self) -> None:
        self._close_native_routes()
        if self._context is None:
            raise RuntimeError("browser context was not created")
        self._context.set_default_timeout(self.timeout_ms)
        if self.trace != "off":
            # Screenshots and DOM snapshots per action: what the trace viewer replays.
            with self._measure("trace.start", nested_in="context.configure"):
                self._context.tracing.start(screenshots=True, snapshots=True, sources=False)
            self._tracing = True
        if self.reduce_motion:
            # Both hints, because apps honour either: the media feature for
            # prefers-reduced-motion-aware CSS, the init script for the rest.
            with self._measure("motion.script", nested_in="context.configure"):
                self._context.add_init_script(_REDUCE_MOTION_JS)
        # Attached: reuse the tab that is already open and logged in — opening a
        # fresh one throws away the app instance the long-lived browser exists to
        # keep warm (and leaves a blank tab behind on every run).
        if self.cdp_url and self._context.pages:
            self._page = self._context.pages[0]
        else:
            with self._measure("page.create", nested_in="context.configure"):
                self._page = self._context.new_page()
        self._scope = self._page
        self._js_scope = self._page
        if self.viewport is not None or self.reduce_motion:
            with self._measure("page.emulation", nested_in="context.configure"):
                if self.viewport is not None:
                    self._page.set_viewport_size(
                        {"width": self.viewport["width"], "height": self.viewport["height"]}
                    )
                if self.reduce_motion:
                    self._page.emulate_media(reduced_motion="reduce")
        with self._measure("page.observers", nested_in="context.configure"):
            self._attach_taps(self._page)

    def sibling(self) -> PlaywrightCdpEngine:
        """A second, isolated session on this engine's browser: its own context, page,
        cookies, storage and network buffers, with the same configuration.

        Playwright's sync API allows one driver per thread, so a second user cannot
        get a second engine of its own; it gets a context of the same browser. The
        sibling never closes the browser or the driver, only its own context.
        """
        if self._browser is None or self._pw is None:
            raise RuntimeError("engine is not started")
        if self.cdp_url or self.user_data_dir:
            raise RuntimeError(
                "a second isolated session needs a browser Testence launched; an attached "
                "browser or a persistent profile has one context"
            )
        other = copy.copy(self)
        other._response_rewrites = None
        other._shares_driver = True
        other._launched_here = False
        other._context = None
        other._page = None
        other._scope = None
        other._js_scope = None
        other._net = []
        other._pending = {}
        other._console = []
        other._ws = []
        other._tapped_pages = []
        other._sticky = set()
        other._capture_omissions = {}
        other._capture_bytes = 0
        other._last_network_drop = -1
        other._waits = []
        other._extra_headers = {}
        other._mocked = set()
        other._native_routes = None
        other._native_mock_observer = None
        other._ws_gates = []
        other._ws_owned = set()
        other._open_ws = []
        other._ws_gate_observer = None
        other._headers_routed = None
        other._tracing = False
        other._video_dir = None
        other._owns_context = True
        try:
            with other._timed("context.create"):
                other._context = self._browser.new_context(
                    ignore_https_errors=self.ignore_https_errors, **other._context_options()
                )
            with other._timed("context.configure"):
                other._configure_context()
        except BaseException:
            other.stop()
            raise
        return other

    def reset_session(self) -> None:
        """Give the next warm test a fresh context without relaunching Chromium."""
        self.reset_taps()
        if self.cdp_url:
            # An attached context belongs to its launcher and is explicitly an
            # authoring surface. Never discard its pages, cookies or storage.
            return
        if self.user_data_dir:
            # A persistent profile is itself the requested state boundary.
            return
        if self._browser is None:
            raise RuntimeError("engine is not started")
        if self._context is not None and self._owns_context:
            self._context.close()
        # A fresh session: the previous test's credentials do not carry over.
        self._extra_headers = {}
        self._sticky = set()
        self._context = self._browser.new_context(
            ignore_https_errors=self.ignore_https_errors, **self._context_options()
        )
        self._owns_context = True
        self._configure_context()

    def capabilities(self) -> frozenset[str]:
        return frozenset(cap.value for cap in Capability)

    def finish_recording(
        self, *, failed: bool, directory: Path | Callable[[], Path]
    ) -> list[dict[str, str]]:
        """Save or discard this context's trace and video; return what was saved.

        Called once per test, before the context closes: a video is complete only
        after its page closes, so this closes the context when video is on. Files are
        written raw — DOM snapshots, network and pixels as the page showed them — and
        the returned entries say so (``redaction: none``). A directory provider
        creates and returns the attempt folder only when a file will be saved.
        """
        saved: list[dict[str, str]] = []
        context = self._context
        if context is None or (not self._tracing and self.video == "off"):
            return saved
        destination: Path | None = None

        def output() -> Path:
            nonlocal destination
            if destination is None:
                if callable(directory):
                    destination = directory()
                else:
                    directory.mkdir(parents=True, exist_ok=True)
                    destination = directory
            return destination

        if self._tracing:
            if self.trace == "on" or failed:
                target = output() / "trace.zip"
                self._tracing = False
                with self._measure("trace.stop", nested_in="recording"):
                    context.tracing.stop(path=str(target))
                saved.append({"kind": "trace", "path": str(target), "redaction": "none"})
            else:
                self._tracing = False
                with self._measure("trace.stop", nested_in="recording"):
                    context.tracing.stop()
        if self.video != "off":
            self._close_native_routes()
            videos = [page.video for page in context.pages if page.video is not None]
            with suppress(Exception), self._measure("context.close"):
                context.close()
            self._context = None
            self._page = None
            keep = self.video == "on" or failed
            for index, video in enumerate(videos):
                if keep:
                    target = output() / f"video-{index + 1}.webm"
                    video.save_as(str(target))
                    saved.append({"kind": "video", "path": str(target), "redaction": "none"})
                with suppress(Exception):
                    video.delete()
        return saved

    def stop(self, *, keep_browser: bool = False) -> None:
        # Retain references only when preserving a failure scene. A later stop or
        # the suite's leak guard must not close stale transports a second time.
        self._close_native_routes()
        self._native_mock_observer = None
        self._ws_gate_observer = None
        if self.deadline_killed or getattr(self._pw, "_testence_killed", False):
            # A test deadline killed the driver: closing a context or a browser
            # through its client may never return. Only the client itself is ended
            # (its event loop would otherwise keep the next start from running).
            if self._pw is not None and not self._shares_driver:
                self._bounded_close("driver.stop", self._pw.stop)
            self._forget()
            return
        if keep_browser:
            # Leave the crime scene intact; only detach our client if we attached.
            if self._pw and not self._launched_here and not self._shares_driver:
                self._bounded_close("driver.stop", self._pw.stop)
            return
        if self._context and self._owns_context:
            # Ctrl+C can reach Chromium's driver before Python enters cleanup. At
            # that point close() reports a dead transport, but the desired state
            # (the owned context is gone) already holds. Continue best-effort so a
            # dev-browser shutdown never ends in a misleading stack trace.
            self._bounded_close("context.close", self._context.close)
        if self._browser and self._launched_here:
            self._bounded_close("browser.process_close", self._browser.close)
        if self._pw and not self._shares_driver:
            self._bounded_close("driver.stop", self._pw.stop)
        self._forget()

    def _forget(self) -> None:
        """Drop every reference to the browser after it was closed or killed."""
        if self._driver_tree is not None and not self._shares_driver:
            self._driver_tree.close()
        self._driver_tree = None
        _STARTED.discard(self)
        if self._video_dir is not None:
            shutil.rmtree(self._video_dir, ignore_errors=True)
            self._video_dir = None
        self._tapped_pages = []
        self._page = self._scope = self._js_scope = None
        self._context = self._browser = self._pw = None
        self._owns_context = self._launched_here = False

    def _bounded_close(self, op: str, action: Callable[[], Any]) -> None:
        """Run one step of ``stop()`` and, if it outlives the deadline, kill the
        driver and browser this engine started.

        Playwright's sync API cannot be cancelled or moved to another thread; what
        does end a call stuck on a wedged driver is the driver going away, after
        which the call raises and returns. The watchdog therefore kills the recorded
        process tree and nothing else (an attached browser is never in it) and the
        wait ledger gets a ``close.deadline_exceeded`` entry naming the step. A step
        that finishes first cancels the watchdog under a lock, so a late timer never
        kills a healthy driver that a sibling still uses.
        """
        tree = self._driver_tree
        lock = threading.Lock()
        state = {"finished": False, "fired": False}

        def expire() -> None:
            with lock:
                if state["finished"]:
                    return
                state["fired"] = True
            if tree is not None:
                with suppress(Exception):
                    tree.kill()

        timer = threading.Timer(self.close_deadline_s, expire)
        timer.daemon = True
        started = time.monotonic()
        with suppress(Exception), self._measure(op):
            if tree is not None:
                timer.start()
            try:
                action()
            finally:
                with lock:
                    state["finished"] = True
                timer.cancel()
        if state["fired"]:
            self._record_wait(
                {
                    "op": "close.deadline_exceeded",
                    "detail": op,
                    "ms": round((time.monotonic() - started) * 1000, 1),
                    "ok": False,
                }
            )

    # -- taps --------------------------------------------------------------

    def _attach_taps(self, page: Page) -> None:
        # Switching back to a tab calls this again. A second set of listeners would
        # record every request and console message of that tab twice.
        if any(tapped is page for tapped in self._tapped_pages):
            return
        self._tapped_pages = [tapped for tapped in self._tapped_pages if not tapped.is_closed()]
        self._tapped_pages.append(page)

        def admitted(content_type: str) -> bool:
            media_type = content_type.partition(";")[0].strip().lower()
            return any(
                media_type == allowed
                or media_type.endswith("+json")
                and allowed == "application/json"
                for allowed in self.admitted_body_content_types
            )

        def bounded_console(value: str) -> str:
            cap = self.body_cap_bytes
            raw = value[: cap + 1].encode("utf-8")
            if len(raw) <= cap:
                return value
            return raw[:cap].decode("utf-8", errors="ignore")

        def body_size(value: str) -> int:
            # A character count over the cap already rules out capture.
            if len(value) > self.body_cap_bytes or value.isascii():
                return len(value)
            return len(value.encode("utf-8"))

        def declared_size(headers: dict[str, str]) -> int | None:
            try:
                value = int(headers.get("content-length", ""))
            except ValueError:
                return None
            return value if value >= 0 else None

        def omit(reason: str) -> None:
            self._capture_omissions[reason] = self._capture_omissions.get(reason, 0) + 1

        def reserve(size: int, reason: str) -> bool:
            if self._capture_bytes + size > _TAP_BYTE_CAP:
                omit(reason)
                return False
            self._capture_bytes += size
            return True

        def capture_request(request: Any, method: str) -> str | None:
            # Playwright builds a new headers dict on every property access.
            # The default metadata-only policy needs neither headers nor body.
            if self.capture_network_bodies:
                try:
                    headers = request.headers
                    if admitted(str(headers.get("content-type", ""))):
                        size = declared_size(headers)
                        if size is None:
                            # Chromium typically omits content-length. Check size
                            # before decoding, even for an admitted media type.
                            raw = request.post_data_buffer
                            if raw is not None:
                                size = len(raw)
                        if size is not None and size <= self.body_cap_bytes:
                            body = request.post_data
                            return body or None
                except Exception:  # noqa: BLE001 - malformed body must not lose the request
                    omit("request_body_error")
                    return None
            if method not in {"GET", "HEAD"}:
                omit("request_body_policy")
            return None

        def on_request(request: Any) -> None:
            url = request.url
            if self.api_prefix not in url:
                return
            if len(self._net) >= _TAP_RECORD_CAP:
                omit("network_record_cap")
                self._last_network_drop = len(self._net)
                return
            method = request.method
            captured_body = capture_request(request, method)
            base_bytes = len(method.encode("utf-8")) + len(url.encode("utf-8"))
            body_bytes = 0
            if captured_body:
                # The declared size may describe compressed bytes. A prefix
                # ending in valid JSON is not the complete request.
                body_bytes = body_size(captured_body)
                if body_bytes > self.body_cap_bytes:
                    omit("request_body_policy")
                    captured_body = None
                    body_bytes = 0
            if not reserve(base_bytes + body_bytes, "network_byte_cap"):
                if captured_body is None or not reserve(base_bytes, "network_byte_cap"):
                    self._last_network_drop = len(self._net)
                    return
                captured_body = None
            rec = NetRecord(
                method=method,
                url=url,
                status=None,
                started_ms=time.monotonic() * 1000,
                duration_ms=None,
                request_body=captured_body,
            )
            self._pending[request] = rec
            self._net.append(rec)

        def capture_response(response: Any, rec: NetRecord, status: int) -> None:
            if not self.capture_network_bodies:
                omit("response_body_policy")
                return
            try:
                headers = response.headers
                size = declared_size(headers)
                if (
                    size is None
                    or size > self.body_cap_bytes
                    or not admitted(str(headers.get("content-type", "")))
                ):
                    omit("response_body_policy")
                    return
                # Chromium has no body handle for a 204. A DELETE explicitly
                # declaring zero bytes needs no body read. Keep other statuses
                # and any declared content on the ordinary capture path.
                if rec.method == "DELETE" and status == 204 and size == 0:
                    return
                captured = response.text()
                size = body_size(captured)
                if size > self.body_cap_bytes:
                    omit("response_body_policy")
                elif reserve(size, "network_byte_cap"):
                    rec.response_body = captured
            except Exception:  # noqa: BLE001 - evidence capture is best-effort
                rec.response_body = "<body unavailable>"
                omit("response_body_error")

        def on_response(response: Any) -> None:
            request = response.request
            mocked = request in self._mocked
            self._mocked.discard(request)
            rec = self._pending.pop(request, None)
            if rec is None:
                return
            rec.duration_ms = time.monotonic() * 1000 - rec.started_ms
            rec.mocked = rec.mocked or mocked
            # Only errors and non-GETs are eligible. A permitted mutation
            # response can carry the entity id wait_for_response needs.
            status = response.status
            if status >= 400 or rec.method != "GET":
                capture_response(response, rec, status)
            # Status LAST, deliberately: wait_for_response keys on it, so setting it
            # before the body is captured hands the caller a record whose body is
            # still empty — a race that showed up as "the create response has no id".
            rec.status = status

        def on_request_failed(request: Any) -> None:
            """A request that never produced a response.

            Overwhelmingly this is the application aborting its own fetch when a
            component unmounts — a panel that closes on save cancels the very
            request that saved it. The server may already have applied the change,
            so this is not an error to raise: it is the outcome being unobservable
            from here, and the record has to say so. Before this handler existed
            such a record sat at ``status=None`` forever and every
            ``wait_for_response`` on it spent its whole budget learning nothing.
            """
            mocked = request in self._mocked
            self._mocked.discard(request)
            rec = self._pending.pop(request, None)
            if rec is None:
                return
            rec.duration_ms = time.monotonic() * 1000 - rec.started_ms
            rec.failure = str(getattr(request, "failure", None) or "aborted")
            rec.mocked = rec.mocked or mocked

        def on_console(msg: Any) -> None:
            if msg.type in ("error", "warning"):
                text = bounded_console(str(msg.text))
                size = len(msg.type.encode("utf-8")) + len(text.encode("utf-8"))
                if len(self._console) >= _TAP_RECORD_CAP:
                    omit("console_record_cap")
                elif reserve(size, "console_byte_cap"):
                    self._console.append({"level": msg.type, "text": text})

        def on_websocket(ws: Any) -> None:
            self._open_ws = [known for known in self._open_ws if not known.is_closed()]
            self._open_ws.append(ws)

            def on_frame(payload: Any) -> None:
                # This is the driver's server connection. When a gate or a native
                # handler decides what reaches the page, it records the delivered
                # frames itself; a frame it held back must not look received.
                if str(ws.url) in self._ws_owned:
                    return
                self._record_ws_frame(str(ws.url), payload)

            ws.on("framereceived", on_frame)

        page.on("request", on_request)
        page.on("response", on_response)
        page.on("requestfailed", on_request_failed)
        page.on("console", on_console)
        page.on("websocket", on_websocket)
        page.on(
            "pageerror",
            lambda err: self._console.append({"level": "pageerror", "text": str(err)}),
        )

    @contextmanager
    def _timed(self, op: str, detail: str = "") -> Iterator[dict[str, Any]]:
        with self._measure(op, detail) as record:
            try:
                yield record
                if self._response_rewrites is not None:
                    self._response_rewrites.check()
            except Exception:
                if self._response_rewrites is not None:
                    self._response_rewrites.check()
                raise

    @contextmanager
    def _measure(
        self, op: str, detail: str = "", *, nested_in: str = ""
    ) -> Iterator[dict[str, Any]]:
        """Record how long an action or wait took, success or not."""
        record: dict[str, Any] = {"op": op, "detail": detail}
        if nested_in:
            record["nested_in"] = nested_in
        started = time.monotonic()
        ok = True
        try:
            yield record
        except BaseException:
            ok = False
            raise
        finally:
            record["ms"] = round((time.monotonic() - started) * 1000, 1)
            record["ok"] = ok and record.get("ok", True)
            if not record["ok"]:
                record.pop("confirmation", None)
                record.pop("visibility_probes", None)
                record.pop("hidden_probes", None)
                record.pop("text_probes", None)
                record.pop("state_probes", None)
                record.pop("field_probes", None)
                record.pop("row_samples", None)
                record.pop("row_cost", None)
            self._record_wait(record)

    def _record_wait(self, entry: dict[str, Any]) -> None:
        self._waits.append(entry)
        scope = secondary_waits.active.get()
        if scope is not None and scope[0] is self and not entry.get("nested_in"):
            scope[1].append(secondary_waits.summary(entry))

    # -- targets -----------------------------------------------------------

    def _locate(self, target: Target, *, unique_depth: int | None = None) -> Locator:
        if self._render_due:
            self.flush_render_probe()  # see _require_page
        # A Locator resolves the current DOM on every call, including after
        # navigation. Only its Python construction is shared with diagnostics.
        slot = _step_locator.active.get()
        if (
            slot is not None
            and slot.engine is self
            and slot.target is target
            and unique_depth is None
            and not self._tracing
            and self._scope is self._page
            and type(self._page) is Page
        ):
            if slot.page is self._page and slot.locator is not None:
                return slot.locator
            origin = self._page
            locator = self._build_locator(target, unique_depth=None)
            slot.page, slot.locator = origin, locator
            return locator
        return self._build_locator(target, unique_depth=unique_depth)

    def _build_locator(self, target: Target, *, unique_depth: int | None) -> Locator:
        page: Locator | FrameLocator | Page
        if target.within:
            parent_depth = unique_depth + 1 if unique_depth is not None else None
            page = self._locate(target.within, unique_depth=parent_depth)
        else:
            page = self._scope or self._require_page()
        exact = target.matches_exactly()
        if target.kind == "role":
            loc = page.get_by_role(target.value, name=target.name, exact=exact)  # type: ignore[arg-type]
        elif target.kind == "label":
            loc = page.get_by_label(target.value, exact=exact)
        elif target.kind == "text":
            loc = page.get_by_text(target.value, exact=exact)
        elif target.kind == "testid":
            loc = page.get_by_test_id(target.value)
        elif target.kind == "placeholder":
            loc = page.get_by_placeholder(target.value, exact=exact)
        else:
            loc = page.locator(target.value)
        if unique_depth is not None:
            if target.nth is not None:
                raise ValueError("unique text cannot use a positional nth target")
            return loc.locator(f"testence_rendered=d{unique_depth}")
        if target.nth is not None:
            loc = loc.nth(target.nth)
        return loc

    def _require_js_scope(self) -> Any:
        return self._js_scope if self._js_scope is not None else self._require_page()

    def _require_page(self) -> Page:
        if self._page is None:
            raise RuntimeError("engine not started")
        if self._render_due:
            # A direct engine call after a deferred goto (not a DSL step, which
            # settles the probe itself) gets the probe goto used to run.
            self.flush_render_probe()
        return self._page

    # -- actions -------------------------------------------------------------

    def goto(self, url: str) -> None:
        absolute = bool(_URL_SCHEME.match(url))
        if not absolute and not self.base_url:
            # Otherwise the missing configuration surfaces much later as a browser
            # navigation error against a path with nothing in front of it.
            raise RuntimeError(
                f"cannot open {url!r}: no base_url is configured. Set base_url in "
                "testence.json, TESTENCE_BASE_URL in the environment, or pass an "
                "absolute URL."
            )
        full = url if absolute else f"{self.base_url}{url}"
        # "domcontentloaded", not the default "load": load waits for every
        # secondary resource (fonts, images, dev-server chunks), which on a slow
        # target can time out on assets no test cares about. Readiness is decided by
        # wait_until_rendered below, which asks the only question that matters —
        # has the app painted anything.
        with self._timed("goto", url):
            self._require_page().goto(full, wait_until="domcontentloaded")
        if self.defer_render_probe:
            self._render_due = True
        else:
            self.wait_until_rendered()

    def navigate(self, url: str, *, hard: bool = False) -> bool:
        """Go to an in-app route, preferring client-side routing.

        A full document load re-downloads the bundle and re-boots the application.
        This method instead pushes state and lets the app's router react, exactly as
        clicking a link in the navigation does, and falls back to a full load when
        there is no app running yet (first navigation or cross-origin navigation).

        Returns True when it navigated client-side. **Client-side navigation keeps
        component state**: a route that is already mounted does not remount, so a
        case whose subject is first-load behaviour must pass ``hard=True`` — that
        distinction is the price of the speed, and it is deliberate rather than
        hidden.
        """
        full = url if _URL_SCHEME.match(url) else f"{self.base_url}{url}"
        page = self._require_page()
        current = page.url
        same_origin = (
            not hard
            and bool(self.base_url)
            and _under(current, self.base_url)
            and _under(full, self.base_url)
        )
        if not same_origin:
            self.goto(url)
            return False
        path = full[len(self.base_url) :] or "/"
        with self._timed("navigate(spa)", path):
            page.evaluate(
                """(target) => {
                    history.pushState({}, '', target);
                    window.dispatchEvent(new PopStateEvent('popstate'));
                }""",
                full,
            )
        return True

    def wait_until_rendered(self, timeout_ms: int = _RENDER_TIMEOUT_MS) -> bool:
        """Wait for a single-page app to actually paint something.

        ``load`` fires when the bundle arrives, which for an SPA is before the app
        has rendered anything. Text alone is not a readiness signal: a React root
        may validly render only inputs, icons, canvas or another semantic control.
        Prefer a known SPA root when present and accept either text or meaningful
        non-text UI inside it. This remains a best-effort heuristic rather than an
        assertion; the next locator action owns its precise readiness wait.
        """
        with self._timed("wait_until_rendered"):
            try:
                self._require_page().wait_for_function(_RENDERED_JS, timeout=timeout_ms)
                return True
            except Exception:  # noqa: BLE001 - readiness probes fail closed
                return False

    def render_probe_due(self) -> bool:
        """Whether a goto's render probe was deferred and has not run yet."""
        return self._render_due

    def flush_render_probe(self) -> bool | None:
        """Run a deferred render probe now; None when none was due."""
        if not self._render_due:
            return None
        self._render_due = False
        return self.wait_until_rendered()

    def skip_render_probe(self) -> None:
        """Drop a deferred render probe: the next step waits for its own element."""
        if self._render_due:
            self._render_due = False
            self._record_wait(
                {"op": "wait_until_rendered(skipped)", "detail": "", "ms": 0.0, "ok": True}
            )

    def open(self, url: str) -> str:
        """Open a route the fastest correct way; returns ``"navigate"`` or ``"goto"``.

        When the page already shows the application (same origin as ``base_url`` and
        its root has rendered something), the route is pushed to the app's own router,
        as a click on an in-app link would, and must change the document within
        ``_ROUTER_REACTION_MS``. Otherwise (no page yet, another origin, a route outside
        ``base_url``, an application that is not mounted, a page whose router does not
        listen to popstate) it is a document load. Client-side navigation keeps the
        state of mounted components: a case about a first load opens with ``goto``.
        """
        absolute = bool(_URL_SCHEME.match(url))
        full = url if absolute else f"{self.base_url}{url}"
        # A deferred render probe can run across a redirect. Read the
        # current URL only after the probe has returned.
        page = self._require_page()
        if self.base_url and _under(page.url, self.base_url) and _under(full, self.base_url):
            path = full[len(self.base_url) :] or "/"
            with self._timed("open(navigate)", path) as probe:
                result = page.evaluate(_PUSH_ROUTE_JS, [full, _ROUTER_REACTION_MS])
                if result == "unmounted":
                    probe["op"] = "open(unmounted)"
                elif result in ("mutation", "fallback"):
                    probe["router_probe"] = result
                else:
                    raise RuntimeError("invalid router observation after open")
            if result == "mutation":
                return "navigate"
            # No mounted app or no timely reaction to popstate.
        self.goto(url)
        return "goto"

    def settle(self, timeout_ms: int = 1_500) -> bool:
        """Wait for network quiet. Short and optional by design: apps that poll or
        stream never go idle, so this must never be load-bearing."""
        with self._timed("settle", f"{timeout_ms}ms budget"):
            try:
                self._require_page().wait_for_load_state("networkidle", timeout=timeout_ms)
                return True
            except Exception:  # noqa: BLE001 - readiness probes fail closed
                return False

    def click(self, target: Target, *, fast: bool = False) -> None:
        """Click, waiting for the element to be actionable first.

        ``fast=True`` skips Playwright's actionability checks — visible, enabled,
        stable (two identical animation frames), receives-events (a hit test).
        Measured on this project's host-template rows: 215 ms with the checks,
        132 ms without, against a 102 ms backend floor. The checks are also the
        safety net that turns "an overlay swallowed my click" into a readable
        timeout instead of a silent no-op, so this is opt-in per call and belongs
        only where a preceding wait has already proved the element is there.
        """
        with self._timed("click(fast)" if fast else "click", target.describe()):
            self._locate(target).click(force=fast)

    def fill(self, target: Target, value: str, *, fast: bool = False) -> None:
        """Fill through Playwright so controlled inputs receive an input event.

        Directly assigning ``element.value`` is a tempting micro-optimization but
        can bypass React's value tracker and application handlers. ``force=True``
        keeps Playwright's event-correct fill path while skipping actionability
        checks for callers that already established readiness.
        """
        with self._timed("fill(fast)" if fast else "fill", target.describe()):
            self._locate(target).fill(value, force=fast)

    def select(self, target: Target, value: str) -> None:
        # Check the whole reply on both paths. In particular a compatibility
        # binding can match an earlier label. Never repeat the input/change.
        with self._timed("select", target.describe()):
            selected = select_value(self._locate(target), value)
            if selected != [value]:
                raise AssertionError("select by value returned a different option")

    def select_label(self, target: Target, label: str) -> None:
        """Choose the option a person reads, not its ``value`` attribute."""
        with self._timed("select_label", target.describe()):
            self._locate(target).select_option(label=label)

    def hover(self, target: Target) -> None:
        with self._timed("hover", target.describe()):
            self._locate(target).hover()

    def drag(self, source: Target, destination: Target) -> None:
        """Press on ``source``, move to ``destination`` and release there.

        Playwright moves a real pointer, so both mouse-driven sortables and the
        HTML5 drag-and-drop events (``dragstart``, ``drop``) see an ordinary drag.
        """
        with self._timed("drag", f"{source.describe()} -> {destination.describe()}"):
            self._locate(source).drag_to(self._locate(destination))

    def set_checked(self, target: Target, checked: bool) -> None:
        """Check or uncheck; a no-op when the control is already in that state."""
        with self._timed("check" if checked else "uncheck", target.describe()):
            self._locate(target).set_checked(checked)

    def click_with(
        self,
        target: Target,
        *,
        button: str = "left",
        click_count: int = 1,
        modifiers: tuple[str, ...] = (),
    ) -> None:
        unknown = set(modifiers) - _MODIFIERS
        if unknown:
            raise ValueError(f"unknown modifier {sorted(unknown)[0]!r}; use {sorted(_MODIFIERS)}")
        if button not in ("left", "right", "middle"):
            raise ValueError("button must be left, right or middle")
        held = "+".join(modifiers)
        detail = f"{target.describe()} {button} x{click_count}{' ' + held if held else ''}"
        locator = self._locate(target)
        with self._timed("click_with", detail):
            if click_count == 2 and button == "left":
                locator.dblclick(modifiers=list(modifiers))  # type: ignore[arg-type]
            else:
                locator.click(
                    button=button,  # type: ignore[arg-type]
                    click_count=click_count,
                    modifiers=list(modifiers),  # type: ignore[arg-type]
                )

    def drag_by(self, target: Target, dx: float, dy: float, *, steps: int = 8) -> None:
        """Drag by an offset with a real pointer: the edge of a resizable panel, the
        border of a table column, a slider's thumb. ``steps`` intermediate moves let
        a product that tracks ``pointermove`` follow the drag."""
        locator = self._locate(target)
        page = self._require_page()
        with self._timed("drag_by", f"{target.describe()} by {dx:+.0f},{dy:+.0f}"):
            locator.scroll_into_view_if_needed(timeout=self.timeout_ms)
            box = locator.bounding_box(timeout=self.timeout_ms)
            if box is None:
                raise AssertionError(f"{target.describe()} is not drawn: nothing to press on")
            x = box["x"] + box["width"] / 2
            y = box["y"] + box["height"] / 2
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + dx, y + dy, steps=max(1, int(steps)))
            page.mouse.up()

    def html5_drag(
        self, source: Target, destination: Target, *, handle: Target | None = None
    ) -> None:
        """HTML5 drag-and-drop by its events, for rows a pointer cannot reach (outside
        the viewport, where a drag does not scroll) and for ``draggable`` that a
        product turns on only after a mousedown on a handle."""
        detail = f"{source.describe()} -> {destination.describe()}"
        source_locator = self._locate(source)
        with self._timed("html5_drag", detail):
            to = self._locate(destination).element_handle(timeout=self.timeout_ms)
            grip = (
                self._locate(handle).element_handle(timeout=self.timeout_ms)
                if handle is not None
                else None
            )
            try:
                source_locator.evaluate(_HTML5_DRAG_JS, [to, grip], timeout=self.timeout_ms)
            finally:
                to.dispose()
                if grip is not None:
                    grip.dispose()

    def type_text(self, target: Target, text: str, *, delay_ms: int = 0) -> None:
        """Type key by key at the caret, as a person does: editors and masked
        inputs that ignore a whole-value ``fill``."""
        with self._timed("type", target.describe()):
            self._locate(target).press_sequentially(text, delay=max(0, int(delay_ms)))

    def set_viewport(self, width: int, height: int) -> None:
        """Resize this page's viewport; the page is then not handed on."""
        self._sticky.add("viewport")
        with self._timed("set_viewport", f"{width}x{height}"):
            self._require_page().set_viewport_size({"width": int(width), "height": int(height)})

    def viewport_size(self) -> dict[str, int]:
        size = self._require_page().viewport_size
        if size is None:
            size = self._require_page().evaluate(
                "() => ({width: window.innerWidth, height: window.innerHeight})"
            )
        return {"width": int(size["width"]), "height": int(size["height"])}

    def reload(self) -> None:
        """Load the current document again, with the render probe of a ``goto``."""
        with self._timed("reload", self._require_page().url):
            self._require_page().reload(wait_until="domcontentloaded")
        if self.defer_render_probe:
            self._render_due = True
        else:
            self.wait_until_rendered()

    def new_page(self, url: str | None = None) -> None:
        """A second tab of this context: the same login, its own document, history and
        sockets, the other client a case about two windows needs. It becomes the
        current page and is brought to the front, since a background tab may not
        render. The page is then not handed on."""
        if self._context is None:
            raise RuntimeError("engine not started")
        self._sticky.add("new_page")
        with self._timed("new_page", url or ""):
            page = self._context.new_page()
        self._page = self._scope = self._js_scope = page
        self._attach_taps(page)
        page.bring_to_front()
        if url:
            self.goto(url)

    def press(self, key: str) -> None:
        self._require_page().keyboard.press(key)

    def focus(self, target: Target) -> None:
        with self._timed("focus", target.describe()):
            self._locate(target).focus()

    def scroll_into_view(self, target: Target) -> None:
        with self._timed("scroll_into_view", target.describe()):
            self._locate(target).scroll_into_view_if_needed()

    def upload(self, target: Target, paths: list[str]) -> None:
        with self._timed("upload", target.describe()):
            self._locate(target).set_input_files(paths)

    def click_and_download(self, target: Target, path: str) -> str:
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with self._timed("download", target.describe()):
            with self._require_page().expect_download() as pending:
                self._locate(target).click()
            download = pending.value
            download.save_as(destination)
        return download.suggested_filename

    def click_and_popup(self, target: Target) -> None:
        with self._timed("popup", target.describe()):
            with self._require_page().expect_popup() as pending:
                self._locate(target).click()
            self._page = pending.value
            self._scope = self._page
            self._js_scope = self._page
            self._attach_taps(self._page)

    def switch_page(self, index: int) -> None:
        if self._context is None:
            raise RuntimeError("engine not started")
        pages = self._context.pages
        if index < 0 or index >= len(pages):
            raise IndexError(f"page index {index} is outside 0..{len(pages) - 1}")
        self._page = pages[index]
        self._scope = self._page
        self._js_scope = self._page
        # Without this the new page records no network, console or websocket
        # evidence, and a pack for a second tab looks like nothing ever happened.
        self._attach_taps(self._page)
        if len(pages) > 1:
            # A background tab may skip animation frames and never finish drawing
            # (React Flow nodes stay hidden until measured).
            with suppress(Exception):
                self._page.bring_to_front()

    def page_count(self) -> int:
        if self._context is None:
            raise RuntimeError("engine not started")
        return len(self._context.pages)

    def switch_page_matching(self, url_contains: str, timeout_ms: int | None = None) -> None:
        """Switch to the open page whose URL contains ``url_contains``.

        A tab opened by the application appears a moment after the click that opens
        it, so this waits for it; more than one match is an error, like a locator.
        """
        if self._context is None:
            raise RuntimeError("engine not started")
        context = self._context
        deadline = time.monotonic() + (timeout_ms or self.timeout_ms) / 1000
        with self._timed("switch_page", f"url contains {url_contains!r}"):
            while True:
                matches = [
                    index for index, page in enumerate(context.pages) if url_contains in page.url
                ]
                if len(matches) > 1:
                    raise RuntimeError(
                        f"{len(matches)} open pages have a URL containing {url_contains!r}; "
                        "switch by index instead"
                    )
                if matches:
                    self.switch_page(matches[0])
                    return
                if time.monotonic() >= deadline:
                    raise AssertionError(f"no open page has a URL containing {url_contains!r}")
                # Page events arrive on the Playwright connection; a short wait
                # on the current page lets them be dispatched.
                self._require_page().wait_for_timeout(50)

    def reuse_blockers(self) -> list[str]:
        """What this test left in its context that the next test would inherit.

        Empty means the page can be handed to the next test of the module
        (``page_reuse: module``): a route, a fake clock, a WebSocket gate, a response
        rewrite, raw Playwright access or a recording belong to one test only.
        """
        blockers = set(self._sticky)
        if self._ws_gates:
            blockers.add("ws_gate")
        if self._response_rewrites is not None:
            blockers.add("response-rewrite")
        if self._native_routes is not None:
            blockers.add("native-route")
        if self._tracing or self.video != "off":
            blockers.add("recording")
        if self._context is None or self._page is None or self._page.is_closed():
            blockers.add("no page")
        else:
            if self._scope is not self._page:
                blockers.add("frame scope")
            try:
                # A crashed page is still "open"; it fails the first call into it.
                self._page.evaluate("1")
            except Exception:  # noqa: BLE001 - any failure means it cannot be handed on
                blockers.add("unresponsive page")
        return sorted(blockers)

    def prepare_reuse(self) -> int:
        """Hand this page to the next test: close the other tabs, clear the buffers.

        Returns how many tabs were closed. Cookies, storage and the page itself stay:
        that is the point of sharing it.
        """
        if self._context is None:
            raise RuntimeError("engine not started")
        if self._page is not None and not self._page.is_closed():
            # Page events reach Python on the next call into the driver: without a
            # round trip a tab the previous test opened last is not listed yet.
            with suppress(Exception):
                self._page.evaluate("1")
        pages = [page for page in self._context.pages if not page.is_closed()]
        if not pages:
            raise RuntimeError("no open page to reuse")
        keep = self._page if self._page in pages else pages[0]
        closed = 0
        with self._timed("page.prepare_reuse"):
            for page in pages:
                if page is not keep:
                    with suppress(Exception):
                        page.close()
                    closed += 1
        self._page = self._scope = self._js_scope = keep
        self._tapped_pages = [keep]
        self.reset_taps()
        return closed

    def remove_storage_items(self, keys: list[str], *, session: bool = False) -> int:
        """Remove the named keys from the page's storage; returns how many were set."""
        page = self._require_page()
        if page.url in ("about:blank", ""):
            return 0
        area = "sessionStorage" if session else "localStorage"
        with self._timed("reset_storage", ", ".join(keys)):
            return int(
                page.evaluate(
                    f"""(keys) => keys.filter((key) => {{
                        const present = {area}.getItem(key) !== null;
                        {area}.removeItem(key);
                        return present;
                    }}).length""",
                    list(keys),
                )
            )

    def close_page(self) -> None:
        """Close the current page and continue on the most recently opened one left."""
        if self._context is None or self._page is None:
            raise RuntimeError("engine not started")
        if len(self._context.pages) < 2:
            raise RuntimeError("cannot close the only open page")
        with self._timed("close_page", self._page.url):
            self._page.close()
        self.switch_page(len(self._context.pages) - 1)

    # -- clock -----------------------------------------------------------------
    #
    # Playwright's fake timers (Page.clock, 1.45+) for the context: Date, timers and
    # animation frames follow the test instead of the wall clock.

    def _clock(self) -> Any:
        if self._context is None:
            raise RuntimeError("engine not started")
        return self._context.clock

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
        if self._context is None:
            raise RuntimeError("engine is not started")

        def answer(route: Any, request: Any) -> None:
            self._mocked.add(request)
            if abort:
                route.abort()
                return
            route.fulfill(status=status, body=body, headers=headers, content_type=content_type)

        setattr(answer, "_testence_builtin_mock", True)
        self._sticky.add("route")
        with self._timed("route", f"{'abort' if abort else status} {pattern}"):
            self._context.route(pattern, answer)

    def clock_install(self, moment: Any = None) -> None:
        self._sticky.add("clock")
        with self._timed("clock_install", repr(moment)):
            if moment is None:
                self._clock().install()
            else:
                self._clock().install(time=moment)

    def clock_fast_forward(self, ticks: int | str) -> None:
        with self._timed("clock_fast_forward", repr(ticks)):
            self._clock().fast_forward(ticks)

    def clock_run_for(self, ticks: int | str) -> None:
        with self._timed("clock_run_for", repr(ticks)):
            self._clock().run_for(ticks)

    def clock_pause_at(self, moment: Any) -> None:
        with self._timed("clock_pause_at", repr(moment)):
            self._clock().pause_at(moment)

    def clock_resume(self) -> None:
        with self._timed("clock_resume"):
            self._clock().resume()

    def clock_set_fixed_time(self, moment: Any) -> None:
        with self._timed("clock_set_fixed_time", repr(moment)):
            self._clock().set_fixed_time(moment)

    def click_with_dialog(
        self, target: Target, *, accept: bool = True, prompt: str | None = None
    ) -> str:
        message: list[str] = []

        def handle(dialog: Any) -> None:
            message.append(dialog.message)
            if accept:
                dialog.accept(prompt)
            else:
                dialog.dismiss()

        page = self._require_page()
        page.once("dialog", handle)
        with self._timed("dialog", target.describe()):
            self._locate(target).click()
        return message[0] if message else ""

    @contextmanager
    def frame(self, target: Target) -> Iterator[None]:
        previous = self._scope
        previous_js = self._js_scope
        locator = self._locate(target)
        frame_locator = locator.content_frame
        element = locator.element_handle()
        frame = element.content_frame() if element is not None else None
        if frame_locator is None or frame is None:
            raise RuntimeError(f"target is not an attached frame: {target.describe()}")
        self._scope = frame_locator
        self._js_scope = frame
        try:
            yield
        finally:
            self._scope = previous
            self._js_scope = previous_js

    # -- observation -----------------------------------------------------------

    @staticmethod
    def _wait_for_node(
        locator: Locator | outcome_snapshot.Wake,
        state: Literal["visible", "hidden", "attached", "detached"],
        timeout_ms: int,
        *,
        text: bool = False,
    ) -> None:
        if isinstance(locator, outcome_snapshot.Wake):
            locator.read(timeout_ms)
        elif text and state == "visible":
            # Confirmation needs only the wait result, never an ElementHandle.
            wait_text_candidate(locator, timeout_ms)
        elif state == "attached":
            # A bounded, strict read resolves the element without transferring
            # an unused ElementHandle. No attribute value is required or retained.
            locator.get_attribute("", timeout=timeout_ms)
        else:
            locator.wait_for(state=state, timeout=timeout_ms)

    @staticmethod
    def _remaining_read_budget(deadline: float, budget: int, phase: str) -> int:
        if budget <= 0:
            return budget
        remaining = min(budget, math.ceil((deadline - time.monotonic()) * 1000))
        # A zero timeout would disable Playwright's deadline.
        if remaining <= 0:
            raise PlaywrightTimeoutError(f"no time to confirm {phase}")
        return remaining

    def _wait_for_visibility(
        self,
        locator: Locator | outcome_snapshot.Wake,
        timeout_ms: int,
        state: Literal["visible", "hidden", "attached", "detached"] = "visible",
        *,
        text: bool = False,
        outcome: bool = False,
        row_text: bool = False,
        first_text: bool = False,
    ) -> tuple[int, int, int]:
        """Return prior timeouts, their budgets in ms and host time in microseconds."""
        # A native wait backs off enough to miss hundreds of milliseconds
        # after a short UI update. Keep each probe native (strict, scoped,
        # and bounded even when the renderer is blocked). In a trace
        # keep the single call so a passing check shows no timed-out probes.
        if timeout_ms < 500 or self._tracing:
            if isinstance(locator, outcome_snapshot.Wake):
                self._wait_for_node(locator, state, timeout_ms)
            elif state == "hidden":
                pw_expect(locator).to_be_hidden(timeout=timeout_ms)
            else:
                locator.wait_for(state=state, timeout=timeout_ms)
            return (0, 0, 0)
        started = time.monotonic()
        deadline = started + timeout_ms / 1000
        remaining = timeout_ms
        # Frequent reads for immediate feedback, then a wider window for
        # debounced and server-driven UI. Bound the total number of calls.
        plain = state == "visible" and not outcome
        fixed = (
            plain
            and not isinstance(locator, outcome_snapshot.Wake)
            and has_fixed_visibility_backoff(locator)
        )
        if plain and not text:
            windows: tuple[int, ...] = _FIXED_VISIBLE_WINDOWS if fixed else _VISIBILITY_WINDOWS
        elif not text:
            windows = _OUTCOME_WINDOWS if outcome else _SHORT_WINDOWS
        elif plain and (row_text or first_text):
            # Avoid a 15 ms interruption during the first document lookup or
            # while resolving a row. All probes draw on the same host budget.
            prefix = _ROW_TEXT_WINDOWS if row_text else (99, 99, 102, 250)
            windows = (
                prefix
                + _SHORT_WINDOWS[4:]
                + (_FIXED_BACKOFF_WINDOWS if fixed else _LONG_VISIBILITY_WINDOWS)
            )
        elif plain and _EARLY_TEXT_WINDOWS is _DEFAULT_TEXT_PREFIX:
            windows = _FIXED_TEXT_WINDOWS if fixed else _TEXT_WINDOWS
        else:
            # The paired text experiment can override only the early probes.
            tail = (_FIXED_BACKOFF_WINDOWS if fixed else _LONG_VISIBILITY_WINDOWS) if plain else ()
            short = _OUTCOME_WINDOWS if outcome else _SHORT_WINDOWS
            windows = _EARLY_TEXT_WINDOWS + short[1:] + tail
        probes = (0, 0, 0)
        for window in windows:
            if remaining <= window or (window == _LONG_VISIBILITY_MS and remaining < 2500):
                break
            try:
                self._wait_for_node(locator, state, window, text=text)
                return probes
            except PlaywrightTimeoutError:
                # Only a probe timeout is expected. All other errors
                # (including strictness and a closed page) propagate at once.
                last_timeout = time.monotonic()
                remaining = math.ceil((deadline - last_timeout) * 1000)
                if remaining <= 0:
                    raise
                if plain or state == "hidden":
                    # Reuse the deadline clock. A match returns immediately so
                    # no metric calculation precedes the final deadline check.
                    probes = (
                        probes[0] + 1,
                        probes[1] + window,
                        round((last_timeout - started) * 1_000_000),
                    )
        self._wait_for_node(locator, state, remaining, text=text)
        return probes

    def expect_text(
        self, target: Target, text: str, timeout_ms: int | None = None, *, exact: bool = True
    ) -> None:
        # Exact by default, for the reason already written into `Target`: loose
        # matching on an identity value is a silent hazard. Here it is worse than on
        # a locator, because the failure mode is a *passing* assertion — "the
        # counter shows 4" held against 48, 45 and 14 alike, and a benchmark run
        # caught it racing a transient value on its way to the right one. Pass
        # exact=False where the element genuinely carries surrounding text.
        with self._timed(
            "expect_text", f"{target.describe()} {'==' if exact else '~'} {text!r}"
        ) as record:
            budget = timeout_ms or self.timeout_ms
            deadline = time.monotonic() + budget / 1000
            try:
                source = self._locate(target)
                locator = text_candidate(source, text, exact=exact)
                combined = text_collection(self._scope, target, locator, text, exact)
                if combined is not None:
                    row = (
                        target.kind == "css"
                        and self._scope is self._page
                        and target.within is None
                        and target.nth is None
                        and outcome_snapshot.row_parts(target.value) is not None
                        and is_scan_css(source, target.value)
                    )
                    # Only a scheduling hint. A prior check or action changes
                    # the last wait, and clearing the ledger restores defaults.
                    first = (
                        target.kind == "testid"
                        and self._scope is self._page
                        and target.within is None
                        and target.nth is None
                        and len(self._waits) >= 2
                        and self._waits[-1]["op"] == "wait_until_rendered(skipped)"
                        and self._waits[-2]["op"] == "goto"
                        and self._waits[-2]["ok"]
                        and is_default_test_id(source, target.value)
                    )
                    remaining = self._remaining_read_budget(deadline, budget, "rendered text")
                    probes = self._wait_for_visibility(
                        combined, remaining, text=True, row_text=row, first_text=first
                    )
                    if budget and _late_confirmation(record, budget, deadline, time.monotonic()):
                        raise PlaywrightTimeoutError("late rendered text")
                    if probes is not None:
                        record["text_probes"] = probes
                    return
                # Wrappers and raw frame transitions keep the two-stage read.
                self._wait_for_visibility(
                    locator,
                    self._remaining_read_budget(deadline, budget, "text candidate"),
                    text=True,
                )
                # A visible box can contain a hidden success message. Keep
                # strictness above, then resolve the full locator again with
                # both text layout and visibility under the same deadline.
                rendered = visible_only(locator.locator(rendered_text(text, exact)))
                remaining = self._remaining_read_budget(deadline, budget, "rendered text")
                # The text may be present before its layout is visible.
                # Bound native backoff on this same strict selector too.
                if remaining < 500 or self._tracing:
                    rendered.get_attribute("", timeout=remaining)
                else:
                    self._wait_for_visibility(rendered, remaining, state="attached")
                if budget and _late_confirmation(record, budget, deadline, time.monotonic()):
                    raise PlaywrightTimeoutError("late rendered text")
            except PlaywrightTimeoutError as exc:
                # A completed wait for text that never appeared is the product
                # disagreeing with the test, exactly as in expect_visible; reports
                # must not file it as an environment failure.
                raise AssertionError(
                    f"expected text {text!r} {'exactly' if exact else 'within'} "
                    f"{target.describe()}, which did not appear"
                ) from exc

    def expect_table(
        self, target: Target, columns: list[int], rows: list[list[str]], timeout_ms: int
    ) -> dict[str, Any]:
        """Check the complete table body, including exact multiplicities, in one sample."""
        with self._timed("expect_table", target.describe()) as record:
            deadline = time.monotonic() + timeout_ms / 1000
            page = self._require_page()
            scan = table.build_scan(self._scope or page, self._locate(target), columns, rows)
            try:
                snapshot = table.sample(page, scan, deadline)
            except AssertionError:
                record["condition"] = "mismatch"
                raise
            if (
                not self._valid_fingerprint(snapshot)
                or snapshot["tag"] != "table"
                or snapshot["text"] != ""
            ):
                raise RuntimeError("invalid table snapshot")
            record["condition"] = "matched"
            return snapshot

    def observe_together(
        self, row: Target, checks: list[RowCheck], timeout_ms: int
    ) -> list[str | None]:
        """One coherent sample with one result per field, in declaration order."""
        from .row import build_scan, sample

        with self._timed("observe_together", f"{len(checks)} checks") as record:
            deadline = time.monotonic() + timeout_ms / 1000
            page = self._require_page()
            keys = dict.fromkeys(check.target for check in checks)
            children = {target: self._locate(target) for target in keys}
            positions = {target: i for i, target in enumerate(keys, 1)}
            scan = build_scan(self._scope or page, self._locate(row), children, checks)
            count_index = next(
                (i for i, c in enumerate(checks) if c.method == "expect_count"), None
            )
            results = sample(
                page,
                scan,
                [positions[c.target] for c in checks],
                deadline,
                counted=count_index is not None,
                count_index=count_index,
                record=record,
            )
            # A second row can be empty, leaving exactly one matching child.
            # A field cannot prove which row it belongs to in that case.
            if not any(results):
                record["condition"] = "matched"
                return results
            record["condition"] = "ambiguous" if "ambiguous" in results else "mismatch"
            for check, reason in zip(checks, results, strict=True):
                if check.method == "expect_count" and reason:
                    prefix = check.target.value + " "
                    for i, field in enumerate(checks):
                        if field.target.value.startswith(prefix):
                            results[i] = reason
            return results

    def expect_unique_text(
        self, target: Target, text: str, timeout_ms: int | None = None, *, exact: bool = True
    ) -> None:
        """Check rendered text and every unfiltered address in the same selector query."""
        with self._timed(
            "expect_text", f"unique {target.describe()} {'==' if exact else '~'} {text!r}"
        ) as record:
            budget = timeout_ms or self.timeout_ms
            deadline = time.monotonic() + budget / 1000
            try:
                candidate = text_candidate(self._locate(target, unique_depth=0), text, exact=exact)
                rendered = visible_only(candidate.locator(rendered_text(text, exact)))
                # Both arms resolve synchronously in the same live frame.
                # The first resets the guard and returns no nodes. The second
                # walks the actual address only once, checking each scope.
                scope = self._scope or self._require_page()
                result = scope.locator("testence_rendered=begin").or_(rendered)
                remaining = self._remaining_read_budget(deadline, budget, "unique text")
                if remaining < 500 or self._tracing:
                    result.get_attribute("", timeout=remaining)
                    probes = (0, 0, 0)
                else:
                    probes = self._wait_for_visibility(result, remaining, text=True)
                if budget and _late_confirmation(record, budget, deadline, time.monotonic()):
                    raise PlaywrightTimeoutError("late unique text")
                if probes is not None:
                    record["text_probes"] = probes
            except PlaywrightTimeoutError as exc:
                raise AssertionError(
                    f"expected text {text!r} {'exactly' if exact else 'within'} "
                    f"unique {target.describe()}, which did not appear"
                ) from exc

    def expect_visible(self, target: Target, timeout_ms: int | None = None) -> None:
        with self._timed("expect_visible", target.describe()) as record:
            budget = timeout_ms or self.timeout_ms
            deadline = time.monotonic() + budget / 1000
            try:
                locator = self._locate(target)
                probes = self._wait_for_visibility(
                    locator, self._remaining_read_budget(deadline, budget, "visibility")
                )
            except PlaywrightTimeoutError as exc:
                raise AssertionError(f"target did not become visible: {target.describe()}") from exc
            # The driver may deliver its first match after the requested timeout.
            if budget > 0 and _late_confirmation(record, budget, deadline, time.monotonic()):
                raise AssertionError(
                    f"expect_visible {target.describe()}: no confirmation within {budget} ms"
                ) from PlaywrightTimeoutError("late visibility confirmation")
            if probes is not None:
                record["visibility_probes"] = probes

    def expect_settled(self, target: Target, timeout_ms: int | None = None) -> None:
        """Wait until the target stops moving and lies wholly inside the viewport.

        Settled means the same ``getBoundingClientRect`` in two consecutive animation
        frames, inside the viewport: a drawer still sliding in, or a panel mid-way
        through its transition, measures a size it never keeps. Count frames in
        the page and check delivery against the original host deadline.
        """
        self._settle_target(target, timeout_ms or self.timeout_ms)

    def _settle_target(
        self, target: Target, timeout: int, *, transfer: ExitStack | None = None
    ) -> tuple[Locator, ElementHandle, dict[str, float]] | None:
        with self._timed("expect_settled", target.describe()) as record:
            deadline = time.monotonic() + timeout / 1000
            locator = self._locate(target)
            failure = f"{target.describe()} did not settle within {timeout} ms"
            page = self._page
            selector = page_selector(page, locator)
            element = None
            try:
                remaining = self._remaining_read_budget(deadline, timeout, "visibility")
                if selector is not None and page is not None:
                    # Locator.wait_for discards this same visible handle.
                    element = page.wait_for_selector(
                        selector, state="visible", strict=True, timeout=remaining
                    )
                    if element is None:
                        raise PlaywrightError("visible wait returned no element")
                else:
                    locator.wait_for(state="visible", timeout=remaining)
            except PlaywrightTimeoutError as exc:
                raise AssertionError(f"{failure}: target did not become visible") from exc
            try:
                if element is None:
                    remaining = self._remaining_read_budget(deadline, timeout, "settled box")
                    element = locator.element_handle(timeout=remaining)
                    remaining = self._remaining_read_budget(deadline, timeout, "animation frames")
                    result = element.evaluate(_SETTLED_JS, remaining)
                else:
                    remaining = self._remaining_read_budget(deadline, timeout, "animation frames")
                    result = locator.evaluate_all(_SETTLED_MATCH_JS, [element, remaining])
                received = time.monotonic()
                if not isinstance(result, dict) or type(result.get("ok")) is not bool:
                    raise AssertionError(f"{failure}: invalid frame confirmation")
                if result["ok"]:
                    frames = result.get("frames")
                    if type(frames) is not int or frames < 2:
                        raise AssertionError(f"{failure}: invalid frame confirmation")
                    if timeout > 0 and _late_confirmation(record, timeout, deadline, received):
                        raise PlaywrightTimeoutError("late settled box confirmation")
                if transfer is not None and selector is not None and result.get("ok") is True:
                    # Hand ownership to this one measurement. The outer stack
                    # also handles errors while closing the timing record.
                    sample = (locator, element, _box(result["rect"]))
                    transfer.callback(element.dispose)
                    element = None
                    return sample
            except PlaywrightTimeoutError as exc:
                raise AssertionError(failure) from exc
            finally:
                # A cleanup timeout is a transport failure, not a moving box.
                if element is not None:
                    element.dispose()
            if result.get("ok") is not True:
                if result.get("reason") == "ambiguous":
                    raise AssertionError(
                        f"multiple elements match {target.describe()} after visibility"
                    )
                if result.get("reason") == "replaced":
                    raise AssertionError(
                        f"{target.describe()} disappeared or changed after visibility"
                    )
                rect = result.get("rect")
                viewport = result.get("viewport")
                if not isinstance(rect, dict) or not isinstance(viewport, dict):
                    raise AssertionError(f"{failure}: invalid frame diagnostics")
                where = (
                    f"last box x={rect.get('x')} y={rect.get('y')} "
                    f"w={rect.get('width')} h={rect.get('height')} in a "
                    f"{viewport.get('width')}x{viewport.get('height')} viewport"
                )
                reason = {
                    "moving": "it was still moving",
                    "hidden": "it was hidden",
                    "outside": "it was not wholly inside the viewport; scroll it into view",
                    "frames": "the page painted fewer than two animation frames",
                    "late": "the last frame arrived too late",
                }.get(str(result.get("reason")), str(result.get("reason")))
                raise AssertionError(f"{failure}: {reason} ({where})")
            return None

    # -- state assertions ---------------------------------------------------
    #
    # Each is one observation: it waits until the state holds or
    # the timeout ends, and a completed wait that never saw the state raises
    # AssertionError — the product disagreeing, reported as ``failed``, never as an
    # environment failure (the rule expect_text and expect_visible follow).

    def _assert_state(
        self,
        op: str,
        detail: str,
        timeout_ms: int,
        check: Callable[[float], _StateProbes | tuple[int, int, int] | None],
        *,
        visible_field: bool = False,
    ) -> None:
        with self._timed(op, detail) as record:
            deadline = time.monotonic() + timeout_ms / 1000
            try:
                probes = check(deadline)
            except AssertionError as exc:
                # Playwright appends its call log; the first lines carry the verdict.
                lines = [line for line in str(exc).splitlines() if line.strip()]
                summary = "; ".join(lines[:3]) if lines else type(exc).__name__
                raise AssertionError(f"{op} {detail}: {summary}") from exc
            # A native expectation can finish its first read on an occupied
            # renderer after the requested timeout. Only timely replies count.
            if timeout_ms > 0 and _late_confirmation(
                record, timeout_ms, deadline, time.monotonic()
            ):
                raise AssertionError(f"{op} {detail}: no confirmation within {timeout_ms} ms")
            if op == "expect_hidden" and probes is not None:
                record["hidden_probes"] = probes
            elif probes is not None:
                record["field_probes" if visible_field else "state_probes"] = probes

    def expect_hidden(self, target: Target, timeout_ms: int | None = None) -> None:
        timeout = timeout_ms or self.timeout_ms

        def check(deadline: float) -> tuple[int, int, int]:
            try:
                locator = self._locate(target)
                remaining = self._remaining_read_budget(deadline, timeout, "hidden")
                return self._wait_for_visibility(locator, remaining, "hidden")
            except PlaywrightTimeoutError as exc:
                raise AssertionError(f"target did not become hidden within {timeout} ms") from exc
            except PlaywrightError as exc:
                # Match to_be_hidden's assertion verdict for an ambiguous locator.
                if "strict mode violation:" in str(exc):
                    raise AssertionError(str(exc)) from exc
                raise

        self._assert_state("expect_hidden", target.describe(), timeout, check)

    def expect_value(self, target: Target, value: str, timeout_ms: int | None = None) -> None:
        timeout = timeout_ms or self.timeout_ms

        def check(deadline: float) -> _StateProbes:
            locator = self._locate(target)
            return self._wait_for_state(
                timeout,
                deadline,
                f"value did not match within {timeout} ms",
                lambda ms: locator.input_value(timeout=ms) == value,
                lambda ms: pw_expect(locator).to_have_value(value, timeout=ms),
            )

        self._assert_state(
            "expect_value",
            target.describe(),
            timeout,
            check,
        )

    # One snapshot per poll. A separate visibility check can refer to an earlier
    # field and allow a hidden replacement to supply the value. Only a verdict
    # and optionally a text-free fingerprint cross back, never the field contents.
    _VISIBLE_VALUE = """(nodes, expected) => {
        if (nodes.length !== 1) return nodes.length ? "ambiguous" : "missing";
        // Script-level declarations can shadow browser constructors. Use the
        // window's interfaces, including for fields with own geometry methods.
        const {Element, Node, Object, HTMLInputElement, HTMLTextAreaElement,
               HTMLSelectElement} = window;
        const el = nodes[0];
        const native = (node, proto, key) =>
            Object.getOwnPropertyDescriptor(proto, key).get.call(node);
        const visible = node => {
            const box = Element.prototype.getBoundingClientRect.call(node);
            return native(node, Node.prototype, "isConnected") &&
                box.width > 0 && box.height > 0 &&
                Element.prototype.checkVisibility.call(node, {
                    opacityProperty:true, visibilityProperty:true
                });
        };
        if (native(el, Node.prototype, "ownerDocument") !== document || !visible(el))
            return "hidden";
        for (let win = window; win !== win.top; win = win.parent) {
            const frame = win.frameElement;
            if (!frame) return "unknown frame";
            if (!visible(frame)) return "hidden frame";
        }
        // A controlled component can install an own value getter. Inspect the
        // native control state rather than a view-model's shadow property.
        const read = (proto, key) => native(el, proto, key);
        let proto;
        if (el instanceof HTMLInputElement) {
            proto = HTMLInputElement.prototype;
            if (["radio","checkbox","file","button","image","submit","reset","hidden"]
                    .includes(read(proto,"type"))) return "unsupported";
        } else if (el instanceof HTMLTextAreaElement) {
            proto = HTMLTextAreaElement.prototype;
        } else if (el instanceof HTMLSelectElement) {
            proto = HTMLSelectElement.prototype;
            if (read(proto,"multiple")) return "unsupported";
        } else return "unsupported";
        return read(proto,"value") === expected ? "matched" : "different";
    }"""

    # evaluate_all resolves its array before invoking the callback. A still-connected
    # input can gain a duplicate or lose its selector in between. For an exact
    # data-testid, resolve every open root and check the value in one browser task.
    # Neither the test ID nor the expected value is part of the script text.
    _TEST_ID_QUERY = """([id, expected]) => {
        const {Document, DocumentFragment, Element, Object} = window;
        const shadow = Object.getOwnPropertyDescriptor(Element.prototype, "shadowRoot").get;
        const roots = [document];
        const nodes = [];
        while (roots.length) {
            const root = roots.pop();
            const api = root === document ? Document.prototype : DocumentFragment.prototype;
            for (const el of api.querySelectorAll.call(root, "[data-testid]")) {
                if (Element.prototype.getAttribute.call(el, "data-testid") !== id) continue;
                if (nodes.length) return "ambiguous";
                nodes.push(el);
            }
            for (const el of api.querySelectorAll.call(root, "*")) {
                const child = shadow.call(el);
                if (child) roots.push(child);
            }
        }
        return (__CHECK__)(nodes, expected);
    }"""

    # A CSS scope is a strict ancestor. A host in that scope makes the
    # whole shadow tree eligible. Visit each root once even for nested
    # matching containers, as Playwright deduplicates their descendants.
    _CSS_QUERY = """([selector, scope, expected]) => {
        const {Document, DocumentFragment, Element, Node, Object} = window;
        const shadow = Object.getOwnPropertyDescriptor(Element.prototype, "shadowRoot").get;
        const parent = Object.getOwnPropertyDescriptor(Node.prototype, "parentElement").get;
        const inside = el => el && Element.prototype.closest.call(el, scope);
        const roots = [[document, !scope]];
        const nodes = [];
        while (roots.length) {
            const [root, scoped] = roots.pop();
            const api = root === document ? Document.prototype : DocumentFragment.prototype;
            for (const el of api.querySelectorAll.call(root, selector)) {
                if (!scoped && !inside(parent.call(el))) continue;
                if (nodes.length) return "ambiguous";
                nodes.push(el);
            }
            for (const el of api.querySelectorAll.call(root, "*")) {
                const child = shadow.call(el);
                if (child) roots.push([child, scoped || !!inside(el)]);
            }
        }
        return (__CHECK__)(nodes, expected);
    }"""

    def expect_visible_value(
        self, target: Target, value: str, timeout_ms: int | None = None
    ) -> None:
        """Check exact value and visibility together, preserving strict locator semantics."""
        timeout = timeout_ms or self.timeout_ms
        sample = field_sample.get()
        if (
            sample is not None
            and sample.engine is self
            and sample.target is target
            and not self._tracing
            # Preserve custom diagnostics and adapters that wrap the hook.
            and getattr(self.element_fingerprint, "__func__", None)
            is PlaywrightCdpEngine.element_fingerprint
        ):
            script = self._VISIBLE_VALUE_SAMPLE
        else:
            sample = None
            script = self._VISIBLE_VALUE

        def check(deadline: float) -> _StateProbes:
            locator = self._locate(target)
            main = self._scope is self._page and target.nth is None
            scope = target.within
            direct = (
                main
                and target.kind == "testid"
                and scope is None
                and is_default_test_id(locator, target.value)
            )
            css = (
                main
                and target.kind == "css"
                and (
                    scope is None
                    or (scope.kind == "css" and scope.nth is None and scope.within is None)
                )
                and is_field_css(locator, target.value, scope.value if scope else None)
            )
            index = pauses = 0
            paused = 0.0
            status = "no observation"
            while True:
                # evaluate_all has no timeout. Never start a new round trip
                # after lookup or the previous browser pause consumed the budget.
                before = time.monotonic()
                if timeout > 0 and before >= deadline:
                    raise AssertionError(f"visible field value not confirmed ({status})")
                if direct:
                    result = self._require_page().evaluate(
                        self._VISIBLE_TEST_ID_SAMPLE if sample else self._VISIBLE_TEST_ID_VALUE,
                        [target.value, value],
                    )
                elif css:
                    result = self._require_page().evaluate(
                        self._VISIBLE_CSS_SAMPLE if sample else self._VISIBLE_CSS_VALUE,
                        [target.value, scope.value if scope else None, value],
                    )
                else:
                    result = locator.evaluate_all(script, value)
                if (
                    sample is not None
                    and isinstance(result, list)
                    and len(result) == 2
                    and result[0] == "matched"
                ):
                    sample.snapshot = self._field_fingerprint(result[1], locator, target)
                    break
                if result == "matched" and sample is None:
                    break
                if result not in (
                    "ambiguous",
                    "unsupported",
                    "unknown frame",
                    "hidden frame",
                    "hidden",
                    "missing",
                    "different",
                ):
                    raise RuntimeError("invalid visible field observation")
                status = result
                if status == "ambiguous":
                    raise AssertionError("multiple controls match the target")
                if status == "unsupported":
                    raise AssertionError("expected an input, textarea or single-select control")
                if status == "unknown frame":
                    raise RuntimeError(f"cannot verify field value ({status})")
                now = time.monotonic()
                remaining = (deadline - now) * 1000
                if remaining <= 0:
                    raise AssertionError(f"visible field value not confirmed ({status})")
                # The read itself already yielded to Playwright's dispatcher.
                pause = _field_pause_ms(index, (now - before) * 1000)
                if pause > 0:
                    self._require_page().wait_for_timeout(min(remaining, pause))
                    pauses += 1
                    paused += time.monotonic() - now
                index += 1
            return _StateProbes(index, 0, pauses, round(paused * 1e6), 0)

        self._assert_state("expect_value", target.describe(), timeout, check, visible_field=True)

    def _field_fingerprint(self, value: Any, locator: Locator, target: Target) -> dict[str, Any]:
        if value is False:
            return FingerprintFailure()
        if value is None:
            return {}
        if not valid_field_fingerprint(value) or (
            target.kind == "testid"
            and is_default_test_id(locator, target.value)
            and value["testid"] != target.value
        ):
            return FingerprintFailure(invalid=True)
        return value

    def input_value(self, target: Target) -> str:
        with self._timed("input_value", target.describe()):
            return self._locate(target).input_value(timeout=self.timeout_ms)

    def preexisting_outcomes(self, outcomes: dict[str, Target]) -> list[str]:
        """Check the precondition once across independent top-level test IDs."""
        if (
            self._tracing
            or self._scope is not self._page
            or len(outcomes) < 6
            or not all(
                t.kind == "testid" and t.within is None and t.nth is None for t in outcomes.values()
            )
        ):
            return self.visible_outcomes(outcomes)
        # A match signals either visibility or a second node, even if both
        # are hidden. Never let a transient signal clear the way for a click.
        bound = outcome_snapshot.Bindings(self._scope, tuple(outcomes.items()))
        probe = self._outcome_probe(outcomes)
        bound.validate(self._scope, outcomes)
        count = probe.count()
        bound.validate(self._scope, outcomes)
        if not count:
            return []
        existing = self.visible_outcomes(outcomes)
        if not existing:
            raise AssertionError("outcome changed during the pre-action check")
        return existing

    def _outcome_scope(self, outcomes: dict[str, Target]) -> Page | FrameLocator | None:
        if (
            self._pw is not None
            and self._page is not None
            and self._scope is not None
            and len(outcomes) > 1
            and all(outcome_snapshot.supports_outcome(t) for t in outcomes.values())
        ):
            return self._scope
        return None

    def visible_outcomes(
        self,
        outcomes: dict[str, Target],
        *,
        deadline: float | None = None,
        _query: outcome_snapshot.Query | None = None,
    ) -> list[str]:
        if _query is None:
            scope = self._outcome_scope(outcomes)
            if scope is not None:
                _query = outcome_snapshot.prepare(scope, outcomes, self._locate, signal=False)
        if _query is not None:
            # A reused locator must still honor deferred rendering and stay
            # on its declared scope, even across a synchronous callback.
            if self._render_due:
                self.flush_render_probe()
            _query.validate(self._scope, outcomes)
            visible, duplicate = outcome_snapshot.snapshot(_query, self.timeout_ms, deadline)
            _query.validate(self._scope, outcomes)
            if duplicate is not None:
                name, target = _query.bindings[duplicate]
                raise AssertionError(
                    f"outcome {name!r} is ambiguous: {self.describe_matches(target)}"
                )
            return [_query.bindings[i][0] for i in visible]
        # Iterate a fixed declaration even if a callback edits the caller's
        # dict. Check scope between reads and the full binding once per scan.
        bound = outcome_snapshot.Bindings(self._scope, tuple(outcomes.items()))
        found: list[str] = []
        for name, target in bound.bindings:
            try:
                # is_visible has no effective timeout. Do not start another
                # lookup or dispatch a read after a deferred render consumed
                # the budget. A partial scan can veto success, never prove it.
                if deadline is not None and time.monotonic() >= deadline:
                    break
                locator = self._locate(target)
                bound.validate_scope(self._scope)
                if deadline is not None and time.monotonic() >= deadline:
                    break
                # Strict even with one visible and one hidden match. Reading
                # the count first would query a different instant in the DOM.
                if locator.is_visible():
                    found.append(name)
                bound.validate_scope(self._scope)
            except PlaywrightError as exc:
                bound.validate(self._scope, outcomes)
                if "strict mode violation" not in str(exc):
                    raise
                raise AssertionError(
                    f"outcome {name!r} is ambiguous: {self.describe_matches(target)}"
                ) from exc
        else:
            bound.validate(self._scope, outcomes)
            return found
        bound.validate(self._scope, outcomes)
        if len(found) > 1:
            raise AssertionError(f"conflicting outcomes visible: {found}")
        raise PlaywrightTimeoutError("no time left for outcome scan")

    def _outcome_probe(self, outcomes: dict[str, Target]) -> Locator:
        # Wake up on a visible result OR a duplicate, even two hidden ones.
        # The first match is only a signal. It never picks the winner.
        wake: Locator | None = None
        for target in tuple(outcomes.values()):
            locator = self._locate(target)
            # Use the same native visibility predicate as the strict snapshot.
            # Keep the second-match arm on the original, unfiltered locator.
            ready = visible_only(locator).or_(locator.nth(1))
            wake = ready if wake is None else wake.or_(ready)
        assert wake is not None  # wait_for_outcome requires at least one target
        return wake.first

    def wait_for_outcome(self, outcomes: dict[str, Target], timeout_ms: int) -> str:
        deadline = time.monotonic() + timeout_ms / 1000
        with self._timed("wait_for_outcome"):
            # A single traced wait can back off for 500 ms and skip a
            # transient conflict. Keep full scans in traces without
            # recording timed-out probes for a successful action.
            if not outcomes:
                raise ValueError("at least one outcome is required")
            signal: Locator | outcome_snapshot.Wake | None = None
            query = None
            bound: outcome_snapshot.Bindings
            scope = self._outcome_scope(outcomes)
            if scope is not None:
                query = outcome_snapshot.prepare(
                    scope, outcomes, self._locate, signal=not self._tracing
                )
                query.validate(self._scope, outcomes)
                bound = query
                if query.signal is not None:
                    signal = outcome_snapshot.Wake(query.signal)
            else:
                bound = outcome_snapshot.Bindings(self._scope, tuple(outcomes.items()))
                if not self._tracing:
                    signal = self._outcome_probe(outcomes)
                    bound.validate(self._scope, outcomes)
            while (remaining := deadline - time.monotonic()) > 0:
                if signal is not None:
                    # Stay inside the short windows of _wait_for_visibility
                    # even when the action has a much longer deadline.
                    window = min(2000, math.ceil(remaining * 1000))
                    try:
                        self._wait_for_visibility(signal, window, "attached", outcome=True)
                    except PlaywrightTimeoutError:
                        bound.validate(self._scope, outcomes)
                        continue
                    if query is None:
                        bound.validate(self._scope, outcomes)
                    if time.monotonic() >= deadline:
                        if query is not None:
                            query.validate(self._scope, outcomes)
                        if isinstance(signal, outcome_snapshot.Wake):
                            signal.check(list(outcomes))
                        break
                # A signal can disappear. Recheck every declared result
                # strictly, including different names for the same node.
                try:
                    if query is None:
                        found = self.visible_outcomes(outcomes, deadline=deadline)
                    else:
                        found = self.visible_outcomes(outcomes, deadline=deadline, _query=query)
                except PlaywrightError as exc:
                    bound.validate(self._scope, outcomes)
                    if isinstance(signal, outcome_snapshot.Wake):
                        try:
                            signal.check(list(outcomes))
                        except AssertionError as conflict:
                            raise conflict from exc
                    if not isinstance(exc, PlaywrightTimeoutError):
                        raise
                    break
                if isinstance(signal, outcome_snapshot.Wake):
                    signal.check(list(outcomes))
                if len(found) > 1:
                    raise AssertionError(f"conflicting outcomes visible: {found}")
                if found and time.monotonic() <= deadline:
                    return found[0]
                if signal is None and (now := time.monotonic()) < deadline:
                    self._poll_pause(now, 50, deadline)
                    bound.validate(self._scope, outcomes)
            raise AssertionError(
                f"outcome unobserved within {timeout_ms} ms; no silent rejection established"
            )

    def expect_count(self, target: Target, count: int, timeout_ms: int | None = None) -> None:
        timeout = timeout_ms or self.timeout_ms

        def check(deadline: float) -> None:
            locator = self._locate(target)
            # A native count may select the first of several matching frames.
            # Keep frame resolution strict even in a trace or short wait.
            native = self._scope is None and (timeout < 500 or self._tracing)
            if native or type(count) is not int or count < 0:
                ms = self._remaining_state_budget(deadline, timeout, "count")
                pw_expect(locator).to_have_count(count, timeout=ms)
                return
            try:
                if count:
                    # In one selector resolution, item N must exist and be last.
                    last = locator.nth(count - 1).and_(locator.last)
                    remaining = self._remaining_read_budget(deadline, timeout, "count")
                    self._wait_for_visibility(last, remaining, "attached")
                else:
                    first = locator.first
                    remaining = self._remaining_read_budget(deadline, timeout, "count")
                    self._wait_for_visibility(first, remaining, "detached")
            except PlaywrightTimeoutError as exc:
                raise AssertionError(f"count did not match within {timeout} ms") from exc
            except PlaywrightError as exc:
                # Match the native assertion for malformed selectors. Transport
                # errors, including a closed page, must still reach the caller.
                reason = (
                    str(exc)
                    .partition("\n")[0]
                    .removeprefix("Locator.wait_for: ")
                    .removeprefix("Locator.get_attribute: ")
                )
                if reason.startswith(
                    (
                        "Unexpected token ",
                        "Unknown engine ",
                        "SyntaxError: ",
                        "Error: Unknown attribute ",
                        "Error: Selector ",
                        "Error: strict mode violation:",
                    )
                ):
                    raise AssertionError(str(exc)) from exc
                raise

        self._assert_state("expect_count", f"{target.describe()} == {count}", timeout, check)

    def expect_enabled(
        self, target: Target, enabled: bool = True, timeout_ms: int | None = None
    ) -> None:
        timeout = timeout_ms or self.timeout_ms
        self._assert_state(
            "expect_enabled" if enabled else "expect_disabled",
            target.describe(),
            timeout,
            lambda deadline: self._wait_for_enabled(
                self._locate(target), enabled, timeout, deadline
            ),
        )

    def _wait_for_enabled(
        self, locator: Locator, enabled: bool, timeout_ms: int, deadline: float
    ) -> _StateProbes:
        state = "enabled" if enabled else "disabled"
        # A missing target never supplies evidence that the control is disabled.
        return self._wait_for_state(
            timeout_ms,
            deadline,
            f"target did not become {state} within {timeout_ms} ms",
            lambda ms: (
                locator.is_enabled(timeout=ms) if enabled else locator.is_disabled(timeout=ms)
            ),
            lambda ms: pw_expect(locator).to_be_enabled(enabled=enabled, timeout=ms),
            locator_errors_as_assertions=False,
        )

    def _remaining_state_budget(self, deadline: float, budget: int, phase: str) -> int:
        try:
            return self._remaining_read_budget(deadline, budget, phase)
        except PlaywrightTimeoutError as exc:
            raise AssertionError(f"no confirmation within {budget} ms") from exc

    def _poll_pause(self, observed: float, pause_ms: float, deadline: float) -> tuple[float, float]:
        """Return the requested ms and elapsed seconds of the Playwright call only."""
        wait = self._require_page().wait_for_timeout
        # Getting the page can flush a deferred render probe. Also account for
        # suspension between the previous read and dispatching this timer.
        start = time.monotonic()
        delay = min((deadline - start) * 1000, pause_ms - (start - observed) * 1000)
        if delay < 0.001:
            return 0.0, 0.0
        wait(delay)
        return delay, time.monotonic() - start

    def _wait_for_state(
        self,
        timeout_ms: int,
        deadline: float,
        failure: str,
        read: Callable[[int], bool],
        native: Callable[[int], None],
        *,
        locator_errors_as_assertions: bool = True,
    ) -> _StateProbes:
        """Check the same strict locator under one deadline, including driver time."""
        mismatches = timeouts = pauses = 0
        paused = 0.0
        remaining = self._remaining_state_budget(deadline, timeout_ms, "state")
        if timeout_ms >= 500 and not self._tracing:
            pending = False
            for gap in _ENABLED_POLL_MS:
                if remaining <= gap + 100 and not pending:
                    break
                before = time.monotonic()
                try:
                    if read(min(remaining, 100)) and time.monotonic() <= deadline:
                        return _StateProbes(mismatches, timeouts, pauses, round(paused * 1e6), 0)
                    mismatches += 1
                    pending = False
                except PlaywrightTimeoutError:
                    # The target may still be attaching or the renderer may
                    # be blocked. Never swallow a strictness or dispatch error.
                    timeouts += 1
                    pending = True
                except PlaywrightError as exc:
                    # Preserve the native expectation's verdict for an invalid
                    # element. Ignore locator text embedded in the call log.
                    reason = str(exc).partition("\n")[0].partition(": Error: ")[2]
                    if locator_errors_as_assertions and (
                        reason.startswith("strict mode violation:")
                        or reason == "Not a checkbox or radio button"
                        or reason == "Node is not an <input>, <textarea> or <select> element"
                    ):
                        raise AssertionError(str(exc)) from exc
                    raise
                now = time.monotonic()
                if now >= deadline:
                    raise AssertionError(failure)
                pause = min((deadline - now) * 1000, gap - (now - before) * 1000)
                if pause > 0:
                    pause_start = now
                    self._require_page().wait_for_timeout(pause)
                    now = time.monotonic()
                    pauses += 1
                    paused += now - pause_start
                remaining = math.ceil((deadline - now) * 1000)
                if remaining <= 0:
                    raise AssertionError(failure)
        # Preserve native diagnostics, one operation in traces and the long
        # tail for slow server responses without polling for the whole timeout.
        native(remaining)
        # Preserve the specific state diagnostic for a late native answer.
        if time.monotonic() > deadline:
            raise AssertionError(failure)
        return _StateProbes(mismatches, timeouts, pauses, round(paused * 1e6), 1)

    def expect_checked(
        self, target: Target, checked: bool = True, timeout_ms: int | None = None
    ) -> None:
        timeout = timeout_ms or self.timeout_ms

        def check(deadline: float) -> _StateProbes:
            locator = self._locate(target)
            return self._wait_for_state(
                timeout,
                deadline,
                f"checked state did not match within {timeout} ms",
                lambda ms: locator.is_checked(timeout=ms) is checked,
                lambda ms: pw_expect(locator).to_be_checked(checked=checked, timeout=ms),
            )

        self._assert_state(
            "expect_checked" if checked else "expect_unchecked",
            target.describe(),
            timeout,
            check,
        )

    def expect_attribute(
        self, target: Target, name: str, value: str, timeout_ms: int | None = None
    ) -> None:
        timeout = timeout_ms or self.timeout_ms

        def check(deadline: float) -> _StateProbes:
            locator = self._locate(target)
            return self._wait_for_state(
                timeout,
                deadline,
                f"attribute did not match within {timeout} ms",
                lambda ms: value is not None and locator.get_attribute(name, timeout=ms) == value,
                lambda ms: pw_expect(locator).to_have_attribute(name, value, timeout=ms),
            )

        self._assert_state(
            "expect_attribute",
            f"{target.describe()} [{name}] == {value!r}",
            timeout,
            check,
        )

    def expect_url(
        self,
        *,
        contains: str | None = None,
        equals: str | None = None,
        timeout_ms: int | None = None,
    ) -> None:
        """The page URL contains a fragment, or equals a URL (relative to base_url)."""
        if (contains is None) == (equals is None):
            raise ValueError("expect_url takes exactly one of contains= or equals=")
        timeout = timeout_ms or self.timeout_ms
        if equals is not None:
            expected: Any = (
                equals
                if _URL_SCHEME.match(equals) or not self.base_url
                else f"{self.base_url}{equals}"
            )
            detail = f"== {expected!r}"
        else:
            expected = re.compile(re.escape(str(contains)))
            detail = f"contains {contains!r}"

        self._assert_state(
            "expect_url",
            detail,
            timeout,
            lambda deadline: self._wait_for_url(expected, timeout, deadline),
        )

    def _wait_for_url(
        self, expected: str | re.Pattern[str], timeout_ms: int, deadline: float
    ) -> None:
        page = self._require_page()
        if timeout_ms < 500 or self._tracing:
            ms = self._remaining_state_budget(deadline, timeout_ms, "URL")
            pw_expect(page).to_have_url(expected, timeout=ms)
            return

        def budget() -> int:
            remaining = math.ceil((deadline - time.monotonic()) * 1000)
            if remaining <= 0:
                raise AssertionError(f"URL did not match within {timeout_ms} ms")
            return remaining

        def matches(url: str) -> bool:
            return (
                url == expected if isinstance(expected, str) else expected.search(url) is not None
            )

        # A navigation event can wake us early. Only a fresh native expectation
        # on the top-level page can confirm a match, even for the current URL.
        if not matches(page.url) and (event_budget := budget() - 150) > 0:
            try:
                page.wait_for_event(
                    "framenavigated",
                    predicate=lambda frame: frame == page.main_frame and matches(frame.url),
                    timeout=min(1500, event_budget),
                )
            except PlaywrightTimeoutError:
                pass

        # A native expectation's first read can outlive its timeout on a
        # blocked renderer. Wait for a bounded reply first. A document with
        # its root removed still has a URL, so either root state is valid.
        root = page.locator(":root").first
        state: Literal["attached", "detached"] = "attached"
        while True:
            try:
                self._wait_for_node(root, state, min(100, budget()))
                break
            except PlaywrightTimeoutError:
                state = "detached" if state == "attached" else "attached"
        pw_expect(page).to_have_url(expected, timeout=budget())

    def wait_while_visible(self, target: Target, timeout_ms: int | None = None) -> None:
        with self._timed("wait_while_visible", target.describe()):
            self._locate(target).wait_for(state="hidden", timeout=timeout_ms or self.timeout_ms)

    def wait_for_url_contains(self, fragment: str, timeout_ms: int | None = None) -> None:
        with self._timed("wait_for_url", fragment):
            self._require_page().wait_for_url(
                lambda url: fragment in url, timeout=timeout_ms or self.timeout_ms
            )

    # -- session -------------------------------------------------------------

    def cookies(self) -> list[dict[str, Any]]:
        if self._context is None:
            return []
        return [dict(c) for c in self._context.cookies()]

    def add_cookies(self, cookies: list[dict[str, Any]]) -> None:
        if self._context is None:
            raise RuntimeError("engine not started")
        self._context.add_cookies(cookies)  # type: ignore[arg-type]

    def set_extra_http_headers(self, headers: dict[str, str]) -> None:
        """Send ``headers`` with requests to the target's own origins only.

        They carry credentials: a bearer token or a Basic password. Set on the whole
        context, as Playwright's ``set_extra_http_headers`` does, they reached every
        origin the page loads from — a CDN, analytics, a font host. A route adds them
        only to ``base_url`` and ``credential_origins``, compared as ``ApiClient``
        compares origins.
        """
        if self._context is None:
            raise RuntimeError("engine not started")
        if not self._credential_origins():
            raise RuntimeError(
                "auth headers need base_url (or api_allowed_origins) to name the origin "
                "that may receive them"
            )
        self._extra_headers.update(headers)
        if self._headers_routed is not self._context:
            self._context.route("**/*", self._add_credentials)
            self._headers_routed = self._context

    def _credential_origins(self) -> set[tuple[str, str, int]]:
        from testence.api import UnsafeRequestTarget, _origin

        origins = set()
        for url in (self.base_url, *self.credential_origins):
            try:
                origins.add(_origin(url))
            except UnsafeRequestTarget:
                continue
        return origins

    def _add_credentials(self, route: Any, request: Any) -> None:
        from testence.api import UnsafeRequestTarget, _origin

        try:
            allowed = _origin(request.url) in self._credential_origins()
        except UnsafeRequestTarget:  # data:, blob:, chrome-extension: and the like
            allowed = False
        if allowed and self._extra_headers:
            route.fallback(headers={**request.headers, **self._extra_headers})
        else:
            route.fallback()

    def set_storage_item(self, key: str, value: str, *, session: bool = False) -> None:
        store = "sessionStorage" if session else "localStorage"
        page = self._require_page()
        script = f"([k, v]) => {store}.setItem(k, v)"
        if page.url in ("about:blank", ""):
            # Nothing loaded yet: schedule for every future document instead of
            # failing — token-based auth is normally set up before first navigation.
            page.add_init_script(f"{store}.setItem({key!r}, {value!r})")
            return
        page.evaluate(script, [key, value])

    def storage_snapshot(self) -> dict[str, str]:
        page = self._require_page()
        if page.url in ("about:blank", ""):
            return {}
        try:
            return page.evaluate("() => Object.fromEntries(Object.entries(localStorage))")
        except Exception:  # noqa: BLE001 - browser evidence is best-effort
            return {}

    def storage_item(self, key: str, *, session: bool = False) -> str | None:
        """One value of the page's ``localStorage`` (or ``sessionStorage``), or None."""
        page = self._require_page()
        if page.url in ("about:blank", ""):
            return None
        area = "sessionStorage" if session else "localStorage"
        try:
            value = page.evaluate(f"key => {area}.getItem(key)", key)
        except Exception:  # noqa: BLE001 - a page without storage has no item
            return None
        return value if isinstance(value, str) else None

    def storage_keys(self, *, session: bool = False) -> list[str]:
        page = self._require_page()
        if page.url in ("about:blank", ""):
            return []
        area = "sessionStorage" if session else "localStorage"
        try:
            return sorted(page.evaluate(f"() => Object.keys({area})"))
        except Exception:  # noqa: BLE001
            return []

    def wait_for_request(
        self,
        url_contains: str,
        *,
        method: str | None = None,
        since: int = 0,
        timeout_ms: int | None = None,
    ) -> bool:
        """Poll the capture buffer, which already records every API call from the
        first moment of the test — so a request that fired before this call was
        made still counts.

        ``method`` filters on the HTTP verb, and it exists because the obvious
        call did the wrong thing silently: ``wait_for_request("POST")`` searched
        the *URL* for the literal string "POST", never matched, burned the whole
        budget, and made ``assert not sent`` pass for the wrong reason. Four call
        sites in this repo did exactly that. Passing a verb as the URL fragment is
        now a loud error rather than a quiet false negative.
        """
        budget = self.timeout_ms if timeout_ms is None else timeout_ms
        validate_network_wait("wait_for_request", url_contains, method, budget)
        if type(since) is not int or not 0 <= since <= len(self._net):
            raise ValueError("invalid network capture position")
        page = self._require_page()
        wanted = method.upper() if method else None
        deadline = time.monotonic() + budget / 1000
        with self._timed("wait_for_request", f"{method or 'ANY'} {url_contains}"):
            start = since
            while True:
                stop = len(self._net)
                for index in range(since, stop):
                    record = self._net[index]
                    if url_contains in record.url and (wanted is None or record.method == wanted):
                        return True
                if self.network_incomplete_since(start):
                    raise NetworkCaptureError("network capture lost requests; absence is unknown")
                since = stop
                remaining = (deadline - time.monotonic()) * 1000
                if remaining <= 0:
                    return False
                page.wait_for_timeout(min(_POLL_MS, remaining))

    @property
    def network_body_blocker(self) -> str | None:
        """Report a policy that rules out every nonempty body before an action."""
        if not self.capture_network_bodies:
            return "network_bodies"
        if self.body_cap_bytes == 0:
            return "body_cap_bytes"
        if not self.admitted_body_content_types:
            return "body_content_types"
        return None

    def net_mark(self) -> int:
        return len(self._net)

    def network_incomplete_since(self, since: int) -> bool:
        # A dropped record doesn't advance the integer mark. When a mark and
        # a loss share a position, their order is unknown. Fail closed.
        return self._last_network_drop >= 0 and self._last_network_drop >= since

    def wait_for_response(
        self,
        url_contains: str,
        *,
        method: str | None = None,
        since: int = 0,
        timeout_ms: int | None = None,
        predicate: Callable[[NetRecord], bool] | None = None,
    ) -> NetRecord | None:
        """Wait for a completed response — see the protocol docstring.

        Scans the same capture buffer as ``wait_for_request`` (so a response that
        landed before the call still counts), but insists on ``status`` being set:
        a request that has been *sent* is not yet an outcome.

        Stops early on a matching request the browser *aborted*: no response will
        ever arrive for it, so waiting out the budget only delays the report. The
        ledger detail records it, and the caller gets ``None`` — which for an
        aborted mutation means "the server may well have applied it, ask an
        oracle", not "nothing happened".
        """
        budget = self.timeout_ms if timeout_ms is None else timeout_ms
        validate_network_wait("wait_for_response", url_contains, method, budget)
        if type(since) is not int or not 0 <= since <= len(self._net):
            raise ValueError("invalid network capture position")
        wanted = method.upper() if method else None
        aborted: str | None = None
        generation = self.network_generation
        start = since
        watched: list[NetRecord] = []

        with self._timed("wait_for_response", f"{method or 'ANY'} {url_contains}") as timing:
            deadline = time.monotonic() + budget / 1000
            page = self._require_page()
            while generation == self.network_generation:
                stop = len(self._net)
                # Revisit live candidates before scanning new arrivals. Freeze
                # both limits so a callback cannot extend its own scan.
                prior = len(watched)
                index = 0
                while index < prior or since < stop:
                    if index < prior:
                        record = watched[index]
                        index += 1
                    else:
                        record = self._net[since]
                        since += 1
                        if url_contains not in record.url or (
                            wanted is not None and record.method != wanted
                        ):
                            continue
                        watched.append(record)
                    if predicate is not None:
                        if time.monotonic() > deadline:
                            break
                        matches = predicate(record)
                        if generation != self.network_generation:
                            break
                        if not matches:
                            continue
                    if record.status is not None:
                        # The complete body and predicate must be confirmed
                        # within budget, even on the first buffered match.
                        if time.monotonic() <= deadline:
                            return record
                        break
                    if record.failure:
                        aborted = record.failure
                if generation != self.network_generation:
                    break
                if self.network_incomplete_since(start):
                    raise NetworkCaptureError("network capture lost requests; response is unknown")
                remaining = (deadline - time.monotonic()) * 1000
                if aborted or remaining <= 0:
                    break
                page.wait_for_timeout(min(_POLL_MS, remaining))
            timing["ok"] = False
            if aborted:
                timing["detail"] += f" aborted: {aborted}"
            elif generation != self.network_generation:
                timing["detail"] += " capture reset"
            return None

    def ws_mark(self) -> int:
        # Drain driver events already queued before the action. The sync driver
        # dispatches these callbacks only while a browser operation is in flight.
        if self._page is not None:
            self._require_page().evaluate("() => 0")
        return len(self._ws)

    def wait_for_ws(
        self, payload_contains: str | WsMatch, *, since: int = 0, timeout_ms: int | None = None
    ) -> dict[str, Any] | None:
        """Wait for a delivered WebSocket frame matching a fragment or structured filter.

        Live-update apps announce mutations over WS (``...Updated`` events); for a
        change made by *another* session that event is the only push signal there
        is, so a case that checks live updates synchronizes here — never on sleeps.
        """
        if type(since) is not int or not 0 <= since <= len(self._ws):
            raise ValueError("invalid WebSocket capture position")
        budget = self.timeout_ms if timeout_ms is None else timeout_ms
        if type(budget) is not int or budget <= 0:
            raise ValueError("timeout_ms must be a positive integer")
        matcher = (
            payload_contains
            if isinstance(payload_contains, WsMatch)
            else WsMatch(payload_contains=payload_contains)
        )
        page = self._require_page()
        deadline_ms = time.monotonic() * 1000 + budget
        with self._timed("wait_for_ws", "incoming frame") as timing:
            while True:
                while since < len(self._ws):
                    frame = self._ws[since]
                    since += 1
                    # The dispatcher may return after the budget. A timely
                    # capture still counts, a later callback cannot rescue it.
                    if frame["at_ms"] > deadline_ms:
                        break
                    if matcher.matches(frame):
                        return frame.copy()
                losses = self._capture_omissions
                if losses.get("websocket_record_cap") or losses.get("websocket_byte_cap"):
                    raise RuntimeError("WebSocket capture limit reached")
                remaining = deadline_ms - time.monotonic() * 1000
                if remaining <= 0:
                    timing["ok"] = False
                    return None
                page.wait_for_timeout(min(_POLL_MS, remaining))

    def wait_for_value(self, target: Target, timeout_ms: int | None = None) -> str:
        """Wait until an input carries a non-empty value — the form-control
        counterpart of ``wait_for_content`` (input values are not text nodes)."""
        budget = timeout_ms or self.timeout_ms
        with self._timed("wait_for_value", target.describe()) as record:
            deadline = time.monotonic() + budget / 1000
            locator = self._locate(target)

            def remaining() -> int:
                return self._remaining_state_budget(deadline, budget, "input value")

            try:
                # The strict read already waits for attachment. A ready field
                # needs no separate expectation or second DOM sample.
                value = locator.input_value(timeout=remaining())
                if value == "":
                    pw_expect(locator).not_to_have_value("", timeout=remaining())
                    # The control may have been reset or replaced while waking.
                    value = locator.input_value(timeout=remaining())
            except PlaywrightTimeoutError as exc:
                raise AssertionError(f"no input value within {budget} ms") from exc
            if value == "":
                raise AssertionError("input value empty after waiting")
            if budget > 0 and _late_confirmation(record, budget, deadline, time.monotonic()):
                raise AssertionError(f"no input value within {budget} ms")
            return value

    def wait_for_view(self, checks: list[dict[str, Any]], *, timeout_ms: int = 3000) -> None:
        from .view import VIEW_JS, validate_view

        validate_view(checks, timeout_ms)
        with self._timed("wait_for_view", f"{len(checks)} conditions") as record:
            deadline = time.monotonic() + timeout_ms / 1000
            scope = self._require_js_scope()
            try:
                handle = scope.wait_for_function(
                    VIEW_JS,
                    arg={
                        "checks": checks,
                        "testIdAttribute": self.test_id_attribute or "data-testid",
                    },
                    timeout=self._remaining_read_budget(deadline, timeout_ms, "view"),
                )
            except PlaywrightTimeoutError:
                raise AssertionError(
                    f"{len(checks)} view conditions did not hold together within {timeout_ms} ms"
                ) from None
            try:
                if _late_confirmation(record, timeout_ms, deadline, time.monotonic()):
                    raise AssertionError(f"no view confirmation within {timeout_ms} ms")
            finally:
                handle.dispose()

    def wait_for_kit_predicate(
        self, expression: str, timeout_ms: int | None = None, *, negative: bool = False
    ) -> bool:
        """Return whether a synchronous kit predicate held. An unreadable sample raises."""
        budget = timeout_ms or self.timeout_ms
        with self._timed(
            "wait_for_predicate", "kit absence" if negative else "kit condition"
        ) as record:
            scope = self._require_js_scope()
            if negative:
                return self._observe_kit_window(scope, expression, budget)
            deadline = time.monotonic() + budget / 1000
            try:
                handle = scope.wait_for_function(expression, timeout=budget)
            except PlaywrightTimeoutError:
                # The last read can expose a destroyed context, never turn a
                # timed-out assertion into a pass.
                scope.evaluate(expression)
                record["condition"] = "timeout"
                return False
            try:
                late = budget > 0 and _late_confirmation(record, budget, deadline, time.monotonic())
                record["condition"] = "late" if late else "matched"
                return not late
            finally:
                handle.dispose()

    @staticmethod
    def _observe_kit_window(scope: Any, expression: str, within_ms: int) -> bool:
        """Require a complete window in one document, including a final fresh sample."""
        if type(within_ms) is not int or within_ms < 1:
            raise ValueError("within_ms must be a positive integer number of milliseconds")
        # These predicates are synchronous and read-only. Check at entry too:
        # an already visible toast can disappear before the next driver call.
        origin, initial = scope.evaluate(
            f"() => [String(performance.timeOrigin), Boolean(({expression}))]"
        )
        if initial is True:
            return True
        if initial is not False or not isinstance(origin, str) or not origin:
            raise RuntimeError("invalid initial kit observation")
        # Playwright polls this function on animation frames. Its argument is
        # local to the wait. No page globals, listeners or timers are installed.
        poll = f"""state => {{
            if (String(performance.timeOrigin) !== state.origin) return 'navigated';
            const now = performance.now();
            state.start ??= now;
            if (({expression})) return 'held';
            return now - state.start >= state.window ? 'elapsed' : false;
        }}"""
        started = time.monotonic()
        try:
            # Allow the terminal frame and the driver reply to arrive. A driver
            # timeout, even after the whole interval, never proves absence.
            handle = scope.wait_for_function(
                poll, arg={"origin": origin, "window": within_ms}, timeout=within_ms + 250
            )
        except PlaywrightTimeoutError as exc:
            raise RuntimeError("kit observation window did not complete") from exc
        try:
            outcome = handle.evaluate(
                f"""(result, origin) => {{
                if (String(performance.timeOrigin) !== origin) return 'navigated';
                if (result !== 'elapsed') return result;
                return ({expression}) ? 'held' : 'elapsed';
            }}""",
                origin,
            )
            if outcome == "navigated":
                raise RuntimeError("the page navigated during the check")
            if outcome == "held":
                return True
            if outcome != "elapsed" or time.monotonic() < started + within_ms / 1000:
                raise RuntimeError("incomplete kit observation window")
            return False
        finally:
            handle.dispose()

    def wait_for_predicate_js(self, expression: str, timeout_ms: int | None = None) -> bool:
        """Wait until a JS predicate holds; returns whether it did.

        For readiness conditions no locator can express ("every row matches the
        filter"). Playwright evaluates the function on rAF — event-driven at frame
        granularity, strictly better than polling from Python.
        """
        with self._timed("wait_for_predicate", expression[:80]):
            try:
                self._require_js_scope().wait_for_function(
                    expression, timeout=timeout_ms or self.timeout_ms
                ).dispose()
                return True
            except Exception:  # noqa: BLE001 - readiness probes fail closed
                return False

    def wait_for_content(
        self, target: Target, minimum: int = 1, timeout_ms: int | None = None
    ) -> int:
        budget = timeout_ms or self.timeout_ms
        required = max(1, minimum)
        with self._timed("wait_for_content", target.describe()) as record:
            deadline = time.monotonic() + budget / 1000
            locator = self._locate(target).filter(has_text=re.compile(r"\S"))
            locator.nth(required - 1).wait_for(
                state="visible", timeout=self._remaining_read_budget(deadline, budget, "content")
            )
            # count() has no timeout argument. Check both ends of the call.
            self._remaining_read_budget(deadline, budget, "content count")
            count = locator.count()
            if count < required:
                raise AssertionError(
                    f"expected at least {required} elements with text, read {count}"
                )
            if budget > 0 and _late_confirmation(record, budget, deadline, time.monotonic()):
                raise PlaywrightTimeoutError("late content count")
            return count

    def count(self, target: Target) -> int:
        return self._locate(target).count()

    def wait_for_count(
        self, target: Target, minimum: int = 1, timeout_ms: int | None = None
    ) -> int:
        locator = self._locate(target)
        if minimum <= 0:
            # Zero elements already satisfy the wait; nth(0) would wait for one.
            return locator.count()
        # nth(minimum-1) resolves only once that many elements exist, so this is an
        # actionability wait rather than a poll loop.
        locator.nth(minimum - 1).wait_for(state="attached", timeout=(timeout_ms or self.timeout_ms))
        count = locator.count()
        if count < minimum:
            raise AssertionError(f"expected at least {minimum} elements, read {count}")
        return count

    def read_text(self, target: Target) -> str:
        return self._locate(target).inner_text()

    def read_all_texts(self, target: Target) -> list[str]:
        return [text.strip() for text in self._locate(target).all_inner_texts()]

    def read_texts_at_least(self, target: Target, minimum: int) -> list[str]:
        """Test the minimum on the same live list we hand back to the reader."""
        budget = self.timeout_ms
        deadline = time.monotonic() + budget / 1000
        locator = self._locate(target)
        # Like Playwright's all_inner_texts, but avoid rendering or transferring
        # partial results while the list is still mounting.
        values = locator.evaluate_all(
            "(rows, min) => rows.length < min ? null : rows.map(row => row.innerText)",
            minimum,
        )
        if values is None:
            remaining = self._remaining_read_budget(deadline, budget, "list text")
            locator.nth(minimum - 1).wait_for(state="attached", timeout=remaining)
            self._remaining_read_budget(deadline, budget, "list text")
            values = locator.all_inner_texts()
        if budget > 0 and time.monotonic() > deadline:
            raise PlaywrightTimeoutError("late list text")
        if len(values) < minimum:
            raise AssertionError(f"expected at least {minimum} elements, read {len(values)}")
        return [text.strip() for text in values]

    def is_visible(self, target: Target) -> bool:
        """Whether the one element ``target`` matches is visible now; no waiting."""
        with self._timed("is_visible", target.describe()):
            return bool(self._locate(target).is_visible())

    def read_attribute(self, target: Target, name: str) -> str | None:
        with self._timed("attribute", f"{target.describe()} [{name}]"):
            return self._locate(target).get_attribute(name, timeout=self.timeout_ms)

    def bounding_box(self, target: Target) -> dict[str, float]:
        return self._measure_box(target, settled=False)

    def settled_bounding_box(self, target: Target) -> dict[str, float]:
        """Measure the same element that passed the two-frame check."""
        if type(self) is not PlaywrightCdpEngine:
            # An adapter may override either half of the operation.
            self.expect_settled(target, timeout_ms=None)
            return self.bounding_box(target)
        return self._measure_box(target, settled=True)

    def _measure_box(self, target: Target, *, settled: bool) -> dict[str, float]:
        budget = self.timeout_ms
        with ExitStack() as release:
            sample = self._settle_target(target, budget, transfer=release) if settled else None
            element: ElementHandle | None
            rect: dict[str, float] | None
            with self._timed("box", target.describe()) as record, release.pop_all() as cleanup:
                deadline = time.monotonic() + budget / 1000
                if sample is not None:
                    locator, element, rect = sample
                else:
                    locator = self._locate(target)
                    page = self._page
                    selector = page_selector(page, locator)
                    remaining = self._remaining_read_budget(deadline, budget, "box visibility")
                    if selector is not None and page is not None:
                        element = page.wait_for_selector(
                            selector, state="visible", strict=True, timeout=remaining
                        )
                        if element is None:
                            raise PlaywrightError("visible wait returned no element")
                        cleanup.callback(element.dispose)
                    else:
                        locator.wait_for(state="visible", timeout=remaining)
                        element = None
                    rect = None
                remaining = self._remaining_read_budget(deadline, budget, "box")
                if element is None:
                    box = locator.bounding_box(timeout=remaining)
                else:
                    box = element.bounding_box()
                    if box is not None:
                        self._remaining_read_budget(deadline, budget, "box confirmation")
                        if locator.evaluate_all(_CONFIRM_BOX_JS, [element, rect]) is not True:
                            raise AssertionError(
                                "target changed or lost visibility while measuring box"
                            )
                if box is None:
                    raise AssertionError(f"{target.describe()} is not drawn: it has no box")
                measured = _box(box)
                if (
                    not all(map(math.isfinite, measured.values()))
                    or measured["width"] <= 0
                    or measured["height"] <= 0
                ):
                    raise AssertionError("invalid or empty visible box")
                if budget > 0 and _late_confirmation(record, budget, deadline, time.monotonic()):
                    raise PlaywrightTimeoutError("late box confirmation")
                return measured

    def bounding_boxes(self, target: Target) -> list[dict[str, float]]:
        return self.bounding_boxes_at_least(target, 0)

    def bounding_boxes_at_least(self, target: Target, minimum: int) -> list[dict[str, float]]:
        """Measure the same ordered matches with native page-relative coordinates."""
        boxes: list[dict[str, float]] = []
        with self._timed("boxes", target.describe()):
            locator = self._locate(target)
            if minimum:
                locator.nth(minimum - 1).wait_for(state="attached", timeout=self.timeout_ms)
            with ExitStack() as cleanup:
                elements = locator.element_handles()
                for element in elements:
                    cleanup.callback(element.dispose)
                if len(elements) < minimum:
                    raise AssertionError(
                        f"expected at least {minimum} elements, read {len(elements)}"
                    )
                for element in elements:
                    # Preserve Playwright's frame offsets and border quad. A
                    # matched element with no box still counts toward minimum.
                    box = element.bounding_box()
                    if box is not None:
                        boxes.append(_box(box))
                if elements and locator.evaluate_all(_SAME_BOX_TARGETS, elements) is not True:
                    raise AssertionError("matched elements changed while measuring boxes")
        return boxes

    def evaluate(self, function: str, arg: Any = None) -> Any:
        with self._timed("evaluate"):
            return self._require_js_scope().evaluate(function, arg)

    def evaluate_on(self, target: Target, function: str, arg: Any = None) -> Any:
        with self._timed("evaluate_on", target.describe()):
            return self._locate(target).evaluate(function, arg, timeout=self.timeout_ms)

    def aria_snapshot(self, target: Target | None = None) -> str:
        """ARIA tree of the page, or of the first element ``target`` matches. Retries
        the page once after giving a still-rendering app a moment: a blank snapshot
        must mean "the page was blank", never "we looked too early" — a triage agent
        cannot tell those apart from the artifact."""
        page = self._require_page()
        if target is not None:
            try:
                return self._mask_secret_fields(
                    self._locate(target).first.aria_snapshot(timeout=2_000)
                )
            except Exception as exc:  # noqa: BLE001 - browser evidence is best-effort
                return f"<aria snapshot failed: {type(exc).__name__}>"
        snapshot = ""
        for attempt in (0, 1):
            try:
                snapshot = page.locator("body").aria_snapshot(timeout=2_000)
            except Exception as exc:  # noqa: BLE001 - browser evidence is best-effort
                snapshot = f"<aria snapshot failed: {type(exc).__name__}>"
            if snapshot.strip() and not snapshot.startswith("<aria"):
                return self._mask_secret_fields(snapshot)
            if attempt == 0:
                self.wait_until_rendered(timeout_ms=2_000)
        return snapshot or "<page rendered no accessible content>"

    def _mask_secret_fields(self, tree: str) -> str:
        """Hide the values of password, one-time-code and card fields in an ARIA tree.

        Label-based redaction missed `Passwort`, `Пароль` or `Password confirmation`, so
        the typed value reached the pack, the MCP snapshot and every export.
        """
        values: set[str] = set()
        for frame in self._require_page().frames:
            with suppress(Exception):
                values.update(str(value) for value in frame.evaluate(_SECRET_FIELD_VALUES_JS))
        for value in sorted(values, key=len, reverse=True):
            tree = re.sub(rf"(:[ ]){re.escape(value)}$", r"\1<redacted>", tree, flags=re.MULTILINE)
        return tree

    def screenshot(self, path: str) -> None:
        page = self._require_page()
        masks = [self._locate(target) for target in self.screenshot_masks]
        if masks:
            page.screenshot(path=path, full_page=False, mask=masks, mask_color="#000000")
        else:
            page.screenshot(path=path, full_page=False)

    def native_page(self) -> Page:
        """The Playwright page behind this engine, for ``Actions.native`` only.

        The one sanctioned place where a Playwright type leaves the engine
        (ADR-0027): the DSL records the step around it, so evidence still knows an
        unrecorded interaction happened and why.
        """
        # Raw access can change anything about the context; it is not handed on.
        self._sticky.add("native")
        page = self._require_page()
        if self._native_routes is None:
            self._native_routes = NativeRoutes(
                self._record_native_mock,
                self._attach_taps,
                on_ws_register=self._native_ws_registered,
                on_ws_route=self._native_ws_routed,
            )
            self._native_routes.install(page.context)
        return page

    def set_native_mock_observer(self, observer: Callable[..., None]) -> None:
        self._native_mock_observer = observer

    def _record_native_mock(self, request: Any, outcome: str) -> None:
        self._mocked.add(request)
        if request in self._pending:
            self._pending[request].mocked = True
        if self._native_mock_observer is not None:
            self._native_mock_observer(
                pattern=request.url, outcome=outcome, source="native", method=request.method
            )

    def _close_native_routes(self) -> None:
        if self._response_rewrites is not None:
            self._response_rewrites.close()
            self._response_rewrites = None
        if self._native_routes is not None:
            self._native_routes.close()
            self._native_routes = None
        for gate in self._ws_gates:
            gate.deactivate()
        self._ws_gates = []
        self._ws_owned = set()
        self._open_ws = []

    # -- WebSocket gates (ADR-0035) ------------------------------------------------

    def set_ws_gate_observer(self, observer: Callable[..., None]) -> None:
        self._ws_gate_observer = observer

    def ws_gate(
        self,
        pattern: str | re.Pattern[str],
        *,
        protocol: str = "socket.io",
        drop: DropRule | None = None,
        offline: bool = False,
    ) -> WsGate:
        """Route matching sockets through a gate that can hold back server frames.

        Context-wide, so every page of the session is gated. Refuses when a matching
        socket is already open: a route only applies to sockets opened after it.
        """
        if self._context is None:
            raise RuntimeError("engine is not started")
        gate = WsGate(
            pattern,
            protocol=protocol,
            drop=drop,
            offline=offline,
            record_frame=self._record_ws_frame,
            claim_url=self._ws_owned.add,
            settle=self._ws_settle,
            poll=lambda ms: self._require_page().wait_for_timeout(ms),
        )
        if any(existing.label == gate.label for existing in self._ws_gates):
            raise ValueError(f"a WebSocket gate already owns {gate.label}")
        open_now = [
            str(ws.url) for ws in self._open_ws if not ws.is_closed() and gate.matches(str(ws.url))
        ]
        if open_now:
            raise RuntimeError(
                f"a WebSocket matching {gate.label} is already open ({open_now[0]}): "
                "a gate applies only to sockets opened after it, so install it before "
                "the page connects (before goto) or reload the page after installing it"
            )

        def handler(route: Any) -> None:
            gate.handle(route)

        setattr(handler, "_testence_builtin_gate", True)
        with self._timed("ws_gate", gate.label):
            self._context.route_web_socket(gate.matches, handler)
        self._ws_gates.append(gate)
        return gate

    def _ws_settle(self, drain_ms: int) -> None:
        """One browser round trip, so frames already queued for the test thread are
        dispatched (the sync API runs route callbacks only inside Playwright calls);
        then ``drain_ms`` more for frames still on their way."""
        page = self._page
        if page is None or page.is_closed():
            return
        with self._timed("ws_gate.drain", f"{drain_ms} ms"):
            page.evaluate("0")
            if drain_ms:
                page.wait_for_timeout(drain_ms)

    def _record_ws_frame(self, url: str, payload: Any) -> None:
        if len(self._ws) >= _TAP_RECORD_CAP:
            reason = "websocket_record_cap"
            self._capture_omissions[reason] = self._capture_omissions.get(reason, 0) + 1
            return
        text = payload if isinstance(payload, str) else "<binary frame>"
        # One extra character detects overflow even for an all-ASCII prefix.
        # Avoid allocating the full UTF-8 body of a very large text frame.
        raw = text[: _WS_FRAME_CAP_BYTES + 1].encode("utf-8")
        truncated = len(raw) > _WS_FRAME_CAP_BYTES
        if truncated:
            text = raw[:_WS_FRAME_CAP_BYTES].decode("utf-8", errors="ignore")
        size = len(url.encode("utf-8")) + (len(text.encode("utf-8")) if truncated else len(raw))
        if self._capture_bytes + size > _TAP_BYTE_CAP:
            reason = "websocket_byte_cap"
            self._capture_omissions[reason] = self._capture_omissions.get(reason, 0) + 1
            return
        self._capture_bytes += size
        frame: dict[str, Any] = {"url": url, "at_ms": time.monotonic() * 1000, "payload": text}
        if not isinstance(payload, str):
            frame["binary"] = True
        if truncated:
            frame["truncated"] = True
        self._ws.append(frame)

    def _native_ws_registered(self, pattern: Any) -> None:
        if self._ws_gate_observer is not None:
            label = pattern.pattern if isinstance(pattern, re.Pattern) else pattern
            self._ws_gate_observer(
                action="installed",
                source="native",
                pattern=label if isinstance(label, str) else "<predicate>",
            )

    def _native_ws_routed(self, route: Any) -> None:
        """A raw handler took a socket: record what it sends to the page, and stop the
        tap from recording server frames once the handler decides their delivery."""
        url = str(route.url)
        original_send, original_connect = route.send, route.connect_to_server

        def send(message: Any) -> Any:
            result = original_send(message)
            self._record_ws_frame(url, message)
            return result

        def connect_to_server() -> Any:
            server = original_connect()
            original_on_message = server.on_message

            def on_message(handler: Any) -> Any:
                self._ws_owned.add(url)
                return original_on_message(handler)

            server.on_message = on_message
            return server

        route.send, route.connect_to_server = send, connect_to_server
        if self._ws_gate_observer is not None:
            self._ws_gate_observer(action="routed", source="native", url=url)

    def rewrite_response(
        self, pattern: str, transform: Callable[[Any], Any], method: str | None = None
    ) -> None:
        if self._context is None:
            raise RuntimeError("engine not started")
        if self._response_rewrites is None:
            self._response_rewrites = ResponseRewrites(self._context, self._record_response_rewrite)
        self._response_rewrites.add(pattern, transform, method)

    def _record_response_rewrite(self, url: str, method: str, outcome: str) -> None:
        for request, record in self._pending.items():
            if record.url == url and record.method == method:
                record.mocked = True
                self._mocked.add(request)
        if self._native_mock_observer is not None:
            self._native_mock_observer(
                pattern=url, outcome=outcome, source="response-rewrite", method=method
            )

    def current_url(self) -> str:
        return self._require_page().url

    def eval_js(self, expression: str) -> Any:
        return self._require_js_scope().evaluate(expression)

    #: One definition of "what this element looks like", shared by the green-run
    #: fingerprint and the failure-time candidate scan. They must agree: computing
    #: an attribute differently in the two places makes the same element score
    #: against itself as a stranger, which reads as "element gone".
    _FINGERPRINT_FN = """(el, omitText = false) => {
        let implicitRole = {BUTTON: 'button', A: 'link', H1: 'heading',
            H2: 'heading', H3: 'heading', H4: 'heading', H5: 'heading', H6: 'heading',
            SELECT: 'combobox', TEXTAREA: 'textbox',
            LI: 'listitem'}[el.tagName] || null;
        if (el.tagName === 'INPUT') {
            // Use the DOM's normalized type: missing/invalid types are text.
            // Non-text controls must not produce an unresolvable textbox hint.
            implicitRole = {button: 'button', checkbox: 'checkbox', image: 'button',
                number: 'spinbutton', radio: 'radio', range: 'slider', reset: 'button',
                submit: 'button'}[el.type] || null;
            if (['email', 'search', 'tel', 'text', 'url'].includes(el.type)) {
                implicitRole = el.list ? 'combobox'
                    : el.type === 'search' ? 'searchbox' : 'textbox';
            }
        }
        return {
            tag: el.tagName.toLowerCase(),
            role: el.getAttribute('role') || implicitRole,
            ariaLabel: el.getAttribute('aria-label') || null,
            testid: el.getAttribute('data-testid') || null,
            text: omitText ? '' : (el.textContent || '').trim().slice(0, 80),
            id: el.id || null,
            classes: [...el.classList].slice(0, 5),
        };
    }"""
    # Only the constant function above is interpolated. The locator and
    # everything read from the page remain data, never JavaScript source.
    # A locator's match array can outlive the element while Playwright dispatches
    # the evaluation. Never save a detached node or one adopted by another frame.
    # Do not retry on a replacement: it did not participate in this observation.
    _CURRENT_FINGERPRINT = """(el, omitText = false) => {
        const snapshot = (__FINGERPRINT__)(el, omitText);
        return el.isConnected && el.ownerDocument === document ? snapshot : null;
    }""".replace("__FINGERPRINT__", _FINGERPRINT_FN)
    # Only a successful visible-value comparison needs a diagnostic. Inspect
    # the exact node before yielding back to the page. A failed diagnostic
    # never triggers a second lookup that could describe a replacement.
    # evaluate_all runs in the page world. Keep instance getters (including
    # ones that mirror private field data) out of the diagnostic attributes.
    _VISIBLE_VALUE_SAMPLE = """(nodes, expected) => {
        const status = (__CHECK__)(nodes, expected);
        if (status !== "matched") return status;
        try {
            const {Element, HTMLInputElement, Object} = window;
            const el = nodes[0];
            const read = (proto, key) =>
                Object.getOwnPropertyDescriptor(proto, key).get.call(el);
            const attr = key => Element.prototype.getAttribute.call(el, key);
            const input = el instanceof HTMLInputElement;
            const snapshot = (__FINGERPRINT__)({
                tagName: read(Element.prototype, 'tagName'),
                type: input ? read(HTMLInputElement.prototype, 'type') : undefined,
                get list() { return read(HTMLInputElement.prototype, 'list'); },
                getAttribute: attr,
                id: attr('id'),
                classList: read(Element.prototype, 'classList'),
            }, true);
            const current = el.isConnected && el.ownerDocument === document;
            return [status, current ? snapshot : null];
        } catch {
            return [status, false];
        }
    }""".replace("__CHECK__", _VISIBLE_VALUE).replace("__FINGERPRINT__", _FINGERPRINT_FN)
    _VISIBLE_TEST_ID_VALUE = _TEST_ID_QUERY.replace("__CHECK__", _VISIBLE_VALUE)
    _VISIBLE_CSS_VALUE = _CSS_QUERY.replace("__CHECK__", _VISIBLE_VALUE)
    _VISIBLE_TEST_ID_SAMPLE = _TEST_ID_QUERY.replace("__CHECK__", _VISIBLE_VALUE_SAMPLE)
    _VISIBLE_CSS_SAMPLE = _CSS_QUERY.replace("__CHECK__", _VISIBLE_VALUE_SAMPLE)
    _FIRST_FINGERPRINT = (
        f"elements => elements.length ? ({_CURRENT_FINGERPRINT})(elements[0]) : null"
    )
    _PRIVATE_FIRST_FINGERPRINT = (
        f"elements => elements.length ? ({_CURRENT_FINGERPRINT})(elements[0], true) : null"
    )
    # Diagnostic snapshot only. Look for an exact match in the light DOM
    # before visiting open shadow trees in host order. Never wait for a node.
    # Use the DOM prototypes for both lookup and traversal. An instance
    # override can redirect even a matching selector to a later duplicate.
    _DIRECT_FINGERPRINT = """([id, css, omitText = false]) => {
        const simple = !css && /^[A-Za-z0-9_-]+$/.test(id);
        const {Document, DocumentFragment, Element, ShadowRoot, Object} = window;
        const shadowOf = Object.getOwnPropertyDescriptor(Element.prototype, 'shadowRoot').get;
        const first = (root, selector) => {
            const api = root === document ? Document.prototype : DocumentFragment.prototype;
            if (selector) {
                const node = api.querySelector.call(root, selector);
                if (node) return Element.prototype.matches.call(node, selector) ? node : null;
            } else if (simple) {
                const node = api.querySelector.call(root, '[data-testid="' + id + '"]');
                if (node) return node;
            } else {
                for (const node of api.querySelectorAll.call(root, '[data-testid]')) {
                    if (Element.prototype.getAttribute.call(node, 'data-testid') === id) return node;
                }
            }
            for (const host of api.querySelectorAll.call(root, '*')) {
                const shadow = shadowOf.call(host);
                if (!(shadow instanceof ShadowRoot)) continue;
                // Native CSS stops at the root. Consume only the longest
                // ancestor prefix satisfied on this host's own path. For
                // ".a .b dd", ".a.b" on a single host cannot satisfy both.
                let rest = selector;
                if (selector) {
                    for (let i = selector.lastIndexOf(' '); i > 0;
                            i = selector.lastIndexOf(' ', i - 1)) {
                        if (Element.prototype.closest.call(host, selector.slice(0, i))) {
                            rest = selector.slice(i + 1);
                            break;
                        }
                    }
                }
                const match = first(shadow, rest);
                if (match) return match;
            }
            return null;
        };
        const element = first(document, css);
        return element && (__FINGERPRINT__)(element, omitText);
    }""".replace("__FINGERPRINT__", _CURRENT_FINGERPRINT)

    def describe_matches(self, target: Target) -> str:
        """What the target resolves to right now, for a failure message.

        A timeout says how long something was waited for, not what the page held
        instead. This answers the next question a reader asks: did nothing match,
        did several match, or did the one match show something else. With no match,
        accessibility-tree lines carrying the same name point at the likely
        address — a combobox whose label is "Show" is ``role=combobox name="Show"``
        even where ``label="Show"`` finds nothing.
        """
        # Resolve once. Repeating nth lookups can report text from a replacement
        # and wait for an index that disappeared after the initial count.
        try:
            count, samples = outcome_snapshot.describe(
                self._scope or self._require_page(), self._locate(target)
            )
        except (PlaywrightError, ValueError, TypeError):
            # A missing frame or an interrupted preview cannot override a
            # strictness violation already observed by visible_outcomes.
            return "match details unavailable"
        if count == 1:
            kind, text = samples[0]
            if kind == "hidden":
                return "1 element matches, no visible box"
            if text is None:
                return "1 element matches"
            label = "showing" if kind == "plain" else "innerText"
            return f"1 element matches, {label} {_text_preview(text)}"
        if count > 1:
            texts = [
                "no visible box"
                if kind == "hidden"
                else repr(_clip(" ".join(t.split()) if t is not None else "?"))
                for kind, t in samples
            ]
            shown = ", ".join(f"nth={index}: {text}" for index, text in enumerate(texts))
            more = ", ..." if count > 3 else ""
            return (
                f"{count} elements match ({shown}{more}); narrow with within=Target(...) "
                "or pass an explicit nth="
            )
        needle = (target.name if target.kind == "role" else target.value) or ""
        similar: list[str] = []
        if target.kind != "css" and needle.strip():
            try:
                tree = self._mask_secret_fields(
                    self._require_page().locator("body").aria_snapshot(timeout=1_000)
                )
            except Exception:  # noqa: BLE001 - diagnostic only
                tree = ""
            lowered = needle.strip().lower()
            for line in tree.splitlines():
                entry = line.strip().lstrip("- ").rstrip(":")
                if lowered in entry.lower() and entry not in similar:
                    similar.append(entry)
                if len(similar) == 3:
                    break
        if not similar:
            return "no element matches"
        # An entry is `role "name"`; offered as the target that addresses it, so the
        # hint reads as a fix rather than as "it is there" next to a failed lookup.
        hints = []
        for entry in similar:
            named = _ARIA_ENTRY.match(entry)
            if named and named.group(1) != "text":
                role, name = named.group(1), _ARIA_ESCAPE.sub(r"\1", named.group(2))
                hints.append(f"{_clip(entry)} (Target({'role'!r}, {role!r}, name={name!r}))")
            else:
                hints.append(_clip(entry))
        return f"no element matches {target.describe()}; the accessibility tree has " + "; ".join(
            hints
        )

    _valid_fingerprint = staticmethod(valid_fingerprint)

    def element_fingerprint(self, target: Target) -> dict[str, Any]:
        """Multi-attribute fingerprint captured on green runs; heal-diff fuel.

        Returns ``{}`` when the element is absent — an expected outcome after a step
        that waited for something to disappear, not an error worth waiting for.
        Semantic queries and supported CSS locators can emit an isolated
        result even for an absent match. Frames, tracing and explicit positions
        keep the non-waiting ``evaluate_all`` path.
        """
        try:
            locator = self._locate(target)
            main = self._scope is self._page and not self._tracing
            direct = main and target.within is None and target.nth is None
            omit_text = private_target.get() is target
            first = self._PRIVATE_FIRST_FINGERPRINT if omit_text else self._FIRST_FINGERPRINT
            if direct and target.kind == "testid" and is_default_test_id(locator, target.value):
                fingerprint = self._require_page().evaluate(
                    self._DIRECT_FINGERPRINT,
                    [target.value, None, True] if omit_text else [target.value, None],
                )
                if fingerprint is not None and (
                    not isinstance(fingerprint, dict) or fingerprint.get("testid") != target.value
                ):
                    return FingerprintIssue("invalid")
            elif direct and target.kind == "css" and is_simple_css(locator, target.value):
                fingerprint = self._require_page().evaluate(
                    self._DIRECT_FINGERPRINT,
                    [None, target.value, True] if omit_text else [None, target.value],
                )
            elif direct and target.kind == "css" and is_scan_css(locator, target.value):
                fingerprint = outcome_snapshot.fingerprint(
                    self._require_page(), locator, target.value, omit_text=omit_text
                )
            elif (
                main
                and (target.within is not None or target.kind != "testid")
                and (outcome_snapshot.supports(target) or is_scoped_role(locator, target))
            ):
                fingerprint = outcome_snapshot.fingerprint(
                    self._require_page(), locator, omit_text=omit_text
                )
            elif main and target.within is not None:
                page = self._require_page()
                scoped = outcome_snapshot.scoped_row(page, locator, target, self._locate)
                if (
                    scoped is None
                    and omit_text
                    and outcome_snapshot.private_field_scope(page, locator, target)
                ):
                    scoped = locator
                fingerprint = (
                    outcome_snapshot.fingerprint(page, scoped, omit_text=omit_text)
                    if scoped is not None
                    else locator.evaluate_all(first)
                )
            else:
                fingerprint = locator.evaluate_all(first)
            if fingerprint is None:
                return {}
            return (
                fingerprint if self._valid_fingerprint(fingerprint) else FingerprintIssue("invalid")
            )
        except PlaywrightTimeoutError:
            return FingerprintIssue("timeout")
        except Exception:  # noqa: BLE001 - browser evidence is best-effort
            return FingerprintIssue("read-error")

    def candidate_elements(self) -> list[dict[str, Any]]:
        script = """fpOf => {
            const sel = 'button, a, input, select, textarea, [role], [aria-label],'
                      + ' [data-testid], h1, h2, h3, h4, h5, h6, li, label';
            const squash = text => (text || '').replace(/\\s+/g, ' ').trim();
            // The accessible name as a role locator matches it, in accname order:
            // aria-labelledby, aria-label, a <label> of a field, the content of a
            // button or link, then title and placeholder. The first version skipped
            // <label>, so a labelled field got its placeholder as a name that no role
            // locator resolves.
            const field = el => ['INPUT', 'SELECT', 'TEXTAREA'].includes(el.tagName);
            const label = el => {
                const ids = (el.getAttribute('aria-labelledby') || '').split(/\\s+/);
                const named = ids.map(id => document.getElementById(id)).filter(Boolean);
                if (named.length) return squash(named.map(n => n.textContent).join(' '));
                if (el.getAttribute('aria-label')) return squash(el.getAttribute('aria-label'));
                if (field(el) && el.labels && el.labels.length) {
                    return squash([...el.labels].map(n => n.textContent).join(' '));
                }
                if (!field(el) && squash(el.textContent)) return squash(el.textContent);
                return squash(el.getAttribute('title') || el.getAttribute('placeholder'));
            };
            // Only what is on screen can be the element a step moved to; hidden
            // templates and closed menus no longer crowd it out of a fixed window.
            const shown = [];
            for (const el of document.querySelectorAll(sel)) {
                if (!el.getClientRects().length) continue;
                // A truncated ranking could omit the best match or its twin.
                // Stop before computing names and serializing a partial page.
                if (shown.length === 2000) return "limit";
                shown.push(el);
            }
            return shown.map(el => {
                const fp = fpOf(el);
                const name = label(el);
                let target;
                // Addressing preference: stable test id, then semantics, then id.
                if (fp.testid) target = {kind: 'testid', value: fp.testid, name: null};
                // Playwright 1.49 treats any search list attribute as combobox,
                // even without a datalist. Keep the fingerprint's semantics,
                // but offer an address that works across supported versions.
                else if (el.tagName === 'INPUT' && el.type === 'search'
                        && el.hasAttribute('list') && !el.list
                        && !el.getAttribute('role')) {
                    if (!fp.id) return null;
                    target = {kind: 'css', value: '#' + CSS.escape(fp.id), name: null};
                }
                else if (fp.role && name) target = {kind: 'role', value: fp.role, name};
                else if (fp.id) target = {kind: 'css', value: '#' + CSS.escape(fp.id), name: null};
                else if (name) target = {kind: 'text', value: name, name: null};
                else return null;
                return {target, fingerprint: fp};
            }).filter(Boolean);
        }"""
        try:
            rows = self._require_page().evaluate(f"() => ({script})({self._FINGERPRINT_FN})")
            if rows == "limit":
                return CandidateScanFailure("limit")
            # Do not silently drop a malformed row and turn an ambiguous
            # suggestion into a unique one.
            if not isinstance(rows, list) or len(rows) > 2000:
                return CandidateScanFailure()
            for row in rows:
                if (
                    not isinstance(row, dict)
                    or row.keys() != {"target", "fingerprint"}
                    or not self._valid_fingerprint(row["fingerprint"])
                ):
                    return CandidateScanFailure()
                target = row["target"]
                if (
                    not isinstance(target, dict)
                    or target.keys() != {"kind", "value", "name"}
                    or target["kind"] not in ("testid", "role", "css", "text")
                    or not isinstance(target["value"], str)
                    or (target["name"] is not None and not isinstance(target["name"], str))
                ):
                    return CandidateScanFailure()
            return rows
        except Exception:  # noqa: BLE001 - browser evidence is best-effort
            return CandidateScanFailure("error")

    # -- evidence taps -----------------------------------------------------------

    def network_log(self) -> list[NetRecord]:
        return list(self._net)

    def network_log_since(self, start: int) -> list[NetRecord]:
        """Same records as network_log()[start:], without copying the prefix."""
        return self._net[start:]

    def network_limit_hits(self) -> int:
        """Count record and byte limit hits since reset, including discarded bodies."""
        omitted = self._capture_omissions
        return omitted.get("network_record_cap", 0) + omitted.get("network_byte_cap", 0)

    def console_log(self) -> list[dict[str, Any]]:
        return list(self._console)

    def ws_log(self) -> list[dict[str, Any]]:
        return [frame.copy() for frame in self._ws]

    def wait_ledger(self) -> list[dict[str, Any]]:
        return list(self._waits)

    def reset_taps(self) -> None:
        self.network_generation += 1
        self._mocked.clear()
        self._net.clear()
        self._pending.clear()
        self._console.clear()
        self._ws.clear()
        self._waits.clear()
        self._capture_omissions.clear()
        self._capture_bytes = 0
        self._last_network_drop = -1

    # -- triage hand-off -----------------------------------------------------------

    def browser_manifest(self) -> dict[str, Any]:
        endpoint = self.cdp_url or f"http://127.0.0.1:{self.debug_port}"
        return {
            "cdp_endpoint": endpoint,
            "page_url": self._page.url if self._page else None,
            "owns_browser": self._launched_here,
            "owns_context": self._owns_context,
            "mode": "attached" if self.cdp_url else "isolated",
            "viewport": self._page.viewport_size if self._page else None,
            "capture": {
                "network_bodies": self.capture_network_bodies,
                "screenshots": self.capture_screenshots,
                "screenshot_masks": [target.describe() for target in self.screenshot_masks],
                "admitted_body_content_types": list(self.admitted_body_content_types),
                "body_cap_bytes": self.body_cap_bytes,
                "record_cap": _TAP_RECORD_CAP,
                "byte_cap": _TAP_BYTE_CAP,
                "retained_bytes": self._capture_bytes,
                "omissions": dict(sorted(self._capture_omissions.items())),
            },
            "note": "browser left at failure state; attach with any CDP/MCP client",
        }
