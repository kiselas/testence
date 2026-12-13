"""Find candidate waits in Python tests without importing the project (Python 3.10+).

Use python bench/wait_inventory.py path/to/tests [path/to/examples ...].
Literal durations are per call site. Loops, fixtures, conditions and polling
mean they must not be added together as an estimate of runtime.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import tokenize
from collections import Counter
from pathlib import Path

EXCLUDE = {"venv", "__pycache__", "node_modules", "site-packages", "build", "dist", "outputs"}
HINTS = {
    "sleep": "Wait for a specific UI state or a correlated effect. Preserve deliberate fault timers.",
    "wait_for_timeout": "Use ex.wait_for for a known state. Keep intentional observation windows.",
    "networkidle": "For polling pages, wait for the data or control that signals readiness.",
    "settle": "Measure actual idle time. Use an explicit condition when the result is known.",
    "drain_ms": "For a known offline frame count use gate.wait_for_dropped before go_online.",
}


def literal_ms(node, scale):
    if isinstance(node, ast.Constant) and type(node.value) in (float, int):
        value = node.value * scale
        if 0 <= value <= 2**53:
            return value
    return None


def inspect_source(source: str):
    tree = ast.parse(source)
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for name in node.names:
                if name.name in ("time", "asyncio"):
                    aliases[name.asname or name.name] = name.name
        if isinstance(node, ast.ImportFrom) and node.module in ("time", "asyncio"):
            for name in node.names:
                if name.name == "sleep":
                    aliases[name.asname or name.name] = node.module + ".sleep"
    rows = []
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


def scan(paths):
    files = set()
    errors = []

    def unreadable(err):
        errors.append({"file": err.filename, "error": type(err).__name__})

    for root in paths:
        if root.is_file() and root.suffix == ".py":
            files.add(root.resolve())
        elif root.is_dir():
            for folder, dirs, names in os.walk(root, onerror=unreadable):
                dirs[:] = [d for d in dirs if not d.startswith(".") and d not in EXCLUDE]
                for name in names:
                    path = Path(folder) / name
                    if (
                        name.endswith(".py")
                        and not name.startswith(".")
                        and not path.is_symlink()
                        and path.is_file()
                    ):
                        files.add(path.resolve())
        else:
            errors.append({"file": str(root), "error": "expected Python file or directory"})
    rows = []
    for path in sorted(files):
        label = str(path.relative_to(Path.cwd())) if path.is_relative_to(Path.cwd()) else str(path)
        try:
            with tokenize.open(path) as stream:
                findings = inspect_source(stream.read())
        except (OSError, SyntaxError, UnicodeError, ValueError, RecursionError) as err:
            errors.append(
                {"file": label, "error": type(err).__name__, "line": getattr(err, "lineno", None)}
            )
            continue
        rows.extend({"file": label, **row} for row in findings)
    return {
        "schema": "testence/wait-inventory/1",
        "files": len(files),
        "counts": dict(Counter(row["kind"] for row in rows)),
        "findings": rows,
        "guidance": HINTS,
        "errors": errors,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="+")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output and args.output.suffix.lower() != ".json":
        parser.error("--output must be a JSON file")
    report = scan(args.paths)
    body = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(exist_ok=True, parents=True)
        args.output.write_text(body, encoding="utf-8")
    else:
        print(body, end="")
    return 1 if report["errors"] or not report["files"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
