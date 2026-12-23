"""Fail-fast authoring readiness for PlanSpec scenarios.

The browser is deliberately absent from this module.  Readiness answers the cheaper
question first: does this target have the routes, fixtures, credentials, capabilities,
and oracle adapters needed to author the requested scenarios honestly?
"""

from __future__ import annotations

import hashlib
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse, urlsplit, urlunsplit

from .config import Settings
from .contracts import READINESS_REPORT_SCHEMA, DocumentError, PlanSpec, load_plan, loads_document
from .engine import create_engine, engine_capabilities

_BUILTIN_ORACLES = {
    "ui": "browser.dom",
    "network": "browser.network",
}
_CHECK_TYPES = frozenset({"env", "file", "http"})
_HttpParameters = tuple[str, set[int], int]
_REDIRECTS = frozenset({301, 302, 303, 307, 308})


class ReadinessError(ValueError):
    """The readiness configuration is invalid and no result can be trusted."""


@dataclass(frozen=True)
class ReadinessConfig:
    checks: tuple[dict[str, Any], ...]
    scenarios: dict[str, tuple[str, ...]]
    oracle_adapters: frozenset[str]
    require_scenario_checks: bool
    # Only request configuration, scoped to this load. Never reuse responses.
    http: dict[str, _HttpParameters] = field(default_factory=dict, repr=False)


@dataclass(frozen=True, kw_only=True)
class ReadinessScope:
    """Explicit, exhaustive inventory for read-only preparation across related plans.

    Common checks guard every scenario. Only reviewed HTTP probes mapped
    exclusively to other scenarios can be omitted from this plan's report.
    """

    common: tuple[str, ...]
    scenario_http: tuple[str, ...]

    def resolve(
        self, config: ReadinessConfig, plan: PlanSpec, settings: Settings
    ) -> ReadinessConfig:
        if not config.require_scenario_checks:
            raise ReadinessError("scoped preparation requires strict scenario mappings")
        if not self.common:
            raise ReadinessError("scope.common must name at least one shared prerequisite")
        for group in (self.common, self.scenario_http):
            if not isinstance(group, tuple) or not all(isinstance(x, str) and x for x in group):
                raise ReadinessError("scope requires tuples of check IDs")
        declared = self.common + self.scenario_http
        if len(set(declared)) != len(declared) or set(declared) != {c["id"] for c in config.checks}:
            raise ReadinessError("scope must classify each configured check exactly once")
        if any(not refs for refs in config.scenarios.values()):
            raise ReadinessError("scoped preparation requires non-empty scenario mappings")
        local = set(self.scenario_http)
        mapped = {key for refs in config.scenarios.values() for key in refs}
        if not local <= mapped:
            raise ReadinessError("scope.scenario_http contains unmapped checks")
        for check in config.checks:
            if "fix" in check:
                raise ReadinessError("scoped preparation does not permit fix recipes")
            if check["type"] == "http":
                if check["id"] not in config.http:
                    _http_parameters(check, settings)
            elif check["id"] in local:
                raise ReadinessError("file and environment checks must be common")

        scenarios = {}
        selected = set(self.common)
        for scenario in plan.scenarios:
            references = config.scenarios.get(scenario.id)
            if not references:
                raise ReadinessError(f"missing readiness mapping for {scenario.id}")
            scenarios[scenario.id] = tuple(dict.fromkeys(references + self.common))
            selected.update(references)
        checks = tuple(check for check in config.checks if check["id"] in selected)
        return ReadinessConfig(checks, scenarios, config.oracle_adapters, True, config.http)


def _strings(value: Any, label: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise ReadinessError(f"{label} must be an array of non-empty strings")
    if len(set(value)) != len(value):
        raise ReadinessError(f"{label} must not contain duplicates")
    return tuple(value)


def _load_config(settings: Settings, plan: PlanSpec) -> ReadinessConfig:
    if settings.project_id != plan.project_id:
        raise ReadinessError(
            f"profile project_id {settings.project_id!r} does not match plan {plan.project_id!r}"
        )
    raw = settings.extra.get("readiness")
    if raw is None:
        raw = {
            "schema": "testence/readiness/1",
            "checks": [],
            "scenarios": {},
            "oracle_adapters": [],
        }
    if not isinstance(raw, dict):
        raise ReadinessError("testence settings must define a readiness object")
    unknown = sorted(
        set(raw) - {"schema", "checks", "scenarios", "oracle_adapters", "require_scenario_checks"}
    )
    if unknown:
        raise ReadinessError("readiness has unknown field(s): " + ", ".join(unknown))
    if raw.get("schema") != "testence/readiness/1":
        raise ReadinessError("readiness.schema must be 'testence/readiness/1'")

    raw_checks = raw.get("checks", [])
    if not isinstance(raw_checks, list):
        raise ReadinessError("readiness.checks must be an array")
    checks: list[dict[str, Any]] = []
    http: dict[str, _HttpParameters] = {}
    ids: set[str] = set()
    for index, item in enumerate(raw_checks):
        label = f"readiness.checks[{index}]"
        if not isinstance(item, dict):
            raise ReadinessError(f"{label} must be an object")
        check_id = item.get("id")
        kind = item.get("type")
        if not isinstance(check_id, str) or not check_id:
            raise ReadinessError(f"{label}.id must be a non-empty string")
        if check_id in ids:
            raise ReadinessError(f"readiness check ID {check_id!r} is duplicated")
        if not isinstance(kind, str) or kind not in _CHECK_TYPES:
            raise ReadinessError(f"{label}.type must be one of: {', '.join(sorted(_CHECK_TYPES))}")
        allowed = {
            "env": {"id", "type", "variables", "fix"},
            "file": {"id", "type", "path", "fix"},
            "http": {
                "id",
                "type",
                "url",
                "path",
                "status",
                "timeout_ms",
                "connect_timeout_ms",
                "redirects",
                "json_pointer",
                "equals",
                "fix",
            },
        }[kind]
        extra = sorted(set(item) - allowed)
        if extra:
            raise ReadinessError(f"{label} has unknown field(s): {', '.join(extra)}")
        if "fix" in item:
            _validate_fix(item["fix"], f"{label}.fix")
        # A bad final check must not let earlier probes or repairs start.
        if kind == "http":
            http[check_id] = _http_parameters(item, settings)
        elif kind == "env":
            if not _strings(item.get("variables"), f"readiness check {check_id}.variables"):
                raise ReadinessError(f"readiness check {check_id}.variables must not be empty")
        elif not isinstance(item.get("path"), str) or not item["path"]:
            raise ReadinessError(f"readiness check {check_id}.path must be a non-empty string")
        ids.add(check_id)
        checks.append(dict(item))

    raw_scenarios = raw.get("scenarios", {})
    if not isinstance(raw_scenarios, dict):
        raise ReadinessError("readiness.scenarios must be an object")
    scenarios: dict[str, tuple[str, ...]] = {}
    for scenario_id, references in raw_scenarios.items():
        parsed = _strings(references, f"readiness.scenarios.{scenario_id}")
        unknown_checks = sorted(set(parsed) - ids)
        if unknown_checks:
            raise ReadinessError(
                f"readiness.scenarios.{scenario_id} references unknown check(s): "
                + ", ".join(unknown_checks)
            )
        scenarios[scenario_id] = parsed
    # Check before scope resolution can add common checks. Neither a relaxed
    # project nor an unrelated check with a passing result can waive the plan.
    requirements = plan.readiness_requirements()
    for scenario_id, required in requirements.items():
        missing = sorted(set(required).difference(scenarios.get(scenario_id, ())))
        if missing:
            raise ReadinessError(
                f"{scenario_id} missing required readiness checks: {', '.join(missing)}"
            )

    adapters = frozenset(_strings(raw.get("oracle_adapters", []), "readiness.oracle_adapters"))
    unknown_oracles = sorted(adapters - {"api", "a11y", "custom", "visual"})
    if unknown_oracles:
        raise ReadinessError("unknown oracle adapter(s): " + ", ".join(unknown_oracles))
    strict = raw.get("require_scenario_checks", True)
    if not isinstance(strict, bool):
        raise ReadinessError("readiness.require_scenario_checks must be a boolean")
    config = ReadinessConfig(tuple(checks), scenarios, adapters, strict, http)
    reviewed = plan.readiness_digests(requirements)
    if reviewed:
        actual = _definition_digests(config, set(reviewed))
        changed = sorted(key for key in reviewed if actual.get(key) != reviewed[key])
        if changed:
            raise ReadinessError("readiness definition changed: " + ", ".join(changed))
    return config


def _definition_digests(config: ReadinessConfig, required: set[str]) -> dict[str, str]:
    result = {}
    for check in config.checks:
        key = check["id"]
        if key not in required:
            continue
        definition = dict(check)
        if check["type"] == "http":
            url, statuses, timeout = config.http[key]
            # Keep the configured target too. In particular switching from a
            # relative path to an absolute URL must not silently pin a host.
            parts = urlsplit(url)
            definition["resolved_route"] = [parts.path, parts.query]
            definition["status"] = sorted(statuses)
            definition["timeout_ms"] = timeout
        elif check["type"] == "env":
            definition["variables"] = sorted(check["variables"])
        data = json.dumps(
            ["testence/readiness-definition/1", definition],
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
        result[key] = "sha256:" + hashlib.sha256(data).hexdigest()
    return result


def check_plan_bindings(
    plan: PlanSpec, project: str | Path, *, profile: str | None = None, draft: bool = False
) -> dict[str, Any] | None:
    """Validate the scenario inventory offline. Never issue a readiness receipt."""
    settings = Settings.load(Path(project).resolve(), profile=profile)
    config = _load_config(settings, plan)
    missing = [s.id for s in plan.scenarios if not config.scenarios.get(s.id)]
    if missing:
        raise ReadinessError("missing or empty readiness mapping for " + ", ".join(missing))
    if not draft:
        return None
    needed = plan.readiness_requirements() or {s.id: config.scenarios[s.id] for s in plan.scenarios}
    ids = {c for group in needed.values() for c in group}
    return {
        "x-testence-readiness": {key: list(group) for key, group in needed.items()},
        "x-testence-readiness-digests": _definition_digests(config, ids),
    }


def _validate_fix(value: Any, label: str) -> None:
    if not isinstance(value, dict):
        raise ReadinessError(f"{label} must be an object")
    unknown = sorted(set(value) - {"argv", "cwd", "timeout_ms"})
    if unknown:
        raise ReadinessError(f"{label} has unknown field(s): {', '.join(unknown)}")
    argv = _strings(value.get("argv"), f"{label}.argv")
    if not argv or len(argv) > 64 or any(len(part) > 2_000 for part in argv):
        raise ReadinessError(f"{label}.argv must contain 1..64 bounded arguments")
    cwd = value.get("cwd", ".")
    if not isinstance(cwd, str) or not cwd:
        raise ReadinessError(f"{label}.cwd must be a non-empty string")
    timeout_ms = value.get("timeout_ms", 120_000)
    if not isinstance(timeout_ms, int) or not 100 <= timeout_ms <= 900_000:
        raise ReadinessError(f"{label}.timeout_ms must be 100..900000")


def _json_pointer(document: Any, pointer: str) -> tuple[bool, Any]:
    if pointer == "":
        return True, document
    current = document
    for raw_part in pointer[1:].split("/"):
        part = raw_part.replace("~1", "/").replace("~0", "~")
        if isinstance(current, list):
            if len(part) > len(str(len(current))) or not re.fullmatch(r"0|[1-9][0-9]*", part):
                return False, None
            index = int(part)
            if index >= len(current):
                return False, None
            current = current[index]
        elif isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return False, None
    return True, current


def _json_equal(actual: Any, expected: Any) -> bool:
    # Preserve JSON number equality, but Python also equates true with 1 and
    # false with 0, including inside lists and dictionaries.
    if isinstance(expected, bool) or isinstance(actual, bool):
        return actual is expected
    if isinstance(expected, dict):
        return (
            isinstance(actual, dict)
            and actual.keys() == expected.keys()
            and all(_json_equal(actual[k], v) for k, v in expected.items())
        )
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(actual) == len(expected)
            and all(_json_equal(a, b) for a, b in zip(actual, expected, strict=True))
        )
    return bool(actual == expected)


def _origin(url: str) -> tuple[str, str, int]:
    """Scheme, host and port as ApiClient compares them; ``http://h`` is ``http://h:80``
    and ``h.`` is ``h``. A URL that is not an absolute HTTP(S) one matches nothing."""
    from .api import UnsafeRequestTarget
    from .api import _origin as api_origin

    try:
        scheme, host, port = api_origin(url)
    except UnsafeRequestTarget:
        return "", url, -1
    return scheme, host.rstrip("."), port


def _safe_url(url: str) -> str:
    """Remove query material and user info before a target URL enters a report."""

    parsed = urlsplit(url)
    host = parsed.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    if parsed.port is not None:
        host += f":{parsed.port}"
    return urlunsplit((parsed.scheme, host, parsed.path, "", ""))


def _run_check(
    check: dict[str, Any], *, project: Path, settings: Settings, http: _HttpParameters | None = None
) -> tuple[bool, str]:
    kind = check["type"]
    if kind == "env":
        variables = _strings(check.get("variables"), f"readiness check {check['id']}.variables")
        missing = [
            name
            for name in variables
            if not (os.environ.get(name) or settings.env_values.get(name))
        ]
        return (
            (False, "missing environment variable(s): " + ", ".join(missing))
            if missing
            else (True, f"{len(variables)} required environment variable(s) are set")
        )

    if kind == "file":
        raw_path = check.get("path")
        if not isinstance(raw_path, str) or not raw_path:
            raise ReadinessError(f"readiness check {check['id']}.path must be a non-empty string")
        path = (project / raw_path).resolve()
        if path != project and project not in path.parents:
            raise ReadinessError(f"readiness check {check['id']}.path leaves the project root")
        return path.is_file(), f"file {'exists' if path.is_file() else 'is missing'}: {raw_path}"

    url, statuses, timeout_ms = http or _http_parameters(check, settings)
    return _http_get(check, settings, url, statuses, timeout_ms)


def _route(url: str) -> str:
    parts = urlsplit(url)
    return (parts.path or "/") + ("?" + parts.query if parts.query else "")


def _validate_redirects(check: dict[str, Any], url: str) -> None:
    moves = check["redirects"]
    label = f"readiness check {check['id']}.redirects"
    if not isinstance(moves, list) or len(moves) > 10:
        raise ReadinessError(f"{label} must be a list of up to ten expected hops")
    seen = {_route(url)}
    for i, move in enumerate(moves):
        if (
            not isinstance(move, dict)
            or move.keys() != {"status", "target"}
            or type(move["status"]) is not int
            or move["status"] not in _REDIRECTS
        ):
            raise ReadinessError(f"{label}[{i}] requires a redirect status and target")
        target = move["target"]
        if (
            not isinstance(target, str)
            or not target.startswith("/")
            or target.startswith("//")
            or not re.fullmatch(r"[!-~]+", target)
            or "#" in target
            or "\\" in target
            or target in seen
            or _route(urljoin(url, target)) != target
        ):
            raise ReadinessError(
                f"{label}[{i}] requires a unique absolute path with optional query"
            )
        seen.add(target)


def _http_parameters(check: dict[str, Any], settings: Settings) -> _HttpParameters:
    if "url" in check and "path" in check:
        raise ReadinessError(f"readiness check {check['id']} needs exactly one of url or path")
    path_or_url = check.get("url", check.get("path"))
    if not isinstance(path_or_url, str) or not path_or_url:
        raise ReadinessError(f"readiness check {check['id']} needs url or path")
    try:
        relative = not urlparse(path_or_url).scheme
        url = urljoin(settings.base_url.rstrip("/") + "/", path_or_url.lstrip("/"))
        parsed = urlsplit(url)
        _ = parsed.port
    except ValueError:
        raise ReadinessError(f"readiness check {check['id']} has an invalid URL") from None
    if relative and not settings.base_url:
        raise ReadinessError(
            f"readiness check {check['id']} uses a relative path but profile base_url is empty"
        )
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ReadinessError(f"readiness check {check['id']} URL must use http or https")
    if "redirects" in check:
        _validate_redirects(check, url)
    statuses_raw = check.get("status", 200)
    values = statuses_raw if isinstance(statuses_raw, list) else [statuses_raw]
    if not values or not all(type(item) is int and 100 <= item <= 599 for item in values):
        raise ReadinessError(
            f"readiness check {check['id']}.status must be an HTTP status or array"
        )
    timeout_ms = check.get("timeout_ms", min(settings.timeout_ms, 5_000))
    if not isinstance(timeout_ms, int) or not 100 <= timeout_ms <= 30_000:
        raise ReadinessError(f"readiness check {check['id']}.timeout_ms must be 100..30000")
    if "connect_timeout_ms" in check:
        limit = check["connect_timeout_ms"]
        if type(limit) is not int or not 100 <= limit <= timeout_ms:
            raise ReadinessError(
                f"readiness check {check['id']}.connect_timeout_ms must be 100..{timeout_ms}"
            )
        try:
            local = ipaddress.ip_address(parsed.hostname).is_loopback
        except ValueError:
            local = False
        if not local or parsed.username is not None or "%" in parsed.hostname:
            raise ReadinessError(
                f"readiness check {check['id']}.connect_timeout_ms requires a loopback IP"
            )
    pointer = check.get("json_pointer")
    if "json_pointer" in check or "equals" in check:
        if (
            not isinstance(pointer, str)
            or (pointer and not pointer.startswith("/"))
            or re.search(r"~(?![01])", pointer)
        ):
            raise ReadinessError(
                f"readiness check {check['id']}.json_pointer must be a valid JSON pointer "
                "(use an empty string for the whole response)"
            )
    if "equals" in check:
        try:
            json.dumps(check["equals"], allow_nan=False)
        except (ValueError, TypeError, RecursionError):
            raise ReadinessError(f"readiness check {check['id']}.equals must be JSON") from None
    return url, set(values), timeout_ms


class _LazyHTTPS(urllib.request.HTTPSHandler):
    """Create the default TLS context only if a request actually needs HTTPS."""

    def __init__(self, context: ssl.SSLContext | None):
        urllib.request.AbstractHTTPHandler.__init__(self)
        self.context = context

    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(http.client.HTTPSConnection, req, context=self.context)


class _LoopbackHandler(_LazyHTTPS, urllib.request.HTTPHandler):
    """Limit TCP setup on the original direct request only, before TLS or HTTP."""

    def __init__(
        self, request: urllib.request.Request, limit: float, context: ssl.SSLContext | None
    ):
        super().__init__(context)
        self.request = request
        self.host = request.host
        self.limit = limit

    def do_open(self, http_class: Any, req: urllib.request.Request, **kwargs: Any) -> Any:
        if (
            req is not self.request
            or req.host != self.host
            or req.has_proxy()
            or getattr(req, "_tunnel_host", None)
        ):
            return super().do_open(http_class, req, **kwargs)

        def connection(host: str, **options: Any) -> Any:
            client = http_class(host, **options)
            # http.client uses this per-instance factory before proxy/TLS negotiation.
            # Never change socket defaults or the opener used by other workers.
            create = client._create_connection

            def connect(address: tuple[str, int], timeout: float, source: Any) -> socket.socket:
                sock = create(address, self.limit, source)
                try:
                    sock.settimeout(timeout)
                except BaseException:
                    sock.close()
                    raise
                return sock

            client._create_connection = connect
            return client

        return super().do_open(connection, req, **kwargs)


class _NoFollow(urllib.request.HTTPRedirectHandler):
    """Return each redirect response intact so the caller can decide before the next GET."""

    def http_error_302(self, req: Any, fp: Any, code: int, msg: str, headers: Any) -> Any:
        return fp

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


class _RedirectRejected(Exception):
    pass


def _open_reviewed(
    request: urllib.request.Request,
    check: dict[str, Any],
    timeout: float,
    context: ssl.SSLContext | None,
) -> Any:
    moves = check["redirects"]
    origin = _origin(request.full_url)
    handlers: list[Any] = [_NoFollow()]
    if "connect_timeout_ms" in check:
        handlers.append(_LoopbackHandler(request, check["connect_timeout_ms"] / 1000, context))
    else:
        handlers.append(_LazyHTTPS(context))
    opener = urllib.request.build_opener(*handlers)
    index = 0
    while True:
        try:
            response = opener.open(request, timeout=timeout)
        except urllib.error.HTTPError as error:
            response = error
        if response.status not in _REDIRECTS:
            if index != len(moves):
                response.close()
                raise _RedirectRejected(f"missing redirect at hop {index + 1}")
            return response
        with response:
            code = response.status
            locations = response.headers.get_all("Location", [])
            if len(locations) != 1 or response.headers.get("URI") is not None:
                raise _RedirectRejected(f"invalid redirect at hop {index + 1}")
            location = locations[0]
            if not re.fullmatch(r"[!-~]+", location) or "#" in location or "\\" in location:
                raise _RedirectRejected(f"invalid redirect at hop {index + 1}")
            try:
                url = urljoin(request.full_url, location)
            except ValueError:
                raise _RedirectRejected(f"invalid redirect at hop {index + 1}") from None
            if _origin(url) != origin:
                raise _RedirectRejected("redirected to another origin")
            if index >= len(moves) or moves[index] != {"status": code, "target": _route(url)}:
                raise _RedirectRejected(f"unexpected redirect at hop {index + 1}")
        index += 1
        request = urllib.request.Request(url, method="GET")


def _http_get(
    check: dict[str, Any], settings: Settings, url: str, statuses: set[int], timeout_ms: int
) -> tuple[bool, str]:
    report_url = _safe_url(url)
    context = None
    if not settings.verify_tls:
        context = ssl._create_unverified_context()  # noqa: SLF001 - mirrors browser setting
    elif settings.ca_bundle:
        context = ssl.create_default_context(cafile=settings.ca_bundle)
    request = urllib.request.Request(url, method="GET")
    try:
        if "redirects" in check:
            response = _open_reviewed(request, check, timeout_ms / 1000, context)
        elif "connect_timeout_ms" in check:
            handler = _LoopbackHandler(request, check["connect_timeout_ms"] / 1000, context)
            response = urllib.request.build_opener(handler).open(request, timeout=timeout_ms / 1000)
        else:
            response = urllib.request.urlopen(request, timeout=timeout_ms / 1000, context=context)
    except _RedirectRejected as exc:
        return False, f"GET {report_url} {exc}"
    except urllib.error.HTTPError as exc:
        response = exc
    except (OSError, TimeoutError) as exc:
        return False, f"GET {report_url} failed: {type(exc).__name__}"
    final_url = str(getattr(response, "url", "") or url)
    with response:
        # urllib records followed redirects on the original Request, including
        # a detour that ends at the original address. Also check the final path
        # for openers that return a different URL without populating this map.
        # A byte-identical URL needs no second origin or route parse. The
        # independent history check is still mandatory on a round trip.
        changed = final_url != url
        if changed and _origin(final_url) != _origin(url):
            return False, f"GET {report_url} redirected to another origin"
        if getattr(request, "redirect_dict", None):
            return False, f"GET {report_url} unexpected redirect"
        moves = check.get("redirects")
        if changed or moves:
            expected = moves[-1]["target"] if moves else _route(url)
            if _route(final_url) != expected:
                return False, f"GET {report_url} unexpected redirect"
        status = int(response.status)
        body = response.read(1_048_577)
    if status not in statuses:
        return False, f"GET {report_url} returned {status}; expected {sorted(statuses)}"
    pointer = check.get("json_pointer")
    if pointer is not None:
        if len(body) > 1_048_576:
            return False, f"GET {report_url} response exceeds 1 MiB"
        try:
            document = loads_document(body)
        except DocumentError:
            return False, f"GET {report_url} did not return JSON"
        found, value = _json_pointer(document, pointer)
        if not found:
            return False, f"GET {report_url} has no JSON pointer {pointer}"
        if "equals" in check and not _json_equal(value, check["equals"]):
            return False, f"GET {report_url} JSON pointer {pointer} has an unexpected value"
    return True, f"GET {report_url} returned {status}"


def _apply_fix(check: dict[str, Any], *, project: Path) -> dict[str, Any]:
    fix = check["fix"]
    cwd = (project / fix.get("cwd", ".")).resolve()
    if cwd != project and project not in cwd.parents:
        raise ReadinessError(f"readiness check {check['id']}.fix.cwd leaves the project root")
    if not cwd.is_dir():
        raise ReadinessError(f"readiness check {check['id']}.fix.cwd is not a directory")
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            list(fix["argv"]),
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=fix.get("timeout_ms", 120_000) / 1000,
        )
        status = "applied" if completed.returncode == 0 else "failed"
        exit_code: int | None = int(completed.returncode)
    except (OSError, subprocess.TimeoutExpired):
        status = "failed"
        exit_code = None
    return {
        "check_id": check["id"],
        "status": status,
        "exit_code": exit_code,
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
    }


def _initial_checks(
    config: ReadinessConfig, root: Path, settings: Settings, http_workers: int
) -> dict[str, dict[str, Any]]:
    def observe(check: dict[str, Any]) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            ok, detail = _run_check(
                check, project=root, settings=settings, http=config.http.get(check["id"])
            )
        except ReadinessError:
            raise
        except Exception as exc:
            # HTTP libraries may embed the full request URL in the exception.
            ok, detail = False, type(exc).__name__
        return {
            "id": check["id"],
            "type": check["type"],
            "ok": ok,
            "detail": detail,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        }

    if http_workers == 1:
        return {check["id"]: observe(check) for check in config.checks}

    from concurrent.futures import ThreadPoolExecutor
    from itertools import groupby

    results = {}
    with ThreadPoolExecutor(max_workers=http_workers) as pool:
        for kind, group in groupby(config.checks, key=lambda item: item["type"]):
            if kind != "http":
                for check in group:
                    results[check["id"]] = observe(check)
                continue
            # map returns in declaration order. Drain before any file/env check.
            for row in pool.map(observe, group):
                results[row["id"]] = row
    return results


def prepare_plan(
    plan_path: Path | str,
    project: Path | str = ".",
    *,
    profile: str | None = None,
    backend: str = "playwright-cdp",
    apply_fixes: bool = False,
    http_workers: int = 1,
    scope: ReadinessScope | None = None,
) -> dict[str, Any]:
    """Run all checks by default. Scope and overlap require reviewed, read-only probes."""

    if type(http_workers) is not int or http_workers not in (1, 2):
        raise ReadinessError("http_workers must be 1 or 2")
    if apply_fixes and http_workers != 1:
        raise ReadinessError("apply_fixes requires serial checks (http_workers=1)")
    if scope is not None and (not isinstance(scope, ReadinessScope) or apply_fixes):
        raise ReadinessError("scope requires a ReadinessScope and apply_fixes=False")

    started = time.perf_counter()
    phase_started = started
    plan = load_plan(plan_path)
    timings = {"plan_ms": round((time.perf_counter() - phase_started) * 1000, 1)}

    root = Path(project).resolve()
    phase_started = time.perf_counter()
    settings = Settings.load(root, profile=profile)
    config = _load_config(settings, plan)
    if scope is not None:
        config = scope.resolve(config, plan, settings)
    timings["configuration_ms"] = round((time.perf_counter() - phase_started) * 1000, 1)

    phase_started = time.perf_counter()
    engine = create_engine(settings, backend=backend)
    capabilities = engine_capabilities(engine)
    timings["capabilities_ms"] = round((time.perf_counter() - phase_started) * 1000, 1)
    available_oracles = set(config.oracle_adapters)
    available_oracles.update(
        oracle for oracle, capability in _BUILTIN_ORACLES.items() if capability in capabilities
    )

    phase_started = time.perf_counter()
    results = _initial_checks(config, root, settings, http_workers)
    timings["checks_ms"] = round((time.perf_counter() - phase_started) * 1000, 1)

    phase_started = time.perf_counter()
    fixes: list[dict[str, Any]] = []
    if apply_fixes:
        for check in config.checks:
            if results[check["id"]]["ok"] or "fix" not in check:
                continue
            fixes.append(_apply_fix(check, project=root))
            check_started = time.perf_counter()
            ok, detail = _run_check(
                check, project=root, settings=settings, http=config.http.get(check["id"])
            )
            fixes[-1]["check_ok_after"] = ok
            results[check["id"]] = {
                "id": check["id"],
                "type": check["type"],
                "ok": ok,
                "detail": detail,
                "duration_ms": round((time.perf_counter() - check_started) * 1000, 1),
            }
    timings["fixes_ms"] = round((time.perf_counter() - phase_started) * 1000, 1)

    required_oracles: dict[str, set[str]] = {}
    for assertion in plan.assertions:
        if assertion.required:
            required_oracles.setdefault(assertion.claim_id, set()).add(assertion.oracle)
    scenarios = []
    for scenario in plan.scenarios:
        blockers: list[dict[str, str]] = []
        missing_capabilities = sorted(set(scenario.capabilities) - capabilities)
        if missing_capabilities:
            blockers.append(
                {
                    "kind": "capability",
                    "detail": "missing engine capability: " + ", ".join(missing_capabilities),
                }
            )
        needed_oracles = set().union(
            *(required_oracles.get(claim, set()) for claim in scenario.claims)
        )
        missing_oracles = sorted(needed_oracles - available_oracles)
        if missing_oracles:
            blockers.append(
                {
                    "kind": "oracle",
                    "detail": "missing oracle adapter: " + ", ".join(missing_oracles),
                }
            )
        references = config.scenarios.get(scenario.id)
        if not references and config.require_scenario_checks:
            blockers.append(
                {"kind": "configuration", "detail": "scenario has no readiness check mapping"}
            )
        for check_id in references or ():
            if not results[check_id]["ok"]:
                blockers.append(
                    {"kind": "check", "check_id": check_id, "detail": results[check_id]["detail"]}
                )
        scenarios.append(
            {
                "id": scenario.id,
                "status": "ready" if not blockers else "blocked",
                "checks": list(references or ()),
                "blockers": blockers,
            }
        )

    ready = sum(item["status"] == "ready" for item in scenarios)
    timings["total_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return {
        "schema": READINESS_REPORT_SCHEMA,
        "status": "ready" if ready == len(scenarios) else "blocked",
        "plan": {"id": plan.id, "digest": plan.digest},
        "profile": settings.profile or "(default)",
        "backend": backend,
        "capabilities": sorted(capabilities),
        "oracle_adapters": sorted(available_oracles),
        "checks": list(results.values()),
        "fixes": fixes,
        "scenarios": scenarios,
        "summary": {"ready": ready, "blocked": len(scenarios) - ready, "total": len(scenarios)},
        "timings": timings,
    }
