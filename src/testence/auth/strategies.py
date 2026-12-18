"""Login strategies. All produce the same :class:`AuthContext`, so everything
downstream (API oracles, seeding, evidence) is scheme-agnostic.

Which to pick:

- :class:`FormLoginAuth` — **the default.** Drives the real login form in the
  browser, then captures cookies for API reuse. Slowest by a second or two, and
  worth it: it exercises the login screen every run (a broken login form is a
  product bug that a token-injecting shortcut hides), and it works no matter how
  the app stores its session, because the app stores it.
- :class:`ApiSessionAuth` — POST to the login endpoint, inject the session cookie
  into the browser. Use when login-form coverage lives in its own test and every
  other case should skip the round-trip.
- :class:`BearerTokenAuth` — token endpoint → ``Authorization: Bearer`` header,
  optionally mirrored into ``localStorage``/``sessionStorage`` for SPAs that read
  it from there. Covers JWT (from a client's view a JWT *is* a bearer token).
- :class:`BasicAuth` — HTTP Basic, for APIs that accept it (Swagger-style access).
- :class:`AttachedSessionAuth` — no credentials at all: reuse the session of a
  Chrome the developer already logged into (pairs with attach mode, ADR-0008).
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

from testence.engine import Engine, Target

from .base import AuthContext, Credentials, LoginFailed

_RECHECK_MS = 300
# The post-navigation observation itself can be delayed by a busy renderer.
_RECHECK_BUDGET_MS = 1_000
#: Session cache record format; 2 added the optional id and an optional role.
_CACHE_VERSION = 2
_DEFAULT_SUCCESS_TIMEOUT_MS = 15_000
#: What a failed login is told about the page, at most.
_PAGE_ERRORS = 5
_PAGE_ERROR_CHARS = 300
_FORM_ARIA_LINES = 40

#: What the page says went wrong, in the order a person reads it: alerts, the
#: message of each field marked invalid, then error text by the form. Visible text
#: only; an element that contains the password field is the form, not a message.
_PAGE_ERRORS_JS = """() => {
  const visible = el => !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length)
    && getComputedStyle(el).visibility !== 'hidden';
  const text = el => (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim();
  const found = [];
  const add = value => { if (value && !found.includes(value)) found.push(value); };
  const password = document.querySelector('input[type=password]');
  for (const el of document.querySelectorAll('[role=alert], [aria-live=assertive]')) {
    if (visible(el)) add(text(el));
  }
  for (const field of document.querySelectorAll('[aria-invalid=true]')) {
    const ids = [field.getAttribute('aria-errormessage'), field.getAttribute('aria-describedby')]
      .filter(Boolean).join(' ').split(/\\s+/).filter(Boolean);
    const messages = ids.map(id => document.getElementById(id))
      .filter(el => el && visible(el)).map(text).filter(Boolean);
    const name = field.getAttribute('aria-label')
      || (field.labels && field.labels[0] && text(field.labels[0]))
      || field.getAttribute('name') || field.id || field.tagName.toLowerCase();
    add(messages.length ? messages.join(' ') : `the "${name}" field is marked invalid`);
  }
  const form = password && password.closest('form');
  const near = (form && form.parentElement) || document.body;
  const selector = '[id*=error i], [class*=error i], [class*=invalid i], [class*=alert i]';
  for (const el of near.querySelectorAll(selector)) {
    if (visible(el) && !(password && el.contains(password))) add(text(el));
  }
  return found;
}"""

#: Scheme names accepted in configuration (aliases included).
_KNOWN_SCHEMES = frozenset(
    {
        "",
        "none",
        "form",
        "api-session",
        "session",
        "bearer",
        "jwt",
        "token",
        "basic",
        "attached",
        "storage-state",
    }
)
#: Schemes that read no login and password from the environment.
_NO_CREDENTIALS = frozenset({"", "none", "attached", "storage-state"})


def is_custom_scheme(auth: str | None) -> bool:
    """``module:factory``: the project builds its own adapter."""
    return ":" in (auth or "")


def needs_credentials(auth: str | None) -> bool:
    """Whether ``TESTENCE_USER``/``TESTENCE_PASSWORD`` are what this scheme logs in with."""
    return not is_custom_scheme(auth) and (auth or "none").lower() not in _NO_CREDENTIALS


def _custom_adapter(spec: str, settings: Any) -> Any:
    """Build the adapter ``module:factory`` names: ``factory(settings) -> AuthAdapter``.

    Logging in through a company SSO, a one-time-code flow or a signed request is the
    project's code, not a fork of Testence. The factory may be a dotted attribute
    (``pkg.auth:Login.build``). The project's root is importable, so ``auth:
    "tests.login:build"`` needs no packaging.
    """
    import importlib
    import sys

    module_name, _, attribute = spec.partition(":")
    if not module_name.strip() or not attribute.strip():
        raise ValueError(f"auth {spec!r} must be module:factory, for example 'tests.login:build'")
    root = str(Path(getattr(settings, "runs_root", "runs")).resolve().parent)
    if root not in sys.path:
        sys.path.insert(0, root)
    try:
        target: Any = importlib.import_module(module_name.strip())
    except ImportError as exc:
        raise ValueError(f"auth {spec!r}: cannot import {module_name.strip()!r}: {exc}") from exc
    for part in attribute.strip().split("."):
        try:
            target = getattr(target, part)
        except AttributeError as exc:
            raise ValueError(f"auth {spec!r}: {module_name.strip()} has no {attribute!r}") from exc
    adapter = target(settings)
    if not callable(getattr(adapter, "authenticate", None)) or not isinstance(
        getattr(adapter, "scheme", None), str
    ):
        raise ValueError(
            f"auth {spec!r}: the factory must return an object with a `scheme: str` and "
            f"`authenticate(engine) -> AuthContext`, got {type(adapter).__name__}"
        )
    return adapter


class StorageStateAuth:
    """Start signed in from a saved Playwright storage state (cookies and localStorage).

    For a login Testence cannot repeat (an SSO with a second factor): sign in once by
    hand, ``context.storage_state(path="auth.json")``, and point ``storage_state`` at
    the file. Cookies and the ``localStorage`` of ``base_url``'s origin are imported.
    The state expires when the session does; the file holds a live session, so keep it
    out of version control.
    """

    scheme = "storage-state"

    def __init__(self, path: str | Path, base_url: str = "") -> None:
        self.path = Path(path)
        self.base_url = base_url.rstrip("/")

    def _read(self) -> dict[str, Any]:
        try:
            document = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise ValueError(
                f"storage_state {str(self.path)!r} does not exist; save one with "
                "`context.storage_state(path=...)` after signing in"
            ) from exc
        except (OSError, ValueError) as exc:
            raise ValueError(
                f"storage_state {str(self.path)!r} is not readable JSON: {exc}"
            ) from exc
        if not isinstance(document, dict) or not isinstance(document.get("cookies", []), list):
            raise ValueError(
                f"storage_state {str(self.path)!r} is not a Playwright storage state "
                '(an object with "cookies" and "origins")'
            )
        return document

    def authenticate(self, engine: Engine) -> AuthContext:
        document = self._read()
        cookies = [
            dict(cookie) for cookie in document.get("cookies", []) if isinstance(cookie, dict)
        ]
        if cookies:
            engine.add_cookies(cookies)
        storage: dict[str, str] = {}
        origin = self.base_url
        for entry in document.get("origins", []):
            if not isinstance(entry, dict) or str(entry.get("origin", "")).rstrip("/") != origin:
                continue
            for item in entry.get("localStorage", []):
                if isinstance(item, dict) and "name" in item:
                    storage[str(item["name"])] = str(item.get("value", ""))
        for key, value in storage.items():
            engine.set_storage_item(key, value)
        return AuthContext(cookies=cookies, storage=storage, scheme=self.scheme)


class FormLoginAuth:
    """Log in through the UI, then capture the session for API clients."""

    scheme = "form"

    def __init__(
        self,
        credentials: Credentials,
        *,
        login_path: str = "/login",
        username_target: Target | None = None,
        password_target: Target | None = None,
        submit_target: Target | None = None,
        success_url_contains: str | None = None,
        success_target: Target | None = None,
        timeout_ms: int = _DEFAULT_SUCCESS_TIMEOUT_MS,
        redact: Callable[[str], str] | None = None,
    ) -> None:
        self.credentials = credentials
        self.login_path = login_path
        # What a failed login reads from the page goes into an exception that pytest
        # prints and the ledger keeps: the project's redaction applies to it.
        self.redact = redact or _redact_credentials(credentials)
        # Defaults follow the accessibility of a conventional login form; projects
        # override with their own addressing when the app is less conventional.
        self.username_target = username_target or Target(
            "css", "input[type=email], input[name=email], input[name=username]"
        )
        self.password_target = password_target or Target("css", "input[type=password]")
        # `form button:not([type])` because a button inside a form submits it by
        # default: the HTML spec says so, component libraries rely on it, and without
        # this the first run against an ordinary `<button>Log in</button>` failed with
        # a bare element-not-found timeout.
        self.submit_target = submit_target or Target(
            "css", "button[type=submit], input[type=submit], form button:not([type])"
        )
        self.success_url_contains = success_url_contains
        self.success_target = success_target
        self.timeout_ms = timeout_ms

    def authenticate(self, engine: Engine) -> AuthContext:
        engine.goto(self.login_path)
        engine.fill(self.username_target, self.credentials.username)
        engine.fill(self.password_target, self.credentials.password)
        engine.click(self.submit_target)

        if self.success_target is not None:
            signal = f"{self.success_target.describe()} never appeared"
        elif self.success_url_contains:
            signal = f"the URL never contained {self.success_url_contains!r}"
        else:
            signal = "the password field is still visible"
        budget = self.timeout_ms
        confirming_hidden = False
        try:
            if self.success_target is not None:
                engine.expect_visible(self.success_target, timeout_ms=self.timeout_ms)
            elif self.success_url_contains:
                engine.wait_for_url_contains(self.success_url_contains, timeout_ms=self.timeout_ms)
            else:
                # No explicit success signal: settle for the login form going away,
                # so a failed login surfaces here instead of as a confusing failure later.
                engine.wait_while_visible(self.password_target, timeout_ms=self.timeout_ms)
                # "Hidden" is also true for the instant a submit replaces the page and
                # the form has not been drawn again: a wrong password read as a login
                # on a slow runner. Let the navigation land, then look once more.
                signal = "the login page did not settle"
                engine.settle(self.timeout_ms)
                signal = "could not confirm that the password field stayed hidden"
                budget = min(_RECHECK_BUDGET_MS, self.timeout_ms)
                started = time.monotonic()
                visible = engine.is_visible(self.password_target)
                # Never give a reappearing form a longer grace period. A slow
                # read of an absent field still needs the strict native check.
                if visible:
                    budget = min(budget, _RECHECK_MS)
                now = time.monotonic()
                deadline = min(started + budget / 1000, now + _RECHECK_MS / 1000)
                remaining = math.ceil((deadline - now) * 1000)
                if remaining <= 0:
                    raise TimeoutError(signal)
                confirming_hidden = True
                engine.wait_while_visible(
                    self.password_target, timeout_ms=min(remaining, _RECHECK_MS)
                )
                confirming_hidden = False
                if time.monotonic() > deadline:
                    raise TimeoutError(signal)
        except Exception as exc:  # noqa: BLE001 - each engine names its timeout differently
            if confirming_hidden:
                # The form may have reappeared during navigation. Diagnose
                # the failed wait without using this read to accept a login.
                try:
                    if engine.is_visible(self.password_target):
                        signal = "the password field is still visible after navigation"
                except Exception:  # noqa: BLE001 - preserve the original failure
                    pass
            page_errors, form_aria = self._what_the_page_says(engine)
            message = (
                f"login at {self.login_path} did not complete: "
                f"{signal} (check budget {budget} ms). "
                f"Check the credentials ({self.credentials.source}), or set "
                "success_url_contains or a success target for this app"
            )
            if page_errors:
                message += "\nThe page says:" + "".join(f"\n  {item}" for item in page_errors)
            if form_aria:
                message += "\nThe login form (ARIA):" + "".join(
                    f"\n  {line}" for line in form_aria.splitlines()
                )
            raise LoginFailed(message, page_errors=page_errors, form_aria=form_aria) from exc

        return AuthContext(
            cookies=engine.cookies(),
            storage=engine.storage_snapshot(),
            scheme=self.scheme,
        )

    def _what_the_page_says(self, engine: Engine) -> tuple[tuple[str, ...], str]:
        """The page's own error text and the login form's ARIA tree, redacted and
        bounded. Best-effort: a page that is gone still fails the login, with less said."""
        errors: list[str] = []
        try:
            for item in engine.eval_js(_PAGE_ERRORS_JS)[:_PAGE_ERRORS]:
                text = self.redact(str(item))
                clipped = len(text) > _PAGE_ERROR_CHARS
                errors.append(text[:_PAGE_ERROR_CHARS] + ("..." if clipped else ""))
        except Exception:  # noqa: BLE001 - diagnostics must not replace the failure
            pass
        form = Target(
            "css",
            f"form:has({self.password_target.value})"
            if self.password_target.kind == "css" and not self.password_target.within
            else "form:has(input[type=password])",
        )
        aria = ""
        try:
            snapshot = engine.aria_snapshot(form) if engine.count(form) else engine.aria_snapshot()
            if not snapshot.startswith("<"):
                # Line by line: the `password: value` rule must not reach across a
                # line break and swallow the next node of the tree.
                lines = [self.redact(line) for line in snapshot.splitlines()]
                aria = "\n".join(lines[:_FORM_ARIA_LINES])
                if len(lines) > _FORM_ARIA_LINES:
                    aria += f"\n... {len(lines) - _FORM_ARIA_LINES} more lines"
        except Exception:  # noqa: BLE001 - diagnostics must not replace the failure
            pass
        return tuple(errors), aria


def _redact_credentials(credentials: Credentials) -> Callable[[str], str]:
    def redact(text: str) -> str:
        from testence.evidence.sanitize import sanitize_text

        return sanitize_text(
            text, secrets=(credentials.username, credentials.password), limit=1_000_000
        )

    return redact


class ApiSessionAuth:
    """POST credentials to the API, put the resulting cookie in the browser."""

    scheme = "api-session"

    def __init__(
        self,
        credentials: Credentials,
        *,
        login_url: str,
        payload: Callable[[Credentials], dict[str, Any]] | None = None,
        cookie_domain: str | None = None,
        verify_tls: bool = True,
        ca_bundle: str = "",
    ) -> None:
        self.credentials = credentials
        self.login_url = login_url
        self.payload = payload or (lambda c: {"email": c.username, "password": c.password})
        self.cookie_domain = cookie_domain
        self.verify_tls = verify_tls
        self.ca_bundle = ca_bundle

    def authenticate(self, engine: Engine) -> AuthContext:
        from testence.api import http_json

        response = http_json(
            "POST",
            self.login_url,
            body=self.payload(self.credentials),
            verify_tls=self.verify_tls,
            ca_bundle=self.ca_bundle,
        )
        cookies = [
            {
                "name": name,
                "value": value,
                "domain": self.cookie_domain or _host_of(self.login_url),
                "path": "/",
            }
            for name, value in response.cookies.items()
        ]
        if not cookies:
            raise RuntimeError(
                f"login at {self.login_url} returned {response.status} and set no cookie; "
                "if this API returns a token instead, use BearerTokenAuth"
            )
        engine.add_cookies(cookies)
        return AuthContext(
            cookies=cookies,
            user=response.json if isinstance(response.json, dict) else None,
            scheme=self.scheme,
        )


class BearerTokenAuth:
    """Token endpoint → Authorization header (+ optional storage mirror). JWT-ready."""

    scheme = "bearer"

    def __init__(
        self,
        credentials: Credentials,
        *,
        token_url: str,
        payload: Callable[[Credentials], dict[str, Any]] | None = None,
        token_field: str = "access_token",
        header_name: str = "Authorization",
        header_format: str = "Bearer {token}",
        storage_key: str | None = None,
        verify_tls: bool = True,
        ca_bundle: str = "",
    ) -> None:
        self.credentials = credentials
        self.token_url = token_url
        self.payload = payload or (lambda c: {"username": c.username, "password": c.password})
        self.token_field = token_field
        self.header_name = header_name
        self.header_format = header_format
        self.storage_key = storage_key
        self.verify_tls = verify_tls
        self.ca_bundle = ca_bundle

    def authenticate(self, engine: Engine) -> AuthContext:
        from testence.api import http_json

        response = http_json(
            "POST",
            self.token_url,
            body=self.payload(self.credentials),
            verify_tls=self.verify_tls,
            ca_bundle=self.ca_bundle,
        )
        document = response.json if isinstance(response.json, dict) else {}
        token = document.get(self.token_field)
        if not token:
            raise RuntimeError(
                f"token endpoint {self.token_url} returned {response.status} without "
                f"field {self.token_field!r}; available: {sorted(document)}"
            )
        headers = {self.header_name: self.header_format.format(token=token)}
        engine.set_extra_http_headers(headers)
        storage: dict[str, str] = {}
        if self.storage_key:
            engine.set_storage_item(self.storage_key, str(token))
            storage[self.storage_key] = str(token)
        return AuthContext(headers=headers, storage=storage, scheme=self.scheme)


class BasicAuth:
    """HTTP Basic — for APIs that accept it alongside session auth."""

    scheme = "basic"

    def __init__(self, credentials: Credentials) -> None:
        self.credentials = credentials

    def authenticate(self, engine: Engine) -> AuthContext:
        raw = f"{self.credentials.username}:{self.credentials.password}".encode()
        headers = {"Authorization": "Basic " + base64.b64encode(raw).decode()}
        engine.set_extra_http_headers(headers)
        return AuthContext(headers=headers, scheme=self.scheme)


class AttachedSessionAuth:
    """Reuse whatever session the attached browser already has. No credentials.

    If the attached browser's session expired,
    tests fail at the first protected page. ``require_cookie`` turns that into an
    explicit, readable error instead of a mystery timeout.
    """

    scheme = "attached"

    def __init__(self, require_cookie: str | None = None) -> None:
        self.require_cookie = require_cookie

    def authenticate(self, engine: Engine) -> AuthContext:
        cookies = engine.cookies()
        if self.require_cookie and not any(c["name"] == self.require_cookie for c in cookies):
            raise RuntimeError(
                f"attached browser has no {self.require_cookie!r} cookie — "
                "log in in that browser window, or switch to another auth scheme"
            )
        return AuthContext(cookies=cookies, storage=engine.storage_snapshot(), scheme=self.scheme)


class CachedSessionAuth:
    """Skip the login when the previous run's session is still valid.

    Wraps a credential strategy and reuses its cookies when they are still valid.
    Cached cookies are validated against a cheap identity endpoint (one HTTP GET,
    no browser involved); on a miss the wrapped strategy logs in for real. Cache
    records expire, carry their project/origin/account/role scope and are written
    with owner-only permissions where the operating system supports that mode.

    The identity is ``identity_field`` (a dot path such as ``user.email``), plus an
    optional ``id_field`` and ``role_field``. A probe that answers without a role
    still caches the session; ``expected_role`` is enforced only when set, and then
    a probe without the role field is never reused.

    The cache file holds a session cookie — the same secret the browser profile
    holds — so it lives under ``runs/`` (git-ignored) and is keyed by host.
    Delete it to force a fresh login. Enabled by configuring
    ``session_probe_path`` in the profile: no probe, no way to validate, no cache.
    """

    def __init__(
        self,
        inner: Any,
        *,
        base_url: str,
        probe_path: str,
        cache_file: Any,
        cache_ttl_s: int = 3600,
        scope: dict[str, str] | None = None,
        identity_field: str = "email",
        role_field: str = "",
        id_field: str = "",
        expected_identity: str = "",
        expected_role: str = "",
        verify_tls: bool = True,
        ca_bundle: str = "",
    ) -> None:
        if cache_ttl_s <= 0:
            raise ValueError("session cache TTL must be greater than zero")
        self.inner = inner
        self.base_url = base_url.rstrip("/")
        self.probe_path = probe_path
        self.cache_file = Path(cache_file)
        self.cache_ttl_s = cache_ttl_s
        self.scope = dict(scope or {})
        self.identity_field = identity_field
        # A role check needs a role to read: an expected role with no field named
        # reads the conventional `role`, so a configured expectation is never ignored.
        self.role_field = role_field or ("role" if expected_role else "")
        self.id_field = id_field
        self.expected_identity_digest = _identity_digest(expected_identity)
        self.expected_role = expected_role
        self.verify_tls = verify_tls
        self.ca_bundle = ca_bundle

    @property
    def scheme(self) -> str:
        return self.inner.scheme

    def authenticate(self, engine: Engine) -> AuthContext:
        cached = self._load()
        if cached and self._still_valid(cached):
            cookies = cached["cookies"]
            engine.add_cookies(cookies)
            user: dict[str, Any] = {"identity_verified": True}
            if cached["identity"].get("role"):
                user["role"] = cached["identity"]["role"]
            return AuthContext(cookies=cookies, user=user, scheme=f"{self.inner.scheme}+cached")
        context = self.inner.authenticate(engine)
        identity = self._probe_identity(context.cookies)
        if identity is not None:
            self._save(context.cookies, identity)
        return context

    def _still_valid(self, cached: dict[str, Any]) -> bool:
        try:
            identity = self._probe_identity(cached["cookies"])
        except RuntimeError:
            return False
        return identity is not None and identity == cached["identity"]

    def _probe_identity(self, cookies: list[dict[str, Any]]) -> dict[str, str] | None:
        from testence.api import http_json

        url = self.base_url + self.probe_path
        header = AuthContext(cookies=cookies).cookie_header(url)
        try:
            response = http_json(
                "GET",
                url,
                headers={"Cookie": header},
                verify_tls=self.verify_tls,
                ca_bundle=self.ca_bundle,
            )
        except Exception:
            return None
        if not response.ok or not isinstance(response.json, dict):
            return None
        account = _json_field(response.json, self.identity_field)
        if account is None or isinstance(account, (dict, list)):
            return None
        role = _json_field(response.json, self.role_field) if self.role_field else None
        if self.expected_role and role is None:
            return None  # the expectation cannot be checked: log in for real
        identifier = ""
        if self.id_field:
            raw_id = _json_field(response.json, self.id_field)
            if raw_id is None or isinstance(raw_id, (dict, list)):
                return None  # a named id that is absent cannot pin the identity
            identifier = _identity_digest(str(raw_id))
        account_digest = _identity_digest(str(account))
        if self.expected_identity_digest and account_digest != self.expected_identity_digest:
            raise RuntimeError(
                f"session identity probe returned another {self.identity_field}; refusing reuse"
            )
        if self.expected_role and str(role) != self.expected_role:
            raise RuntimeError(
                f"session identity probe returned role {role!r}, expected {self.expected_role!r}"
            )
        return {
            "account": account_digest,
            "id": identifier,
            "role": "" if role is None else str(role),
        }

    def _load(self) -> dict[str, Any] | None:
        try:
            document = json.loads(self.cache_file.read_text(encoding="utf-8"))
            if not isinstance(document, dict) or document.get("v") != _CACHE_VERSION:
                return None
            created_at = float(document["created_at"])
            if not math.isfinite(created_at):
                return None
            age = time.time() - created_at
            if age < -60 or age > self.cache_ttl_s:
                return None
            if document.get("scope") != self.scope:
                return None
            cookies = document.get("cookies")
            if not isinstance(cookies, list) or not all(
                isinstance(cookie, dict)
                and isinstance(cookie.get("name"), str)
                and isinstance(cookie.get("value"), str)
                for cookie in cookies
            ):
                return None
            identity = document.get("identity")
            if not isinstance(identity, dict) or set(identity) != {"account", "id", "role"}:
                return None
            return document
        except Exception:
            return None

    def _save(self, cookies: list[dict[str, Any]], identity: dict[str, str]) -> None:
        temporary = self.cache_file.with_suffix(f"{self.cache_file.suffix}.tmp-{os.getpid()}")
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            document = {
                "v": _CACHE_VERSION,
                "created_at": time.time(),
                "scope": self.scope,
                "identity": identity,
                "cookies": cookies,
            }
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            if os.name == "nt":
                os.close(descriptor)
                # Mode bits do not restrict a Windows file: it keeps the ACL it
                # inherits from its folder. Restrict it before the session goes in,
                # and keep no cache at all when that is not possible.
                if not _restrict_to_current_user(temporary):
                    temporary.unlink(missing_ok=True)
                    return
                descriptor = os.open(temporary, os.O_WRONLY | os.O_TRUNC)
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
                json.dump(document, stream, separators=(",", ":"))
            os.replace(temporary, self.cache_file)
            try:
                self.cache_file.chmod(0o600)
            except OSError:
                pass
        except Exception:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            pass  # a cache that cannot be written is a slow run, not a failure


def _restrict_to_current_user(path: Path) -> bool:
    """Give only the current Windows user access to ``path``; False if that failed."""
    import getpass
    import subprocess

    user = getpass.getuser()
    domain = os.environ.get("USERDOMAIN")
    account = f"{domain}\\{user}" if domain else user
    try:
        completed = subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", f"{account}:F"],
            capture_output=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return completed.returncode == 0


_STORAGE_TOKEN_DEFAULTS = {
    "storage": "local",
    "header": "Authorization",
    "format": "Bearer {token}",
}


def api_headers_from_storage(spec: Any, engine: Engine, *, timeout_ms: int) -> dict[str, str]:
    """The API header a single-page app builds from the token it keeps in storage.

    ``api_auth_from_storage: {key, storage, field, header, format}``. A SPA that
    keeps its JWT or OIDC token in ``localStorage`` adds it to its own requests; the
    browser holds no cookie, so the same-session API oracle read as nobody and every
    check was inconclusive on HTTP 401. ``field`` is a dot path into a JSON value.
    """
    if not isinstance(spec, dict) or not str(spec.get("key") or "").strip():
        raise ValueError('api_auth_from_storage needs a key, e.g. {"key": "auth"}')
    unknown = sorted(set(spec) - {"key", "field", *_STORAGE_TOKEN_DEFAULTS})
    if unknown:
        raise ValueError("api_auth_from_storage: unknown field(s) " + ", ".join(unknown))
    options = {**_STORAGE_TOKEN_DEFAULTS, **spec}
    storage = str(options["storage"])
    if storage not in ("local", "session"):
        raise ValueError("api_auth_from_storage.storage is 'local' or 'session'")
    key, session = str(options["key"]), storage == "session"
    read = getattr(engine, "storage_item", None)
    if not callable(read):
        raise RuntimeError(f"api_auth_from_storage: {type(engine).__name__} cannot read storage")
    # The app may write the token a moment after the login's success signal.
    deadline = time.monotonic() + max(timeout_ms, 0) / 1000
    raw = read(key, session=session)
    while raw is None and time.monotonic() < deadline:
        time.sleep(0.1)
        raw = read(key, session=session)
    if raw is None:
        list_keys = getattr(engine, "storage_keys", None)
        keys: list[str] = list(list_keys(session=session)) if callable(list_keys) else []
        raise RuntimeError(
            f"api_auth_from_storage: {storage}Storage has no {key!r} after login; "
            f"keys there: {keys or 'none'}"
        )
    token: Any = raw
    field_path = str(options.get("field") or "")
    if field_path:
        try:
            token = json.loads(raw)
        except ValueError:
            raise RuntimeError(
                f"api_auth_from_storage: {key!r} is not JSON, so field {field_path!r} "
                "cannot be read; drop field to use the value as it is"
            ) from None
        for part in field_path.split("."):
            if not isinstance(token, dict) or part not in token:
                present = sorted(token) if isinstance(token, dict) else type(token).__name__
                raise RuntimeError(
                    f"api_auth_from_storage: {key!r} has no field {field_path!r}; found: {present}"
                )
            token = token[part]
    if not isinstance(token, str) or not token:
        raise RuntimeError(f"api_auth_from_storage: {key!r} {field_path} is not a token string")
    return {str(options["header"]): str(options["format"]).format(token=token)}


class NoAuth:
    scheme = "none"

    def authenticate(self, engine: Engine) -> AuthContext:  # noqa: ARG002
        return AuthContext(scheme=self.scheme)


def _host_of(url: str) -> str:
    from urllib.parse import urlparse

    return urlparse(url).hostname or "localhost"


def _identity_digest(value: str) -> str:
    return hashlib.sha256(value.strip().casefold().encode("utf-8")).hexdigest() if value else ""


def _json_field(document: dict[str, Any], pointer: str) -> Any:
    current: Any = document
    for part in pointer.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def _redact_for(settings: Any, credentials: Credentials) -> Callable[[str], str]:
    """Redaction as the run applies it to evidence: the login pair, the values of
    ``evidence.redact.env`` and the project's redaction policy."""
    from testence.evidence.sanitize import DEFAULT_POLICY, sanitize_text

    secrets: tuple[str, ...] = (credentials.username, credentials.password)
    policy = DEFAULT_POLICY
    if hasattr(settings, "redaction_values"):
        secrets += settings.redaction_values()
        policy = settings.redaction_policy()

    def redact(text: str) -> str:
        return sanitize_text(text, secrets=secrets, limit=1_000_000, policy=policy)

    return redact


def from_settings(settings: Any, engine_base_url: str = "") -> Any:
    """Build the adapter named by ``settings.auth``.

    Keeps projects declarative: switching an environment from form login to attach mode is
    a config edit, not a code edit.
    """
    if is_custom_scheme(settings.auth):
        return _custom_adapter(str(settings.auth).strip(), settings)
    scheme = (settings.auth or "none").lower()
    base = (engine_base_url or settings.base_url).rstrip("/")
    if scheme not in _KNOWN_SCHEMES:
        # Validate before asking for credentials, so a typo in config reports the
        # typo rather than a misleading "no credentials" error.
        raise ValueError(
            f"unknown auth scheme {scheme!r}; known: {', '.join(sorted(_KNOWN_SCHEMES))}"
        )
    if scheme in ("none", ""):
        return NoAuth()
    if scheme == "attached":
        return AttachedSessionAuth(require_cookie=settings.extra.get("session_cookie"))
    if scheme == "storage-state":
        path = settings.extra.get("storage_state")
        if not path:
            raise ValueError('auth "storage-state" needs "storage_state": "path/to/state.json"')
        return StorageStateAuth(path, base)

    credentials = settings.credentials()
    verify_tls = bool(getattr(settings, "verify_tls", True))
    ca_bundle = str(getattr(settings, "ca_bundle", ""))
    adapter: Any
    if scheme == "form":
        adapter = FormLoginAuth(
            credentials,
            login_path=settings.login_path,
            success_url_contains=settings.extra.get("success_url_contains"),
            timeout_ms=settings.timeout_ms,
            redact=_redact_for(settings, credentials),
        )
    elif scheme in ("api-session", "session"):
        adapter = ApiSessionAuth(
            credentials,
            login_url=base + (settings.api_login_path or "/api/v1/auth/login"),
            verify_tls=verify_tls,
            ca_bundle=ca_bundle,
        )
    elif scheme in ("bearer", "jwt", "token"):
        adapter = BearerTokenAuth(
            credentials,
            token_url=base + (settings.api_login_path or "/api/v1/auth/token"),
            token_field=settings.extra.get("token_field", "access_token"),
            storage_key=settings.extra.get("token_storage_key"),
            verify_tls=verify_tls,
            ca_bundle=ca_bundle,
        )
    else:
        adapter = BasicAuth(credentials)

    probe_path = settings.extra.get("session_probe_path")
    if probe_path and scheme in ("form", "api-session", "session"):
        probe_path = str(probe_path)
        parsed_probe = urlsplit(probe_path)
        if not probe_path.startswith("/") or parsed_probe.scheme or parsed_probe.netloc:
            raise ValueError("session_probe_path must be a root-relative path on base_url")
        expected_role = str(settings.extra.get("session_expected_role") or "")
        scope = {
            "project": str(Path(settings.runs_root).resolve().parent),
            "origin": base,
            "account": _identity_digest(credentials.username),
            "role": expected_role,
            "strategy": scheme,
            "environment": settings.profile or "(default)",
        }
        cache_key = hashlib.sha256(
            json.dumps(scope, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()[:16]
        adapter = CachedSessionAuth(
            adapter,
            base_url=base,
            probe_path=probe_path,
            cache_file=Path(settings.runs_root) / f".session-{cache_key}.json",
            cache_ttl_s=int(settings.extra.get("session_cache_ttl_s", 3600)),
            scope=scope,
            identity_field=str(settings.extra.get("session_identity_field") or "email"),
            role_field=str(settings.extra.get("session_role_field") or ""),
            id_field=str(settings.extra.get("session_id_field") or ""),
            expected_identity=credentials.username,
            expected_role=expected_role,
            verify_tls=verify_tls,
            ca_bundle=ca_bundle,
        )
    return adapter


def parse_set_cookie(headers: list[tuple[str, str]]) -> dict[str, str]:
    """Extract cookie name/value pairs from Set-Cookie headers."""
    cookies: dict[str, str] = {}
    for name, value in headers:
        if name.lower() != "set-cookie":
            continue
        pair = value.split(";", 1)[0]
        if "=" in pair:
            key, _, val = pair.partition("=")
            cookies[key.strip()] = val.strip()
    return cookies


__all__ = [
    "FormLoginAuth",
    "ApiSessionAuth",
    "BearerTokenAuth",
    "BasicAuth",
    "AttachedSessionAuth",
    "StorageStateAuth",
    "CachedSessionAuth",
    "NoAuth",
    "from_settings",
    "parse_set_cookie",
    "json",
]
