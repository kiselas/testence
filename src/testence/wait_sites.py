"""Static wait candidates. No test imports, no source lines in evidence."""

from __future__ import annotations

import ast
import tokenize
from functools import lru_cache
from pathlib import Path
from typing import Any


def literal_ms(node: ast.expr | None, scale: int) -> float | int | None:
    if (
        isinstance(node, ast.Constant)
        and isinstance(node.value, (float, int))
        and not isinstance(node.value, bool)
    ):
        value: float | int = node.value * scale
        if 0 <= value <= 2**53:
            return value
    return None


def _sites(tree: ast.Module) -> list[dict[str, Any]]:
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in ("time", "asyncio"):
                    aliases[alias.asname or alias.name] = alias.name
        if isinstance(node, ast.ImportFrom) and node.module in ("time", "asyncio"):
            for alias in node.names:
                if alias.name == "sleep":
                    aliases[alias.asname or alias.name] = node.module + ".sleep"
    rows: list[dict[str, Any]] = []
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call):
            continue
        func = call.func
        method = func.attr if isinstance(func, ast.Attribute) else ""
        name = ""
        if isinstance(func, ast.Name):
            name = aliases.get(func.id, "")
        elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            name = aliases.get(func.value.id, func.value.id) + "." + method
        args = {kw.arg: kw.value for kw in call.keywords}
        first = call.args[0] if call.args else None
        scale = 1
        if name in ("time.sleep", "asyncio.sleep"):
            kind = "sleep"
            value = first or args.get("delay")
            scale = 1000
        elif method == "wait_for_timeout":
            kind = method
            value = first or args.get("timeout")
        elif method == "settle":
            kind = method
            value = first or args.get("timeout_ms")
        elif method in ("go_online", "go_offline") and "drain_ms" in args:
            kind = "drain_ms"
            value = args[kind]
        elif method in (
            "wait_for_load_state",
            "goto",
            "reload",
            "go_back",
            "go_forward",
            "wait_for_url",
            "wait_for_navigation",
        ):
            state = (
                (first or args.get("state"))
                if method == "wait_for_load_state"
                else args.get("wait_until")
            )
            if not isinstance(state, ast.Constant) or state.value != "networkidle":
                continue
            kind = "networkidle"
            value = args.get("timeout")
        else:
            continue
        ms = literal_ms(value, scale)
        if ms == 0 and kind in ("sleep", "wait_for_timeout", "drain_ms"):
            continue
        rows.append(
            {
                "line": call.lineno,
                "kind": kind,
                "literal_ms": ms,
                "duration": "fixed"
                if kind in ("sleep", "wait_for_timeout", "drain_ms")
                else "budget",
            }
        )
    return sorted(rows, key=lambda row: row["line"])


def inspect_source(source: str) -> list[dict[str, Any]]:
    return _sites(ast.parse(source))


@lru_cache(maxsize=128)
def _index(path: Path, digest: str) -> dict[tuple[str, int], list[dict[str, Any]]]:
    # The digest already recorded for the test invalidates this cache in watch mode.
    with tokenize.open(path) as stream:
        tree = ast.parse(stream.read())
    rows = _sites(tree)
    result: dict[tuple[str, int], list[dict[str, Any]]] = {}
    if not rows:
        return result
    functions = [
        n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    for row in rows:
        candidates = [
            fn for fn in functions if fn.lineno <= row["line"] <= (fn.end_lineno or fn.lineno)
        ]
        if candidates:
            owner = max(candidates, key=lambda fn: fn.lineno)
            first = owner.decorator_list[0].lineno if owner.decorator_list else owner.lineno
            result.setdefault((owner.name, first), []).append(row)
    return result


def test_sites(path: Path, digest: str, name: str, first_line: int) -> list[dict[str, Any]]:
    """Read only the collected Python test module during execution, never a ledger path."""
    if not digest or path.suffix != ".py":
        return []
    return _index(path, digest).get((name, first_line), [])
