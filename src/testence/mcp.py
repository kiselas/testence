"""A narrow MCP server: what an agent needs to write and prove a Testence test.

``testence mcp --project .`` speaks the Model Context Protocol over stdio (JSON-RPC 2.0,
one message per line). It exposes the loop an agent runs, not the whole framework:

- ``testence_doctor``: is the runtime and the target app reachable;
- ``testence_snapshot``: open a page and list what is on it, each element with the
  ``Target`` that addresses it and whether that Target is unique;
- ``testence_click`` / ``testence_fill``: try an interaction before writing it down;
- ``testence_run``: run pytest through ``testence run`` and get the run back;
- ``testence_inspect``: the outcome of a run;
- ``testence_oracle_suggest``: the API checks a finished run implies.

Nothing here calls a model, and the tests an agent writes still run without one
(ADR-0006). Page text goes through the project's redaction policy before it reaches the
agent, and a filled value is never echoed. stdout carries protocol messages only.
"""

from __future__ import annotations

import json
import secrets
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, TextIO

from testence import __version__

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
_TEXT_LIMIT = 20_000
_MAX_ELEMENTS = 200
_RUN_TIMEOUT_S = 900

_TARGET_SCHEMA: dict[str, Any] = {
    "type": "object",
    "description": "Element address, as testence_snapshot returns it.",
    "properties": {
        "kind": {"enum": ["role", "label", "text", "testid", "placeholder", "css"]},
        "value": {"type": "string"},
        "name": {"type": "string", "description": "accessible name, for kind=role"},
        "nth": {"type": "integer", "description": "which of several matches, from 0"},
        "exact": {"type": "boolean"},
        "within": {
            "type": "object",
            "description": "Parent Target; same fields, optionally nested",
        },
    },
    "required": ["kind", "value"],
    "additionalProperties": False,
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "testence_status",
        "description": "Locate the installed package, project settings and declared parallel policy.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "testence_debug",
        "description": "Preflight one exact pytest node, run it in a fresh process and return failure ARIA and phase timings. Multiple cases require explicit opt-in.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "node": {"type": "string"},
                "workers": {"type": "integer", "minimum": 1, "maximum": 16, "default": 1},
                "allow_multiple": {"type": "boolean", "default": False},
                "browser_reuse": {"type": "boolean", "default": False},
                "timeout_s": {"type": "integer", "minimum": 1, "maximum": 900, "default": 300},
            },
            "required": ["node"],
        },
    },
    {
        "name": "testence_doctor",
        "description": "Check the Testence runtime. With target=true also reach the app's "
        "base_url, check the credentials and try the login once.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {"target": {"type": "boolean", "default": False}},
        },
    },
    {
        "name": "testence_snapshot",
        "description": "Open a page (a path on base_url or an absolute URL; omit to keep the "
        "current one) and list its interactive elements. Each element carries the Target "
        "that addresses it, the Python that spells it, and how many elements it matches "
        "(unique=true means it can be used as is). components lists the kit components it "
        "recognizes (react-select, Koobiq, react-aria, React Flow), each with the kit line "
        'that addresses it, such as koobiq.select(ex, "Mode"). Use components_only for '
        "ARIA and kit hints without ordinary Target enumeration or uniqueness checks. "
        "For polling apps, settle=false skips network idle. Wait for readiness with testence_wait.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "url": {"type": "string"},
                "limit": {"type": "integer", "default": 60, "minimum": 1, "maximum": _MAX_ELEMENTS},
                "components_only": {"type": "boolean", "default": False},
                "settle": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "testence_click",
        "description": "Click an element in the exploration browser, to see what happens "
        "before writing the step. Use settle=false with testence_wait or testence_wait_ws "
        "when the expected effect is known. Do not repeat the click on timeout.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "target": _TARGET_SCHEMA,
                "settle": {"type": "boolean", "default": True},
            },
            "required": ["target"],
        },
    },
    {
        "name": "testence_wait",
        "description": "Wait for visibility (default), hidden, enabled, disabled, exact text "
        "(state=text plus text), or a matching element count (state=count plus count). "
        "Returns elapsed_ms. A timeout is a tool error. Default timeout is 3000 ms.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "target": _TARGET_SCHEMA,
                "state": {"enum": ["visible", "hidden", "enabled", "disabled", "text", "count"]},
                "text": {"type": "string"},
                "count": {"type": "integer", "minimum": 0},
                "timeout_ms": {"type": "integer", "minimum": 1, "maximum": 30000},
            },
            "required": ["target"],
        },
    },
    {
        "name": "testence_wait_view",
        "description": "Wait for all 1–16 DOM conditions in the same frame sample after one "
        "action. Each check needs css or testid and one of text, value, attributes, texts "
        "(ordered), texts_any_order (duplicates count), or count (includes hidden elements). "
        "Except for count, matches must be visible. Include a positive readiness signal. "
        "Use seeded expectations and an explicit hydration marker when available.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "checks": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "css": {"type": "string"},
                            "testid": {"type": "string"},
                            "text": {"type": "string"},
                            "value": {"type": "string"},
                            "count": {"type": "integer", "minimum": 0},
                            "texts": {"type": "array", "items": {"type": "string"}},
                            "texts_any_order": {"type": "array", "items": {"type": "string"}},
                            "attributes": {"type": "object"},
                        },
                    },
                },
                "timeout_ms": {"type": "integer", "minimum": 1, "maximum": 30000},
            },
            "required": ["checks"],
        },
    },
    {
        "name": "testence_ws_mark",
        "description": "Call before one action in the open browser. Pass the returned mark to "
        "testence_wait_ws. The session keeps the last 64 marks.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "testence_wait_ws",
        "description": "Wait for a delivered text frame after mark. Supply JSON fields, a "
        "Socket.IO event (namespace defaults to /), or payload_contains. Criteria are combined. "
        "path compares the exact URL path. fields matches a JSON object or first event argument. "
        "Returns received and elapsed_ms without the frame. Default timeout is 3000 ms.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "mark": {"type": "string"},
                "path": {"type": "string"},
                "payload_contains": {"type": "string"},
                "fields": {"type": "object"},
                "event": {"type": "string"},
                "namespace": {"type": "string"},
                "timeout_ms": {"type": "integer", "minimum": 1, "maximum": 30000},
            },
            "required": ["mark"],
        },
    },
    {
        "name": "testence_fill",
        "description": "Fill a field in the exploration browser. The value is not echoed back.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {"target": _TARGET_SCHEMA, "value": {"type": "string"}},
            "required": ["target", "value"],
        },
    },
    {
        "name": "testence_run",
        "description": "Run pytest through `testence run` in the project and return the run: "
        "exit code, run directory and its summary. Arguments go to pytest unchanged.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "pytest_args": {"type": "array", "items": {"type": "string"}, "default": []},
                "timeout_s": {
                    "type": "integer",
                    "default": 300,
                    "minimum": 1,
                    "maximum": _RUN_TIMEOUT_S,
                },
            },
        },
    },
    {
        "name": "testence_inspect",
        "description": "The outcome of a run directory: execution and assurance counts, "
        "integrity errors, evidence packs of failures, flaky tests, measured slow steps and "
        "possible fixed waits with source lines and suggestions.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {"run_dir": {"type": "string"}},
            "required": ["run_dir"],
        },
    },
    {
        "name": "testence_oracle_suggest",
        "description": "The API checks a finished run implies: per successful mutation the "
        "read that proves it and a save_and_verify_state call to complete.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {"run_dir": {"type": "string"}},
            "required": ["run_dir"],
        },
    },
]


_SCHEMAS = {tool["name"]: tool["inputSchema"] for tool in TOOLS}
_TARGET_FIELDS: tuple[str, ...] = tuple(_TARGET_SCHEMA["properties"])
_TYPE_NAMES = {
    "object": "an object",
    "string": "a string",
    "integer": "an integer",
    "boolean": "a boolean",
    "array": "a list",
}


class ToolError(Exception):
    """A tool failed in a way the agent should read; it is a result, not a crash."""

    def __init__(self, message: str, *, payload: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.payload = payload


class _WsTimeout(ToolError):
    """A timeout generated here, with a privacy-safe response."""


def _check(value: Any, schema: dict[str, Any], path: str) -> None:
    """Hold arguments to the tool's ``inputSchema``, so a wrong type or a misspelt key
    is named instead of silently ignored or failing deep inside the tool.

    Only what the schemas above use: ``type``, ``enum``, ``minimum``/``maximum``,
    ``items``, ``properties``, ``required`` and ``additionalProperties: false``.
    """
    kind = schema.get("type")
    if kind is not None:
        wanted = _TYPE_NAMES[kind]
        if kind == "integer" and "minimum" in schema and "maximum" in schema:
            wanted += f" between {schema['minimum']} and {schema['maximum']}"
        if kind == "array" and schema.get("items", {}).get("type") == "string":
            wanted += " of strings"
        expected = {"object": dict, "string": str, "array": list}.get(kind)
        matches = (
            type(value) is int  # bool is an int to Python, never to JSON Schema
            if kind == "integer"
            else type(value) is bool
            if kind == "boolean"
            else isinstance(value, expected)  # type: ignore[arg-type]
        )
        if not matches:
            raise ToolError(f"{path} must be {wanted}")
        if kind == "integer" and not (
            schema.get("minimum", value) <= value <= schema.get("maximum", value)
        ):
            raise ToolError(f"{path} must be {wanted}")
    if "enum" in schema and value not in schema["enum"]:
        raise ToolError(f"{path} must be one of: {', '.join(map(str, schema['enum']))}")
    if kind == "array" and "items" in schema:
        for index, item in enumerate(value):
            _check(item, schema["items"], f"{path}[{index}]")
    if kind != "object":
        return
    properties: dict[str, Any] = schema.get("properties", {})
    prefix = f"{path}." if path else ""
    if schema.get("additionalProperties") is False:
        unknown = sorted(set(value) - set(properties))
        if unknown:
            where = f"{path} has no field" if path else "unknown argument"
            known = ", ".join(properties) or "none"
            raise ToolError(f"{where} {unknown[0]!r}; expected: {known}")
    for key in schema.get("required", ()):
        if key not in value:
            raise ToolError(f"{prefix}{key} is required")
    for key, nested in properties.items():
        if key in value:
            _check(value[key], nested, f"{prefix}{key}")


class McpServer:
    """One project, one lazily started exploration browser."""

    def __init__(
        self,
        project: Path | str = ".",
        *,
        headed: bool = False,
        engine_factory: Callable[[Any], Any] | None = None,
    ) -> None:
        self.project = Path(project).resolve()
        self.headed = headed
        self._engine_factory = engine_factory
        self._engine: Any = None
        self._settings: Any = None
        self._initialized = False
        self._ws_marks: dict[str, int] = {}

    # -- protocol ---------------------------------------------------------------------

    def handle(self, message: Any) -> dict[str, Any] | None:
        """One JSON-RPC message in, its response out (``None`` for a notification)."""
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return self._error(None, -32600, "invalid request")
        method = message.get("method")
        request_id = message.get("id")
        if not isinstance(method, str):
            return self._error(request_id, -32600, "invalid request")
        if request_id is None:  # a notification is never answered
            if method == "notifications/initialized":
                self._initialized = True
            return None
        params = message.get("params", {})
        if not isinstance(params, dict):
            return self._error(request_id, -32602, "params must be an object")
        try:
            if method == "initialize":
                return self._result(request_id, self._initialize(params))
            if method == "ping":
                return self._result(request_id, {})
            if method == "tools/list":
                return self._result(request_id, {"tools": TOOLS})
            if method == "tools/call":
                return self._result(request_id, self._call(params))
        except ToolError as exc:
            return self._result(
                request_id,
                self._tool_result(
                    json.dumps(exc.payload) if exc.payload is not None else str(exc),
                    error=True,
                    structured=exc.payload is not None,
                ),
            )
        return self._error(request_id, -32601, f"method not found: {method}")

    def serve(self, reader: TextIO, writer: TextIO) -> None:
        """Answer one message per line until the client closes the input."""
        try:
            for line in reader:
                if not line.strip():
                    continue
                reply: dict[str, Any] | None
                try:
                    message = json.loads(line)
                except ValueError:
                    reply = self._error(None, -32700, "parse error")
                else:
                    reply = self.handle(message)
                if reply is not None:
                    writer.write(json.dumps(reply, separators=(",", ":")))
                    writer.write("\n")
                    writer.flush()
        finally:
            self.close()

    def close(self) -> None:
        self._ws_marks.clear()
        engine, self._engine = self._engine, None
        if engine is not None:
            try:
                engine.stop()
            except Exception:  # noqa: BLE001 - shutdown is best effort
                pass

    @staticmethod
    def _result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    @staticmethod
    def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}

    def _initialize(self, params: dict[str, Any]) -> dict[str, Any]:
        asked = params.get("protocolVersion")
        return {
            "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "testence", "version": __version__},
            "instructions": (
                "Explore with testence_snapshot, try steps with testence_click and "
                "testence_fill, write ordinary pytest with the `ex` fixture, run it with "
                "testence_run, read it with testence_inspect, and turn what the app sent "
                "into API checks with testence_oracle_suggest."
            ),
        }

    def _call(self, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        arguments = params.get("arguments") or {}
        handlers: dict[str, Callable[[dict[str, Any]], Any]] = {
            "testence_doctor": self._doctor,
            "testence_snapshot": self._snapshot,
            "testence_click": self._click,
            "testence_fill": self._fill,
            "testence_wait": self._wait,
            "testence_wait_view": self._wait_view,
            "testence_ws_mark": self._ws_mark,
            "testence_wait_ws": self._wait_ws,
            "testence_run": self._run,
            "testence_status": self._status,
            "testence_debug": self._debug,
            "testence_inspect": self._inspect,
            "testence_oracle_suggest": self._oracle_suggest,
        }
        handler = handlers.get(str(name))
        if handler is None:
            raise ToolError(f"unknown tool {name!r}; known: {', '.join(sorted(handlers))}")
        if not isinstance(arguments, dict):
            raise ToolError("tool arguments must be an object")
        started = time.monotonic()
        try:
            _check(arguments, _SCHEMAS[str(name)], "")
            payload = handler(arguments)
        except Exception as exc:  # noqa: BLE001 - the agent reads the reason
            if name == "testence_wait_ws":
                if isinstance(exc, _WsTimeout):
                    raise
                raise ToolError(
                    "WebSocket wait failed",
                    payload={
                        "received": False,
                        "elapsed_ms": round((time.monotonic() - started) * 1000, 2),
                        "error": "WebSocket wait failed",
                    },
                ) from exc
            if name == "testence_wait" and not (
                isinstance(exc, ToolError) and exc.payload is not None
            ):
                raise ToolError(
                    "element wait failed",
                    payload={
                        "satisfied": False,
                        "elapsed_ms": round((time.monotonic() - started) * 1000, 2),
                        "error": str(exc),
                    },
                ) from exc
            if isinstance(exc, ToolError):
                raise
            first = str(exc).strip().splitlines()[0] if str(exc).strip() else ""
            raise ToolError(f"{type(exc).__name__}: {first}") from exc
        return self._tool_result(json.dumps(payload, ensure_ascii=False, indent=1))

    def _tool_result(
        self, text: str, *, error: bool = False, structured: bool = False
    ) -> dict[str, Any]:
        """Apply the same privacy boundary to every success and failure response."""
        from testence.evidence.sanitize import sanitize, sanitize_text

        try:
            settings = self._load_settings()
            secrets = settings.redaction_values()
            policy = settings.redaction_policy()
        except Exception:  # noqa: BLE001 - invalid privacy policy must fail closed
            text = "cannot return tool details: fix the project's redaction configuration"
            error = True
        else:
            if error and not structured:
                text = sanitize_text(text, secrets=secrets, policy=policy, limit=_TEXT_LIMIT)
            else:
                # Redact the document before serializing it. Clipping serialized JSON
                # could break its syntax; limits apply to individual string fields.
                payload = sanitize(
                    json.loads(text), secrets=secrets, policy=policy, limit=_TEXT_LIMIT
                )
                text = json.dumps(payload, ensure_ascii=False, indent=1)
        return {"content": [{"type": "text", "text": text}], "isError": error}

    # -- tools ------------------------------------------------------------------------

    def _status(self, arguments: dict[str, Any]) -> dict[str, Any]:
        from testence.debug import project_status

        return project_status(self.project)

    def _debug(self, arguments: dict[str, Any]) -> dict[str, Any]:
        from testence.debug import debug

        node = arguments.get("node")
        multiple = arguments.get("allow_multiple", False)
        if not isinstance(node, str) or type(multiple) is not bool:
            raise ToolError("debug requires a string node and boolean allow_multiple")
        return debug(
            self.project,
            node,
            workers=arguments.get("workers", 1),
            allow_multiple=multiple,
            timeout_s=arguments.get("timeout_s", 300),
            browser_reuse=arguments.get("browser_reuse", False),
        )

    def _load_settings(self) -> Any:
        if self._settings is None:
            from testence.config import Settings

            settings = Settings.load(self.project)
            settings.headed = self.headed
            self._settings = settings
        return self._settings

    def _clean(self, text: str, limit: int = _TEXT_LIMIT) -> str:
        """Page text as the agent may see it: the project's redaction, bounded."""
        from testence.evidence.sanitize import sanitize_text

        settings = self._load_settings()
        return sanitize_text(
            text,
            secrets=settings.redaction_values(),
            policy=settings.redaction_policy(),
            limit=limit,
        )

    def _session(self) -> Any:
        """The exploration browser: started and signed in on first use."""
        if self._engine is not None:
            return self._engine
        from testence.auth import from_settings
        from testence.engine import create_engine

        settings = self._load_settings()
        engine = (self._engine_factory or create_engine)(settings)
        engine.start()
        try:
            if str(settings.auth or "none").strip().lower() != "none":
                from_settings(settings).authenticate(engine)
        except BaseException:
            engine.stop()
            raise
        self._engine = engine
        return engine

    @staticmethod
    def _target(raw: Any) -> Any:
        from testence.engine import Target
        from testence.engine.protocol import TARGET_KINDS

        if not isinstance(raw, dict):
            raise ToolError("target must be an object with kind and value")
        unknown = sorted(set(raw) - set(_TARGET_FIELDS))
        if unknown:
            raise ToolError(
                f"target has no field {unknown[0]!r}; expected: {', '.join(_TARGET_FIELDS)}"
            )
        if raw.get("kind") not in TARGET_KINDS:
            raise ToolError(f"target.kind must be one of: {', '.join(TARGET_KINDS)}")
        if not isinstance(raw.get("value"), str) or not raw["value"]:
            raise ToolError("target.value must be a non-empty string")
        nth = raw.get("nth")
        if nth is not None and type(nth) is not int:
            raise ToolError("target.nth must be an integer")
        exact = raw.get("exact")
        if exact is not None and type(exact) is not bool:
            raise ToolError("target.exact must be a boolean")
        return Target(
            raw["kind"],
            raw["value"],
            name=raw.get("name") or None,
            nth=nth if isinstance(nth, int) else None,
            exact=exact,
            within=McpServer._target(raw["within"]) if raw.get("within") is not None else None,
        )

    def _doctor(self, arguments: dict[str, Any]) -> dict[str, Any]:
        from testence.application import doctor

        result = doctor(self.project, target=bool(arguments.get("target")))
        if not result.get("ok"):
            failed = [item["name"] for item in result.get("checks", []) if not item["ok"]]
            raise ToolError(f"doctor failed: {', '.join(failed) or 'see checks'}", payload=result)
        return result

    def _snapshot(self, arguments: dict[str, Any]) -> dict[str, Any]:
        from testence.discovery import snapshot

        engine = self._session()
        url = arguments.get("url")
        if url:
            engine.goto(str(url))
        return snapshot(
            engine,
            self._load_settings(),
            limit=arguments.get("limit", 60),
            components_only=arguments.get("components_only", False),
            settle=arguments.get("settle", True),
        )

    def _click(self, arguments: dict[str, Any]) -> dict[str, Any]:
        target = self._target(arguments.get("target"))
        engine = self._session()
        self._interact(engine, f"click {target.describe()}", target, engine.click)
        if arguments.get("settle", True):
            engine.settle(1_500)
        return {"clicked": target.describe(), "url": engine.current_url()}

    def _wait(self, arguments: dict[str, Any]) -> dict[str, Any]:
        from testence.engine.conditions import validate_wait, wait_for

        target = self._target(arguments["target"])
        kwargs = {
            key: arguments[key]
            for key in ("state", "text", "count", "timeout_ms")
            if key in arguments
        }
        validate_wait(**kwargs)
        started = time.monotonic()
        engine = self._session()
        try:
            wait_for(engine, target, **kwargs)
        except AssertionError as exc:
            elapsed = round((time.monotonic() - started) * 1000, 2)
            raise ToolError(
                "element wait timeout",
                payload={"satisfied": False, "elapsed_ms": elapsed, "error": "timeout"},
            ) from exc
        except Exception as exc:
            elapsed = round((time.monotonic() - started) * 1000, 2)
            raise ToolError(
                "element wait failed",
                payload={"satisfied": False, "elapsed_ms": elapsed, "error": "wait failed"},
            ) from exc
        return {"satisfied": True, "elapsed_ms": round((time.monotonic() - started) * 1000, 2)}

    def _wait_view(self, arguments: dict[str, Any]) -> dict[str, Any]:
        from testence.engine.view import validate_view

        checks = arguments["checks"]
        timeout = arguments.get("timeout_ms", 3000)
        validate_view(checks, timeout)
        started = time.monotonic()
        try:
            self._session().wait_for_view(checks, timeout_ms=timeout)
        except Exception as exc:
            reason = "timeout" if isinstance(exc, AssertionError) else "view wait failed"
            raise ToolError(
                reason,
                payload={
                    "satisfied": False,
                    "error": reason,
                    "elapsed_ms": round((time.monotonic() - started) * 1000, 2),
                },
            ) from None
        return {"satisfied": True, "elapsed_ms": round((time.monotonic() - started) * 1000, 2)}

    def _ws_mark(self, arguments: dict[str, Any]) -> dict[str, Any]:
        if self._engine is None:
            raise ToolError("open a browser before marking WebSocket events")
        try:
            position = self._engine.ws_mark()
        except Exception as exc:
            raise ToolError("could not mark WebSocket events") from exc
        token = secrets.token_urlsafe(24)
        if len(self._ws_marks) >= 64:
            del self._ws_marks[next(iter(self._ws_marks))]
        self._ws_marks[token] = position
        return {"mark": token}

    def _wait_ws(self, arguments: dict[str, Any]) -> dict[str, Any]:
        from testence.engine.ws_match import WsMatch

        started = time.monotonic()
        mark = arguments["mark"]
        if self._engine is None or mark not in self._ws_marks:
            raise ValueError("unknown or expired mark")
        kwargs = {
            key: arguments[key]
            for key in ("path", "payload_contains", "fields", "event", "namespace")
            if key in arguments
        }
        matcher = WsMatch(**kwargs)
        result = self._engine.wait_for_ws(
            matcher, since=self._ws_marks[mark], timeout_ms=arguments.get("timeout_ms", 3000)
        )
        if result is None:
            raise _WsTimeout(
                "WebSocket wait timeout",
                payload={
                    "received": False,
                    "elapsed_ms": round((time.monotonic() - started) * 1000, 2),
                    "error": "timeout",
                },
            )
        return {
            "received": True,
            "elapsed_ms": round((time.monotonic() - started) * 1000, 2),
        }

    def _fill(self, arguments: dict[str, Any]) -> dict[str, Any]:
        value = arguments.get("value")
        if not isinstance(value, str):
            raise ToolError("value must be a string")
        target = self._target(arguments.get("target"))
        engine = self._session()
        self._interact(
            engine, f"fill {target.describe()}", target, engine.fill, value, hidden=value
        )
        return {"filled": target.describe(), "characters": len(value)}

    @staticmethod
    def _interact(
        engine: Any,
        intent: str,
        target: Any,
        action: Callable[..., Any],
        *args: Any,
        hidden: str = "",
    ) -> None:
        """Run one interaction; on failure answer as the ``ex`` step would: what the
        target matched and the targets that address similar elements, then the cause."""
        from testence.dsl.steps import StepFailed, describe_matches

        try:
            action(target, *args)
        except Exception as exc:  # noqa: BLE001 - the agent reads the reason
            matches = describe_matches(engine, target)
            message = str(StepFailed(intent, exc, target, matches))
            if hidden:
                # A filled value is never echoed, not even inside the engine's error.
                message = message.replace(json.dumps(hidden), '"<value>"')
                if len(hidden) >= 4:
                    message = message.replace(hidden, "<value>")
            raise ToolError(
                message,
                payload={"error": message, "target": target.describe(), "matches": matches},
            ) from exc

    def _run_dir(self, raw: Any) -> Path:
        if not isinstance(raw, str) or not raw:
            raise ToolError("run_dir must be a path such as runs/r-123")
        path = (self.project / raw).resolve()
        try:
            path.relative_to(self.project)
        except ValueError as exc:
            raise ToolError("run_dir must be inside the project") from exc
        return path

    def _run(self, arguments: dict[str, Any]) -> dict[str, Any]:
        from testence._process import run_owned
        from testence.application import inspect_run
        from testence.evidence import new_run_id

        args = arguments.get("pytest_args") or []
        if not isinstance(args, list) or not all(isinstance(item, str) for item in args):
            raise ToolError("pytest_args must be a list of strings")
        timeout = arguments.get("timeout_s", 300)
        if type(timeout) is not int or not 1 <= timeout <= _RUN_TIMEOUT_S:
            raise ToolError("timeout_s must be an integer between 1 and 900")
        run_id = new_run_id()
        command = [
            sys.executable,
            "-m",
            "testence.cli",
            "run",
            "--project",
            str(self.project),
            "--run-id",
            run_id,
            "--",
            *args,
        ]
        completed = run_owned(command, cwd=self.project, timeout=timeout)
        run_dir = self.project / "runs" / run_id
        summary: Any = None
        if run_dir.is_dir():
            try:
                summary = inspect_run(run_dir)
            except Exception as exc:  # noqa: BLE001 - reported next to the output
                summary = {"error": f"{type(exc).__name__}: {exc}"}
        payload = {
            "exit_code": completed.returncode,
            "run_dir": f"runs/{run_id}" if run_dir.is_dir() else None,
            "summary": summary,
            "output_tail": self._clean(completed.stdout[-4_000:] + completed.stderr[-2_000:]),
        }
        if completed.timed_out:
            payload.update(timed_out=True, error=f"the run did not finish within {timeout} s")
            raise ToolError(str(payload["error"]), payload=payload)
        return payload

    def _inspect(self, arguments: dict[str, Any]) -> dict[str, Any]:
        from testence.application import ApplicationError, inspect_run

        try:
            return inspect_run(self._run_dir(arguments.get("run_dir")))
        except ApplicationError as exc:
            raise ToolError(str(exc)) from exc

    def _oracle_suggest(self, arguments: dict[str, Any]) -> dict[str, Any]:
        from testence.oracle_suggest import suggest_run

        try:
            return suggest_run(self._run_dir(arguments.get("run_dir")))
        except (OSError, ValueError) as exc:
            raise ToolError(str(exc)) from exc


def main(project: Path | str = ".", *, headed: bool = False) -> int:
    server = McpServer(project, headed=headed)
    for stream in (sys.stdin, sys.stdout):
        # The protocol is UTF-8 whatever the console's code page is.
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")
    stream_in = sys.stdin
    stream_out = sys.stdout
    # Anything a library prints must not corrupt the protocol channel.
    sys.stdout = sys.stderr
    try:
        server.serve(stream_in, stream_out)
    finally:
        sys.stdout = stream_out
    return 0
