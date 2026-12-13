"""Find candidate waits in Python tests without importing the project (Python 3.10+).

Use python bench/wait_inventory.py path/to/tests [path/to/examples ...].
Literal durations are per call site. Loops, fixtures, conditions and polling
mean they must not be added together as an estimate of runtime.
"""

from __future__ import annotations

import argparse
import json
import os
import runpy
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


# Run the same stdlib-only scanner without requiring an installed Testence package.
inspect_source = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "src" / "testence" / "wait_sites.py")
)["inspect_source"]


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
