"""``testence`` CLI: metrics, reports, benchmarks and fast authoring loops.

Cross-platform by construction: pure Python entry points, no shell wrappers
(Windows, Linux and macOS are all first-class platforms, locally and in CI).
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import Any

from . import __version__
from .agent.install import CLIENTS
from .metrics import write_metrics
from .report.html import render_report

#: Watch-mode poll interval. A poll loop rather than a filesystem-notification
#: dependency: the whole point is to remove a wait, not to add a package.
_WATCH_POLL_S = 0.4


def _print_json(value: Any, *, indent: int | None = None) -> None:
    """Keep UTF-8 readable and use lossless JSON escapes on legacy stdout streams."""
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    escape = encoding.lower().replace("-", "") != "utf8"
    separators = None if indent is not None else (",", ":")
    print(json.dumps(value, ensure_ascii=escape, separators=separators, indent=indent))


def _snapshot(roots: list[Path], patterns: list[str]) -> dict[Path, float]:
    seen: dict[Path, float] = {}
    for root in roots:
        for pattern in patterns:
            for path in root.rglob(pattern):
                if "__pycache__" in path.parts or ".venv" in path.parts:
                    continue
                try:
                    seen[path] = path.stat().st_mtime
                except OSError:
                    continue
    return seen


def _pytest_args(cmd: list[str]) -> list[str]:
    """Return pytest arguments for the command shapes warm mode can run safely."""
    if not cmd:
        raise ValueError("empty command")
    executable = Path(cmd[0]).stem.lower()
    if executable in {"pytest", "py.test"}:
        return cmd[1:]
    if len(cmd) >= 3 and executable.startswith("python") and cmd[1:3] == ["-m", "pytest"]:
        return cmd[3:]
    raise ValueError(
        "warm mode only supports `pytest ...` or `python -m pytest ...`; "
        "use regular mode for arbitrary commands"
    )


def _inside(path: Path, roots: list[Path]) -> bool:
    return any(path == root or root in path.parents for root in roots)


def _module_path(module: ModuleType) -> Path | None:
    value = getattr(module, "__file__", None)
    if not value:
        return None
    try:
        return Path(value).resolve()
    except OSError:
        return None


def _evict_project_modules(roots: list[Path]) -> list[str]:
    """Forget project modules so a warm rerun executes the code just saved.

    Testence itself is protected: unloading the CLI or its already-registered pytest
    plugin halfway through the process would combine old objects with new module
    globals. Framework development should use normal subprocess mode; product and test
    modules under the selected roots are safe to reload.
    """
    resolved = [root.resolve() for root in roots if root.exists()]
    protected = Path(__file__).resolve().parent
    evicted: list[str] = []
    for name, module in list(sys.modules.items()):
        if not isinstance(module, ModuleType) or name == "__main__":
            continue
        path = _module_path(module)
        if path is None or not _inside(path, resolved) or _inside(path, [protected]):
            continue
        sys.modules.pop(name, None)
        evicted.append(name)
    importlib.invalidate_caches()
    return sorted(evicted)


class _WarmPytestRunner:
    """Several isolated pytest sessions inside one Python interpreter."""

    def __init__(
        self,
        cmd: list[str],
        reload_roots: list[Path],
        *,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self.pytest_args = _pytest_args(cmd)
        self.reload_roots = reload_roots
        self.env = dict(env or {})
        self.runs = 0

    def run(
        self,
        *,
        run_id: str | None = None,
        extra_env: Mapping[str, str] | None = None,
    ) -> int:
        import pytest

        from testence.evidence import RUN_ID_ENV, new_run_id

        if self.runs:
            evicted = _evict_project_modules(self.reload_roots)
            print(f"[warm] reloaded {len(evicted)} project module(s)")
        self.runs += 1

        updates = {**self.env, **dict(extra_env or {})}
        updates["TESTENCE_WARM_ENGINE"] = "1"
        updates[RUN_ID_ENV] = run_id or new_run_id()
        previous = {key: os.environ.get(key) for key in updates}
        os.environ.update(updates)
        try:
            return int(pytest.main(self.pytest_args))
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def close(self) -> None:
        """Release process-scoped resources retained across warm sessions."""
        from testence.pytest_plugin import close_warm_engine

        close_warm_engine()


def _watch(
    watch_roots: list[Path],
    patterns: list[str],
    cmd: list[str],
    *,
    warm: bool = False,
) -> int:
    """Re-run ``cmd`` whenever a watched file changes, until interrupted.

    This exists because of where a suite's wall-clock actually goes: across a
    29-minute authoring session the runner accounted for 16 % of it, and the rest
    was the gap between saving a file and asking for a run. Pair it with an
    attached browser (``python -m testence.dev_browser`` plus a ``*-attached``
    profile) and the whole loop is the run itself. ``warm=True`` also keeps the
    Python interpreter and pytest imports alive; project modules are evicted before
    every rerun so saving code still changes what executes.
    """
    print(f"[watch] {' '.join(cmd)}")
    print(
        f"[watch] roots: {', '.join(str(r) for r in watch_roots)} "
        f"({', '.join(patterns)}) — Ctrl+C to stop"
    )
    state = _snapshot(watch_roots, patterns)
    warm_runner = _WarmPytestRunner(cmd, watch_roots) if warm else None
    runs = 0
    try:
        while True:
            runs += 1
            print(f"[watch] run {runs}")
            started = time.perf_counter()
            if warm_runner is not None:
                code = warm_runner.run()
            else:
                code = subprocess.run(cmd, check=False).returncode
            # The loop's whole point is iteration time: show it, so a slow fixture
            # or a lost warm engine is visible at a glance instead of felt.
            print(f"[watch] run {runs} exit {code} in {time.perf_counter() - started:.1f}s")
            print("[watch] waiting for a change...")
            while True:
                time.sleep(_WATCH_POLL_S)
                current = _snapshot(watch_roots, patterns)
                if current != state:
                    changed = [p for p, m in current.items() if state.get(p) != m]
                    state = current
                    for path in changed[:5]:
                        print(f"[watch] changed: {path}")
                    break
    except KeyboardInterrupt:
        print(f"\n[watch] stopped after {runs} run(s)")
    finally:
        if warm_runner is not None:
            warm_runner.close()
    return 0


def _agent_summary(result: dict[str, Any]) -> str:
    """One line per client instead of the receipt; `--json` keeps the document."""
    lines = [f"{result['status']}: skill pack {result['pack_version']} in {result['project']}"]
    for client in result.get("clients", []):
        name = client.get("client", "?") if isinstance(client, dict) else str(client)
        problems = (
            (client.get("drift") or client.get("conflicts") or [])
            if isinstance(client, dict)
            else []
        )
        state = client.get("status", result["status"]) if isinstance(client, dict) else ""
        lines.append(
            f"  {name}: {state}" + (f", {len(problems)} file(s) differ" if problems else "")
        )
        for entry in problems[:5]:
            lines.append(f"    {entry.get('path')}: {entry.get('actual', 'changed')}")
    if result["status"] in {"conflict", "drift"}:
        lines.append("  a file you changed is kept; delete it and install again to restore it")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="testence",
        description="Agent-first browser testing with evidence-backed verdicts.",
        epilog=(
            "Start here: doctor, init, run, inspect, report.\n"
            "Authoring: status, debug, explore, plan, seed, inventory, capabilities, watch, "
            "bench, demo, agent.\n"
            "Results: export, timing, cases, metrics, verdict, repair, quality, ci, delivery.\n"
            "Testence maintainers only: corpus, release.\n"
            "\n"
            "Exit codes: 0 success, 1 unexpected failure, 2 invalid input or "
            "configuration, 3 a valid answer that blocks the caller (blocked "
            "readiness, failed check, no-go decision)."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    # Alpha software: every bug report starts with "which version".
    parser.add_argument("--version", action="version", version=f"testence {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_metrics = sub.add_parser("metrics", help="aggregate metrics.json from run dirs")
    p_metrics.add_argument("run_dirs", nargs="+", type=Path)
    p_metrics.add_argument("-o", "--out", type=Path, default=Path("metrics.json"))
    p_metrics.add_argument(
        "--series-manifest", type=Path, help="explicit run conditions for stability comparisons"
    )

    p_timing = sub.add_parser(
        "timing", help="where a run's time went: setup, call, teardown, API calls, waits"
    )
    p_timing.add_argument("run_dir", type=Path, help="run directory, for example runs/r-123")
    p_timing.add_argument("other", nargs="?", type=Path, help="a second run to compare with")
    p_timing.add_argument(
        "--top", type=int, default=15, help="tests and profile entries per section (default 15)"
    )
    p_timing.add_argument("--json", dest="json_output", action="store_true")
    p_timing.add_argument(
        "--aggregate",
        action="store_true",
        help="numeric JSON summary of a single run without paths, names or test IDs",
    )

    p_report = sub.add_parser("report", help="render a self-contained HTML report")
    p_report.add_argument("run_dir", type=Path, help="run directory to render")
    p_report.add_argument("-o", "--out", type=Path, default=None)

    p_export = sub.add_parser("export", help="render integration formats from a run")
    p_export.add_argument("run_dir", nargs="?", type=Path)
    p_export.add_argument(
        "--to",
        action="append",
        metavar="EXPORTER",
        help="exporter name (see --list), repeat for a batch",
    )
    p_export.add_argument("--html", action="store_true", help="include report.html in a batch")
    p_export.add_argument(
        "-o",
        "--out",
        type=Path,
        default=None,
        help="single exporter directory, or root for <name>-results with multiple --to or --html",
    )
    p_export.add_argument(
        "--attachments",
        choices=("full", "minimal", "none", "raw"),
        default="full",
        help=(
            "pack files to ship: full (redacted), minimal (no network/ARIA/screenshot), none, "
            "raw (full plus unredacted trace, video and binary attachments)"
        ),
    )
    p_export.add_argument(
        "--list", dest="list_", action="store_true", help="list registered exporters and exit"
    )

    p_bench = sub.add_parser("bench", help="run a command N times, then aggregate")
    p_bench.add_argument("-n", "--iterations", type=int, default=10)
    p_bench.add_argument("--runs-root", type=Path, default=Path("runs"))
    p_bench.add_argument(
        "--warm",
        action="store_true",
        help="reuse this Python process between pytest iterations",
    )
    p_bench.add_argument(
        "-w",
        "--reload-root",
        type=Path,
        action="append",
        default=None,
        help="project root whose imported modules warm mode reloads",
    )
    p_bench.add_argument("cmd", nargs=argparse.REMAINDER, help="command to repeat (prefix with --)")

    p_watch = sub.add_parser("watch", help="re-run a command whenever a file changes")
    p_watch.add_argument(
        "-w",
        "--watch",
        type=Path,
        action="append",
        default=None,
        help="directory to watch (repeatable; default: src, tests, examples)",
    )
    p_watch.add_argument(
        "-p",
        "--pattern",
        action="append",
        default=None,
        help="glob to watch (repeatable; default: *.py)",
    )
    p_watch.add_argument(
        "--warm",
        action="store_true",
        help="reuse this Python process; pytest commands only",
    )
    p_watch.add_argument("cmd", nargs=argparse.REMAINDER, help="command to re-run (prefix with --)")

    p_plan = sub.add_parser("plan", help="validate and inspect a PlanSpec")
    plan_sub = p_plan.add_subparsers(dest="plan_command", required=True)
    p_plan_validate = plan_sub.add_parser("validate", help="validate a PlanSpec")
    p_plan_validate.add_argument("path", type=Path, help="PlanSpec markdown or JSON file")
    p_plan_validate.add_argument(
        "--check-bindings",
        type=Path,
        metavar="PROJECT",
        help="require nonempty scenario mappings offline, without checking readiness",
    )
    p_plan_validate.add_argument("--profile", help="settings profile for --check-bindings")
    p_plan_validate.add_argument(
        "--draft-readiness",
        action="store_true",
        help="include scenario IDs and check digests for review with --check-bindings and --json",
    )
    p_plan_validate.add_argument("--json", dest="json_output", action="store_true")
    p_plan_skeleton = plan_sub.add_parser(
        "skeleton", help="build a PlanSpec and pytest stubs from a Markdown case file"
    )
    p_plan_skeleton.add_argument("cases", type=Path, help="Markdown file with the cases")
    p_plan_skeleton.add_argument(
        "--plan", type=Path, required=True, help="PlanSpec to write (.json or .md)"
    )
    p_plan_skeleton.add_argument(
        "--tests", type=Path, required=True, help="directory for the test skeleton"
    )
    p_plan_skeleton.add_argument(
        "--module", default=None, help="one module with every case instead of a file per case"
    )
    p_plan_skeleton.add_argument(
        "--root", type=Path, default=Path("."), help="pytest root the plan= path is relative to"
    )
    p_plan_skeleton.add_argument("--project-id", default=None)
    p_plan_skeleton.add_argument(
        "--snapshot",
        type=Path,
        help="full explore JSON for exact, unique named button/textbox actions",
    )
    p_plan_skeleton.add_argument("--id", dest="plan_id", default=None, help="plan id")
    p_plan_skeleton.add_argument("--json", dest="json_output", action="store_true")
    p_plan_prepare = plan_sub.add_parser(
        "prepare", help="check scenario readiness before browser authoring"
    )
    p_plan_prepare.add_argument("path", type=Path, help="PlanSpec markdown or JSON file")
    p_plan_prepare.add_argument("--project", type=Path, default=Path("."))
    p_plan_prepare.add_argument("--profile", default=None)
    p_plan_prepare.add_argument("--backend", default="playwright-cdp")
    p_plan_prepare.add_argument(
        "--http-workers",
        type=int,
        choices=(1, 2),
        default=1,
        help="concurrent readiness GETs for independent endpoints (default 1, fixes require 1)",
    )
    p_plan_prepare.add_argument(
        "--apply-fixes",
        action="store_true",
        help="run explicitly configured argv fix recipes, then recheck",
    )
    p_plan_prepare.add_argument("--json", dest="json_output", action="store_true")
    p_batch = plan_sub.add_parser("batch", help="prepare several cases with one fresh screen map")
    p_batch.add_argument("path", type=Path, help="approved PlanSpec")
    p_batch.add_argument("--group", type=Path, required=True, help="screen and case bindings JSON")
    p_batch.add_argument("--project", type=Path, default=Path("."))
    p_batch.add_argument("--profile", default="")
    p_batch.add_argument("--previous", type=Path, help="compare files against a saved batch report")
    p_batch.add_argument("--json", dest="json_output", action="store_true")

    p_seed = sub.add_parser("seed", help="generate seed and cleanup code for test data")
    seed_sub = p_seed.add_subparsers(dest="seed_command", required=True)
    p_seed_scaffold = seed_sub.add_parser(
        "scaffold", help="temporary-object fixtures with ordered cleanup from an OpenAPI document"
    )
    p_seed_scaffold.add_argument(
        "--openapi", required=True, help="OpenAPI 3.x document: a file or an http(s) URL"
    )
    p_seed_scaffold.add_argument("--out", type=Path, default=Path("conftest_seed.py"))
    p_seed_scaffold.add_argument(
        "--marker", default="(temp)", help="text every temporary object's name carries"
    )
    p_seed_scaffold.add_argument(
        "--collections", default=None, help="comma-separated collection names (default: all)"
    )
    p_seed_scaffold.add_argument("--json", dest="json_output", action="store_true")

    p_inventory = sub.add_parser(
        "inventory", help="build a per-screen reference from a run's ledger"
    )
    p_inventory.add_argument("run_dir", type=Path, help="run directory, e.g. runs/r-123")
    p_inventory.add_argument("--out", type=Path, default=Path("docs/inventory"))
    p_inventory.add_argument("--case-id", help="isolate a recorded case in its own subdirectory")
    p_inventory.add_argument("--variant-id", help="select one exact variant of --case-id")
    p_inventory.add_argument("--json", dest="json_output", action="store_true")

    p_verdict = sub.add_parser("verdict", help="validate an evidence-backed verdict")
    verdict_sub = p_verdict.add_subparsers(dest="verdict_command", required=True)
    p_verdict_validate = verdict_sub.add_parser("validate", help="validate verdict.json")
    p_verdict_validate.add_argument("path", type=Path)
    p_verdict_validate.add_argument(
        "--pack",
        type=Path,
        default=None,
        help="evidence-pack directory (default: verdict file directory)",
    )
    p_verdict_validate.add_argument("--plan", type=Path, default=None)
    p_verdict_validate.add_argument("--json", dest="json_output", action="store_true")
    p_verdict_submit = verdict_sub.add_parser("submit", help="validate and persist verdict.json")
    p_verdict_submit.add_argument("path", type=Path)
    p_verdict_submit.add_argument("--pack", type=Path, required=True)
    p_verdict_submit.add_argument("--plan", type=Path, required=True)
    p_verdict_submit.add_argument("--out", type=Path, default=None)
    p_verdict_submit.add_argument("--json", dest="json_output", action="store_true")

    p_repair = sub.add_parser("repair", help="validate a bound repair proposal")
    repair_sub = p_repair.add_subparsers(dest="repair_command", required=True)
    p_repair_validate = repair_sub.add_parser("validate", help="validate repair.json")
    p_repair_validate.add_argument("path", type=Path)
    p_repair_validate.add_argument("--verdict", type=Path, required=True)
    p_repair_validate.add_argument("--plan", type=Path, required=True)
    p_repair_validate.add_argument("--base", type=Path, required=True)
    p_repair_validate.add_argument("--pack", type=Path, default=None)
    p_repair_validate.add_argument("--evidence-root", type=Path, required=True)
    p_repair_validate.add_argument("--json", dest="json_output", action="store_true")

    p_ci = sub.add_parser("ci", help="produce a fail-closed CI outcome receipt")
    ci_sub = p_ci.add_subparsers(dest="ci_command", required=True)
    p_ci_evaluate = ci_sub.add_parser("evaluate", help="combine test, quality and delivery")
    p_ci_evaluate.add_argument("run_dir", type=Path)
    p_ci_evaluate.add_argument("--run-id", required=True)
    p_ci_evaluate.add_argument("--test-exit", type=int, required=True)
    p_ci_evaluate.add_argument(
        "--ui-plan", type=Path, help="require full coverage of a reviewed UI plan"
    )
    p_ci_evaluate.add_argument(
        "--quality-mode",
        choices=("execution", "assurance", "proven"),
        default="assurance",
        help="proven also requires negative proof of every required claim (ADR-0033)",
    )
    p_ci_evaluate.add_argument(
        "--negative-run",
        type=Path,
        action="append",
        default=[],
        help="a run made with --control; repeat for each control (needed by proven)",
    )
    p_ci_evaluate.add_argument(
        "--require-variant-proof",
        action="store_true",
        help="in proven mode also require a negative proof per variant and claim",
    )
    p_ci_evaluate.add_argument("--delivery-receipt", type=Path, default=None)
    p_ci_evaluate.add_argument("--ctrf", type=Path, default=None)
    p_ci_evaluate.add_argument("--junit", type=Path, default=None)
    p_ci_evaluate.add_argument("--allow-empty", action="store_true")
    p_ci_evaluate.add_argument(
        "--testplan-unresolved",
        choices=("warn", "fail"),
        default="warn",
        help="fail when Allure test plan entries matched no collected test (default: warn)",
    )
    p_ci_evaluate.add_argument(
        "--flaky",
        choices=("warn", "fail"),
        default="warn",
        help="fail when a test passed only after a --testence-reruns repeat "
        "(default: warn, listed in the receipt)",
    )
    p_ci_evaluate.add_argument("-o", "--out", type=Path, required=True)
    p_ci_evaluate.add_argument("--json", dest="json_output", action="store_true")

    p_ci_summary = ci_sub.add_parser(
        "summary", help="print what a run proved as Markdown, for a job summary"
    )
    p_ci_summary.add_argument("run_dir", type=Path)
    p_ci_summary.add_argument(
        "--negative-run",
        type=Path,
        action="append",
        default=[],
        help="a run made with --control; adds claims with a negative proof (ADR-0033)",
    )
    for ci_parser in (p_ci_evaluate, p_ci_summary):
        ci_parser.add_argument(
            "--variant-inventory",
            type=Path,
            help="reviewed JSON bindings and applicable controls (implies strict variant proof in evaluate)",
        )

    p_delivery = sub.add_parser("delivery", help="run an idempotent result delivery")
    delivery_sub = p_delivery.add_subparsers(dest="delivery_command", required=True)
    p_delivery_run = delivery_sub.add_parser("run", help="deliver one explicit run")
    p_delivery_run.add_argument("run_dir", type=Path)
    p_delivery_run.add_argument("--run-id", required=True)
    p_delivery_run.add_argument("--project-id", required=True)
    p_delivery_run.add_argument("--launch-id", required=True)
    p_delivery_run.add_argument("--job-run-id", required=True)
    p_delivery_run.add_argument("--artifact-dir", type=Path, required=True)
    p_delivery_run.add_argument("--receipt", type=Path, required=True)
    p_delivery_run.add_argument("--retries", type=int, default=2)
    p_delivery_run.add_argument("--timeout", type=float, default=60.0)
    p_delivery_run.add_argument("cmd", nargs=argparse.REMAINDER)

    p_doctor = sub.add_parser("doctor", help="check the local Testence runtime")
    p_doctor.add_argument("--root", type=Path, default=Path("."), help="project directory to check")
    p_doctor.add_argument("--json", dest="json_output", action="store_true")
    p_doctor.add_argument(
        "--target",
        action="store_true",
        help="also reach base_url, check the credentials and try the login",
    )

    p_init = sub.add_parser("init", help="create a conflict-safe onboarding scaffold")
    p_init.add_argument(
        "path", type=Path, nargs="?", default=Path("."), help="project directory to scaffold"
    )
    p_init.add_argument("--json", dest="json_output", action="store_true")

    p_run = sub.add_parser("run", help="run the explicit Testence scope")
    p_run.add_argument(
        "--project", type=Path, default=Path("."), help="project whose scaffold to run"
    )
    p_run.add_argument("--run-id", default=None, help="explicit run id; generated when omitted")
    p_run.add_argument(
        "--control",
        default=None,
        metavar="NAME",
        help="run with a negative control declared in testence.json (ADR-0033)",
    )
    p_run.add_argument(
        "pytest_args",
        nargs=argparse.REMAINDER,
        help="passed to pytest unchanged, after an optional --; default: the onboarding test",
    )

    p_prove = sub.add_parser(
        "prove",
        help="strict mode in one command: green run, a run per control, proven evaluation",
    )
    p_prove.add_argument(
        "--project", type=Path, default=Path("."), help="project whose scaffold to run"
    )
    p_prove.add_argument(
        "--run-id",
        default=None,
        help="run id of the green run; the control runs are <ID>-<control>; generated when omitted",
    )
    p_prove.add_argument(
        "--control",
        action="append",
        default=[],
        metavar="NAME",
        help="prove against this control only; repeat for several (default: every declared control)",
    )
    p_prove.add_argument(
        "-o",
        "--out",
        type=Path,
        default=None,
        help="where to write the receipt (default: runs/<ID>.receipt.json)",
    )
    p_prove.add_argument("--json", dest="json_output", action="store_true")
    p_prove.add_argument(
        "pytest_args",
        nargs=argparse.REMAINDER,
        help="passed to pytest unchanged, after an optional --; default: the onboarding test",
    )

    p_explore = sub.add_parser(
        "explore", help="map one page: ARIA, unique Targets and data-key rows"
    )
    p_explore.add_argument("url", help="absolute URL or path relative to configured base_url")
    p_explore.add_argument("--project", type=Path, default=Path("."))
    p_explore.add_argument("--profile", default="")
    p_explore.add_argument("--headed", action="store_true")
    p_explore.add_argument("--limit", type=int, default=60)
    p_explore.add_argument(
        "--components-only",
        action="store_true",
        help="return ARIA and kit hints without enumerating ordinary Targets or rows",
    )
    p_explore.add_argument("--json", dest="json_output", action="store_true")

    p_debug = sub.add_parser(
        "debug", help="collect one exact case, run it and return ARIA on failure"
    )
    p_debug.add_argument("node")
    p_debug.add_argument("--project", type=Path, default=Path("."))
    p_debug.add_argument("--profile", default="")
    p_debug.add_argument("--workers", type=int, default=1)
    p_debug.add_argument("--allow-multiple", action="store_true")
    p_debug.add_argument("--reuse-browser", action="store_true")
    p_debug.add_argument("--timeout", type=int, default=300)
    p_debug.add_argument("--json", dest="json_output", action="store_true")

    p_status = sub.add_parser(
        "status", help="locate the actual package, consumer project and profile"
    )
    p_status.add_argument("--project", type=Path, default=Path("."))
    p_status.add_argument("--profile", default="")
    p_status.add_argument("--json", dest="json_output", action="store_true")

    p_inspect = sub.add_parser("inspect", help="inspect one explicit run directory")
    p_inspect.add_argument("run_dir", type=Path, help="run directory, for example runs/r-123")
    comparisons = p_inspect.add_mutually_exclusive_group()
    comparisons.add_argument(
        "--timing",
        action="store_true",
        help="include the full single-run timing report from the same ledger read",
    )
    comparisons.add_argument(
        "--compare",
        type=Path,
        metavar="BASELINE",
        help="show assertion changes from a plan-bound baseline to this run",
    )
    comparisons.add_argument(
        "--compare-all",
        type=Path,
        metavar="BASELINE",
        help="compare pytest variants and bound assertions together (exit 1 for any change)",
    )
    comparisons.add_argument(
        "--compare-variants",
        type=Path,
        metavar="BASELINE",
        help="check pytest variant identities and execution outcomes against a baseline",
    )
    p_inspect.add_argument("--json", dest="json_output", action="store_true")

    p_cases = sub.add_parser(
        "cases", help="manual cases against the tests that mark them and a run's outcomes"
    )
    p_cases.add_argument(
        "--run", dest="run_dir", type=Path, help="a run directory; without it, a collection"
    )
    p_cases.add_argument("--project", type=Path, default=Path("."))
    p_cases.add_argument("--json", dest="json_output", action="store_true")
    p_cases.add_argument("--markdown", action="store_true", help="tables per case file")
    p_cases.add_argument(
        "pytest_args", nargs=argparse.REMAINDER, help="after --, what the collection selects"
    )

    p_oracle = sub.add_parser("oracle", help="find the API check a finished run implies")
    oracle_sub = p_oracle.add_subparsers(dest="oracle_command", required=True)
    p_oracle_suggest = oracle_sub.add_parser(
        "suggest", help="propose API oracles for the mutations a run made"
    )
    p_oracle_suggest.add_argument("run_dir", type=Path, help="run directory, e.g. runs/r-123")
    p_oracle_suggest.add_argument("--json", dest="json_output", action="store_true")

    p_mcp = sub.add_parser(
        "mcp", help="serve the narrow MCP tools an agent uses to write and prove tests (stdio)"
    )
    p_mcp.add_argument("--project", type=Path, default=Path("."))
    p_mcp.add_argument("--headed", action="store_true", help="show the exploration browser")
    p_auth = sub.add_parser("auth", help="work with the configured login")
    auth_sub = p_auth.add_subparsers(dest="auth_command", required=True)
    p_auth_export = auth_sub.add_parser(
        "export", help="log in once and save the session for auth: storage-state"
    )
    p_auth_export.add_argument("--project", type=Path, default=Path("."))
    p_auth_export.add_argument("-o", "--out", type=Path, default=Path("auth.json"))
    p_auth_export.add_argument("--force", action="store_true", help="replace an existing file")
    p_auth_export.add_argument("--json", dest="json_output", action="store_true")

    p_demo = sub.add_parser("demo", help="run the deterministic green/failure proof demo")
    demo_sub = p_demo.add_subparsers(dest="demo_command", required=True)
    p_demo_run = demo_sub.add_parser("run", help="create, run and report the local demo")
    p_demo_run.add_argument("--project", type=Path, default=Path("testence-demo"))
    p_demo_run.add_argument("--run-prefix", default=None)
    p_demo_run.add_argument("--json", dest="json_output", action="store_true")

    p_capabilities = sub.add_parser("capabilities", help="inspect engine capabilities")
    p_capabilities.add_argument("--project", type=Path, default=Path("."))
    p_capabilities.add_argument("--backend", default="playwright-cdp")
    p_capabilities.add_argument("--json", dest="json_output", action="store_true")

    p_quality = sub.add_parser("quality", help="manage a versioned multi-project quality pack")
    quality_sub = p_quality.add_subparsers(dest="quality_command", required=True)
    p_quality_apply = quality_sub.add_parser("apply", help="apply a pinned quality pack")
    p_quality_apply.add_argument("pack", type=Path)
    p_quality_apply.add_argument("project", type=Path)
    p_quality_apply.add_argument("--dry-run", action="store_true")
    p_quality_apply.add_argument("--json", dest="json_output", action="store_true")
    p_quality_rollback = quality_sub.add_parser("rollback", help="restore a retained pack revision")
    p_quality_rollback.add_argument("project", type=Path)
    p_quality_rollback.add_argument("--digest", required=True)
    p_quality_rollback.add_argument("--json", dest="json_output", action="store_true")
    p_quality_summary = quality_sub.add_parser("summary", help="build an actionable QA summary")
    p_quality_summary.add_argument("run_dirs", nargs="+", type=Path)
    p_quality_summary.add_argument("--project", default=None)
    p_quality_summary.add_argument("--owner", default=None)
    p_quality_summary.add_argument("--risk", default=None)
    p_quality_summary.add_argument("--case", default=None)
    p_quality_summary.add_argument("-o", "--out", type=Path, default=None)
    p_quality_summary.add_argument("--json", dest="json_output", action="store_true")

    p_agent = sub.add_parser("agent", help="install and verify the bundled agent skill pack")
    agent_sub = p_agent.add_subparsers(dest="agent_command", required=True)
    p_agent_install = agent_sub.add_parser("install", help="install skills for agent clients")
    p_agent_install.add_argument("--project", type=Path, default=Path("."))
    p_agent_install.add_argument("--client", action="append", choices=CLIENTS, required=True)
    p_agent_install.add_argument("--json", dest="json_output", action="store_true")
    p_agent_verify = agent_sub.add_parser("verify", help="verify installed agent skills")
    p_agent_verify.add_argument("--project", type=Path, default=Path("."))
    p_agent_verify.add_argument("--client", action="append", choices=CLIENTS, default=[])
    p_agent_verify.add_argument("--json", dest="json_output", action="store_true")

    p_corpus = sub.add_parser(
        "corpus", help="Testence maintainers: validate the frozen correctness corpus"
    )
    corpus_sub = p_corpus.add_subparsers(dest="corpus_command", required=True)
    p_corpus_validate = corpus_sub.add_parser("validate", help="validate corpus structure/freeze")
    p_corpus_validate.add_argument("path", type=Path)
    p_corpus_validate.add_argument("--root", type=Path, default=None)
    p_corpus_validate.add_argument("--structure-only", action="store_true")
    p_corpus_validate.add_argument("--json", dest="json_output", action="store_true")

    p_release = sub.add_parser(
        "release", help="Testence maintainers: validate a release decision manifest"
    )
    release_sub = p_release.add_subparsers(dest="release_command", required=True)
    p_release_validate = release_sub.add_parser("validate", help="validate manifest and evidence")
    p_release_validate.add_argument("path", type=Path)
    p_release_validate.add_argument("--root", type=Path, default=Path("."))
    p_release_validate.add_argument("--structure-only", action="store_true")
    p_release_validate.add_argument("--json", dest="json_output", action="store_true")

    _examples = {
        p_doctor: ["testence doctor", "testence doctor --target", "testence doctor --json"],
        p_init: ["testence init .", "testence init path/to/project --json"],
        p_run: [
            "testence run --project .",
            "testence run --project . --run-id r-local -- tests_e2e -q -k checkout",
            "testence run --project . --run-id r-drop-save --control drop-save -- tests_e2e -q",
        ],
        p_prove: [
            "testence prove --project .",
            "testence prove --project . --run-id ci-42 -- tests_e2e -q",
            "testence prove --project . --control drop-save -- tests_e2e -q",
        ],
        p_ci_summary: [
            "testence ci summary runs/r-local",
            "testence ci summary runs/r-local --negative-run runs/r-drop-save",
        ],
        p_inspect: [
            "testence inspect runs/r-local",
            "testence inspect runs/r-local --json",
            "testence inspect runs/r-local --timing --json",
            "testence inspect runs/r-after --compare runs/r-before",
            "testence inspect runs/r-after --compare-variants runs/r-before",
            "testence inspect runs/r-after --compare-all runs/r-before",
        ],
        p_timing: ["testence timing runs/r-local", "testence timing runs/r-before runs/r-after"],
        p_cases: [
            "testence cases --project .",
            "testence cases --project . --run runs/r-local --markdown",
            "testence cases --project . --json -- tests_e2e/checkout",
        ],
        p_inventory: [
            "testence inventory runs/r-local",
            "testence inventory runs/r-local --out docs/inventory --json",
            "testence inventory runs/r-local --case-id checkout --variant-id default --json",
        ],
        p_oracle_suggest: [
            "testence oracle suggest runs/r-local",
            "testence oracle suggest runs/r-local --json",
        ],
        p_mcp: ["testence mcp --project ."],
        p_auth_export: ["testence auth export -o auth.json"],
        p_report: ["testence report runs/r-local"],
        p_export: [
            "testence export --list",
            "testence export runs/r-local --to allure",
            "testence export runs/r-local --to ctrf -o build/ctrf --attachments minimal",
            "testence export runs/r-local --to allure --to junit --html -o build/reports",
        ],
        p_plan_prepare: ["testence plan prepare specs/checkout.md --project ."],
        p_batch: ["testence plan batch specs/login.json --group login-group.json --json"],
        p_plan_skeleton: [
            "testence plan skeleton cases/login.md --plan specs/login.json --tests tests_e2e",
            "testence plan skeleton cases/login.md --plan specs/login.md --tests tests_e2e "
            "--module test_login",
        ],
        p_demo_run: ["testence demo run --project testence-demo --json"],
        p_seed_scaffold: [
            'testence seed scaffold --openapi openapi.json --out conftest_seed.py --marker "(temp)"',
            "testence seed scaffold --openapi https://app.example/openapi.json "
            "--collections projects,posts",
        ],
        p_capabilities: ["testence capabilities --project . --json"],
    }
    for _subparser, _lines in _examples.items():
        _subparser.formatter_class = argparse.RawDescriptionHelpFormatter
        _subparser.epilog = "examples:\n" + "\n".join(f"  {line}" for line in _lines)

    args = parser.parse_args(argv)

    if args.command == "timing":
        from . import timing

        try:
            if args.aggregate:
                from .timing_aggregate import load_aggregate

                if args.other is not None:
                    raise ValueError("--aggregate takes one run")
                print(json.dumps(load_aggregate(args.run_dir), separators=(",", ":")))
                return 0
            limit = max(1, args.top)
            document = (
                timing.compare_runs(args.run_dir, args.other, profile_limit=limit)
                if args.other is not None
                else timing.load(args.run_dir, profile_limit=limit)
            )
        except (OSError, ValueError) as exc:
            print(f"timing failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(document)
        else:
            print(timing.render(document, top=max(1, args.top)))
        return 0

    if args.command == "metrics":
        try:
            doc = write_metrics(args.run_dirs, args.out, series_manifest=args.series_manifest)
        except (OSError, ValueError) as exc:
            print(f"metrics failed: {exc}", file=sys.stderr)
            return 2
        print(f"metrics -> {args.out}")
        print(doc)
        return 0

    if args.command == "report":
        out = args.out or (args.run_dir / "report.html")
        try:
            render_report(args.run_dir, out)
        except (OSError, ValueError) as exc:
            print(f"report failed: {exc}", file=sys.stderr)
            return 2
        print(f"report -> {out}")
        return 0

    if args.command == "doctor":
        from .application import doctor

        # Progress is for a person at a terminal. A caller that asked for JSON often
        # reads both streams together, and a line before the document breaks it.
        result = doctor(
            args.root,
            target=args.target,
            progress=None
            if args.json_output
            else lambda message: print(message, file=sys.stderr, flush=True),
        )
        if args.json_output:
            _print_json(result)
        else:
            for check in result["checks"]:
                print(f"{'ok' if check['ok'] else 'FAIL':4} {check['name']}: {check['detail']}")
        return 0 if result["ok"] else 2

    if args.command == "init":
        from .application import ApplicationError, init_project

        try:
            result = init_project(args.path)
        except (ApplicationError, OSError) as exc:
            print(f"init failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(result)
        else:
            print(f"initialized {result['project_id']}: {result['manifest']}")
        return 0

    if args.command == "run":
        from .application import QUICK_START_ARGS, run_pytest
        from .evidence import new_run_id

        project = args.project.resolve()
        run_id = args.run_id or new_run_id()
        pytest_args = [part for part in args.pytest_args if part != "--"]
        quick_start = not pytest_args
        if quick_start:
            pytest_args = list(QUICK_START_ARGS)
        print(f"testence run: {run_id}")
        returncode = run_pytest(project, run_id, pytest_args, control=args.control)
        if quick_start and returncode == 0:
            demo = project / ".testence" / "examples" / "test_demo_failure.py"
            if demo.is_file():
                print(
                    "next: see Testence catch a false green (the UI says saved, the API "
                    "disagrees):\n"
                    "  testence run -- .testence/examples/test_demo_failure.py -q\n"
                    "then read its evidence: testence inspect runs/<new run id>"
                )
        if returncode == 1:
            # The pass path already points at the next step; a failure is where the
            # evidence matters most and said nothing.
            runs = project / "runs" / run_id
            shown = os.path.relpath(runs) if runs.is_relative_to(Path.cwd()) else str(runs)
            print(f"next: read what failed: testence inspect {shown}")
        if returncode == 5:  # pytest.ExitCode.NO_TESTS_COLLECTED
            # Options alone (`-- -x`) select pytest's own default paths, not the example.
            print(
                "testence run: pytest collected no tests. Name them after --, for example\n"
                "  testence run --project . -- tests/ -q",
                file=sys.stderr,
            )
        return int(returncode)

    if args.command == "prove":
        from .application import ApplicationError, prove

        def say(line: str) -> None:
            # --json keeps stdout for the one document; progress goes to stderr.
            print(line, file=sys.stderr if args.json_output else sys.stdout, flush=True)

        try:
            proved = prove(
                args.project,
                pytest_args=args.pytest_args,
                controls=args.control,
                run_id=args.run_id,
                receipt=args.out,
                say=say,
                stdout_to_stderr=args.json_output,
            )
        except ApplicationError as exc:
            print(f"prove failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(proved)
        return int(proved["final_exit"])

    if args.command in ("debug", "status"):
        from .debug import debug, project_status

        try:
            result = (
                project_status(args.project, args.profile)
                if args.command == "status"
                else debug(
                    args.project,
                    args.node,
                    profile=args.profile,
                    workers=args.workers,
                    allow_multiple=args.allow_multiple,
                    timeout_s=args.timeout,
                    browser_reuse=args.reuse_browser,
                )
            )
        except (ValueError, OSError) as exc:
            print(f"{args.command} failed: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(result, ensure_ascii=True, indent=None if args.json_output else 2))
        return int(result.get("exit_code", 0))

    if args.command == "explore":
        from .discovery import explore

        try:
            result = explore(
                args.project,
                args.url,
                profile=args.profile,
                headed=args.headed,
                limit=args.limit,
                components_only=args.components_only,
            )
        except (ValueError, OSError) as exc:
            print(f"explore failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            # ASCII JSON is portable to legacy Windows consoles; decoding preserves Unicode.
            print(json.dumps(result, ensure_ascii=True))
        else:
            print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0

    if args.command == "inspect":
        if args.compare_all is not None:
            from .variant_comparison import ComparisonError, compare_all, render_all

            try:
                combined = compare_all(args.compare_all, args.run_dir)
            except ComparisonError as exc:
                print(f"combined comparison failed: {exc}", file=sys.stderr)
                return 2
            print(
                json.dumps(combined, separators=(",", ":"))
                if args.json_output
                else render_all(combined)
            )
            return int(combined["changed"])

        if args.compare_variants is not None:
            from .variant_comparison import ComparisonError, compare_variants, render_variants

            try:
                delta = compare_variants(args.compare_variants, args.run_dir)
            except ComparisonError as exc:
                print(f"variant comparison failed: {exc}", file=sys.stderr)
                return 2
            print(json.dumps(delta) if args.json_output else render_variants(delta))
            return 0 if delta["preserved"] else 1

        if args.compare is not None:
            from .comparison import ComparisonError, compare_runs, render_comparison

            try:
                comparison = compare_runs(args.compare, args.run_dir)
            except ComparisonError as exc:
                print(f"comparison failed: {exc}", file=sys.stderr)
                return 2
            print(
                json.dumps(comparison, separators=(",", ":"))
                if args.json_output
                else render_comparison(comparison)
            )
            return 0

        from .application import ApplicationError, inspect_run

        try:
            result = inspect_run(args.run_dir, include_timing=args.timing)
        except ApplicationError as exc:
            print(f"inspect failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(result)
        else:
            # Execution first, as pytest reports it: an assurance-only line ("2
            # unverified") read as a failure to a reader whose two tests passed.
            order = ("passed", "failed", "broken", "skipped", "aborted", "not_run")
            execution = ", ".join(
                f"{result['execution'][status]} {status}"
                for status in order
                if result["execution"].get(status)
            )
            assurance = ", ".join(
                f"{count} {name}" for name, count in sorted(result["assurance"].items())
            )
            # ASCII only: a Windows console on cp866 or cp1251 garbles a dash or a dot.
            print(
                f"{result['run_id']} {result['run_status']}: {result['tests']} tests"
                f"{' (' + execution + ')' if execution else ''}"
                f"; assurance: {assurance or 'none recorded'}"
            )
            target = result.get("target")
            if target:
                from .target_info import describe

                print(f"  target: {describe(target['start'] or target['end'])}")
                if target["changed"]:
                    print(f"  target changed during the run, now: {describe(target['end'])}")
            for nodeid in result["flaky"]:
                print(f"  flaky: {nodeid} passed only after a rerun")
            if result.get("control"):
                print(
                    f"  negative run, control {result['control']['name']}: proves that tests "
                    "fail, not that the product works"
                )
                for claim, outcome in result["negative_proof"].items():
                    print(f"    {claim}: {outcome}")
            for pack in result["packs"]:
                print(f"  pack: {Path(args.run_dir) / pack}")
            if args.timing:
                from . import timing

                print(timing.render(result["timing"]))
        return 0

    if args.command == "cases":
        from .cases import (
            CasesError,
            load_cases,
            parse_config,
            render_markdown,
            render_text,
            report,
            tests_from_collection,
            tests_from_run,
        )
        from .config import Settings

        project = Path(args.project)
        try:
            config = parse_config(Settings.load(project).extra.get("cases"))
            if config is None:
                raise CasesError(
                    'testence.json has no "cases": name the case files, e.g. '
                    '{"cases": {"paths": ["cases/*.md"]}}'
                )
            cases, problems = load_cases(config, project)
            target = None
            if args.run_dir is not None:
                tests, target = tests_from_run(Path(args.run_dir))
                source = str(args.run_dir)
            else:
                extra = list(args.pytest_args)
                if extra and extra[0] == "--":
                    extra = extra[1:]
                tests = tests_from_collection(project, extra)
                source = "collection"
        except (CasesError, OSError, ValueError) as exc:
            print(f"cases failed: {exc}", file=sys.stderr)
            return 2
        result = report(cases, tests, problems=problems, target=target, source=source)
        if args.json_output:
            _print_json(result)
        elif args.markdown:
            print(render_markdown(result))
        else:
            print(render_text(result))
        # A marker naming a case no file has is a link gone stale: exit 3.
        return 3 if result["unknown"] else 0

    if args.command == "oracle" and args.oracle_command == "suggest":
        from .oracle_suggest import render, suggest_run

        try:
            result = suggest_run(args.run_dir)
        except (OSError, ValueError) as exc:
            print(f"oracle suggest failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(result)
        else:
            print(render(result))
        return 0

    if args.command == "mcp":
        from .mcp import main as mcp_main

        return mcp_main(args.project, headed=args.headed)
    if args.command == "auth" and args.auth_command == "export":
        from .application import ApplicationError, export_auth

        try:
            saved = export_auth(
                args.project,
                args.out,
                force=args.force,
                progress=lambda message: print(message, file=sys.stderr),
            )
        except ApplicationError as exc:
            print(f"auth export failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(saved)
        else:
            print(
                f"saved {saved['path']}: {len(saved['cookies'])} cookies, "
                f"{len(saved['storage_keys'])} storage keys for {saved['origin']}"
            )
            print(
                "it holds a live session: keep it out of version control, then set "
                f'"auth": "storage-state" and "storage_state": "{saved["path"]}"'
            )
        return 0

    if args.command == "demo" and args.demo_command == "run":
        from .application import ApplicationError, run_demo

        try:
            result = run_demo(args.project, run_prefix=args.run_prefix)
        except (ApplicationError, OSError) as exc:
            print(f"demo failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(result)
        else:
            for item in result["runs"]:
                print(
                    f"{item['name']}: {item['summary']['run_status']} "
                    f"({item['summary']['assurance']}) -> {item['report']}"
                )
        return 0 if result["status"] == "passed" else 3

    if args.command == "capabilities":
        from .config import Settings
        from .engine import capability_document, create_engine

        try:
            engine = create_engine(Settings.load(args.project), backend=args.backend)
        except (OSError, ValueError) as exc:
            print(f"capability preflight failed: {exc}", file=sys.stderr)
            return 2
        result = capability_document(engine, backend=args.backend)
        if args.json_output:
            _print_json(result)
        else:
            print(f"{result['backend']}: {', '.join(result['capabilities'])}")
        return 0

    if args.command == "quality":
        from .quality import (
            QualityPackError,
            apply_quality_pack,
            quality_summary,
            rollback_quality_pack,
        )

        try:
            if args.quality_command == "apply":
                result = apply_quality_pack(args.pack, args.project, dry_run=args.dry_run)
            elif args.quality_command == "rollback":
                result = rollback_quality_pack(args.project, args.digest)
            else:
                result = quality_summary(
                    args.run_dirs,
                    project=args.project,
                    owner=args.owner,
                    risk=args.risk,
                    case=args.case,
                )
                if args.out:
                    args.out.parent.mkdir(parents=True, exist_ok=True)
                    args.out.write_text(
                        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                        newline="\n",
                    )
        except (OSError, QualityPackError, ValueError) as exc:
            print(f"quality {args.quality_command} failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(result)
        else:
            _print_json(result, indent=2)
        return 3 if result.get("status") == "conflict" else 0

    if args.command == "agent":
        from .agent import AgentInstallError, install_skills, verify_skills

        try:
            if args.agent_command == "install":
                result = install_skills(args.project, args.client)
            else:
                result = verify_skills(args.project, args.client)
        except (AgentInstallError, OSError, ValueError) as exc:
            print(f"agent {args.agent_command} failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(result)
        else:
            print(_agent_summary(result))
        return 3 if result["status"] in {"conflict", "drift"} else 0

    if args.command == "corpus":
        from .benchmark import CorpusProtocolError, validate_corpus_registry

        try:
            result = validate_corpus_registry(args.path, repository_root=args.root)
        except (CorpusProtocolError, OSError, ValueError) as exc:
            print(f"corpus validate failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(result)
        else:
            _print_json(result, indent=2)
        return 0 if args.structure_only or result["acceptance_ready"] else 3

    if args.command == "release":
        from .release import ReleaseManifestError, validate_release_manifest

        try:
            result = validate_release_manifest(
                args.path,
                repository_root=args.root,
                verify_files=not args.structure_only,
            )
        except (ReleaseManifestError, OSError, ValueError) as exc:
            print(f"release validate failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(result)
        else:
            _print_json(result, indent=2)
        return 0 if result["status"] == "go" or result["ready_for_owner_decision"] else 3

    if args.command == "export":
        # Imported here, not at module scope: an exporter module is loaded only when
        # its format is asked for, so `testence report` and every test run pay nothing
        # for formats they do not use (ADR-0013).
        from .export import ExporterError, available, default_out_dir, export_many, export_run

        if args.list_:
            for exporter, source in sorted(available().items()):
                print(f"{exporter:12} {source}")
            return 0
        if args.run_dir is None or not args.to:
            p_export.error("needs a run directory and --to <exporter>, or --list")
        try:
            if len(args.to) == 1 and not args.html:
                label = args.to[0]
                out = args.out or default_out_dir(args.run_dir, label)
                files = export_run(args.run_dir, label, out, attachments=args.attachments)
            else:
                label = ", ".join(args.to) + (", report.html" if args.html else "")
                out = args.out or args.run_dir
                files = export_many(
                    args.run_dir, args.to, out, attachments=args.attachments, html=args.html
                )
        except (ExporterError, OSError, ValueError) as exc:
            print(f"export failed: {exc}", file=sys.stderr)
            return 2
        print(f"{label} -> {out} ({len(files)} files)")
        return 0

    if args.command == "bench":
        cmd = [c for c in args.cmd if c != "--"]
        if not cmd:
            parser.error("bench needs a command after --")
        before = {p.name for p in args.runs_root.glob("r-*")}
        env = dict(os.environ, TESTENCE_RUNS_ROOT=str(args.runs_root))
        roots = args.reload_root or [Path("src"), Path("tests"), Path("examples")]
        roots = [root for root in roots if root.exists()]
        try:
            warm_runner = _WarmPytestRunner(cmd, roots, env=env) if args.warm else None
        except ValueError as exc:
            parser.error(str(exc))
        try:
            for i in range(args.iterations):
                print(f"[bench] iteration {i + 1}/{args.iterations}")
                if warm_runner is not None:
                    warm_runner.run()
                else:
                    subprocess.run(cmd, env=env, check=False)
        finally:
            if warm_runner is not None:
                warm_runner.close()
        new_dirs = sorted(
            p for p in args.runs_root.glob("r-*") if p.name not in before and p.is_dir()
        )
        out = args.runs_root / "metrics.json"
        doc = write_metrics(new_dirs, out)
        print(f"[bench] {len(new_dirs)} runs -> {out}")
        print(doc)
        return 0

    if args.command == "watch":
        cmd = [c for c in args.cmd if c != "--"]
        if not cmd:
            parser.error("watch needs a command after --")
        roots = args.watch or [Path("src"), Path("tests"), Path("examples")]
        roots = [r for r in roots if r.exists()]
        if not roots:
            parser.error("nothing to watch: pass -w with a directory that exists")
        if args.warm:
            try:
                _pytest_args(cmd)
            except ValueError as exc:
                parser.error(str(exc))
        return _watch(roots, args.pattern or ["*.py"], cmd, warm=args.warm)

    if args.command == "inventory":
        from .inventory import InventoryError, inventory

        try:
            inventory_result = inventory(
                args.run_dir, args.out, case_id=args.case_id, variant_id=args.variant_id
            )
        except (InventoryError, OSError) as exc:
            print(f"inventory failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(inventory_result)
        else:
            for page in inventory_result["pages"]:
                print(
                    f"{page['status']:9} {page['path']}: {page['targets']} targets, "
                    f"{page['api_calls']} API calls, {page['traps']} traps"
                )
        return 0

    if args.command == "seed" and args.seed_command == "scaffold":
        from .seed import SeedError, scaffold

        names = [name.strip() for name in (args.collections or "").split(",") if name.strip()]
        try:
            seed_result = scaffold(
                args.openapi, args.out, marker=args.marker, collections=names or None
            )
        except (SeedError, OSError) as exc:
            print(f"seed scaffold failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(seed_result)
        else:
            print(f"{seed_result['status']}: {seed_result['out']}")
            print(f"  delete order: {' -> '.join(seed_result['delete_order'])}")
            for entry in seed_result["skipped"]:
                print(f"  skipped {entry['name']}: {entry['reason']}")
            if seed_result["status"] == "kept":
                print("  the file was edited; delete it to regenerate")
        return 0

    if args.command == "plan":
        if args.plan_command == "batch":
            from .authoring_batch import batch

            try:
                batch_report = batch(
                    args.path,
                    args.group,
                    args.project,
                    profile=args.profile,
                    previous=args.previous,
                )
            except (ValueError, OSError) as exc:
                print(f"plan batch failed: {exc}", file=sys.stderr)
                return 2
            print(
                json.dumps(batch_report, ensure_ascii=True, indent=None if args.json_output else 2)
            )
            return 0 if batch_report["status"] == "ready_to_author" else 3

        if args.plan_command == "skeleton":
            from .skeleton import SkeletonError, skeleton

            try:
                result = skeleton(
                    args.cases,
                    args.plan,
                    args.tests,
                    module=args.module,
                    root=args.root,
                    snapshot=args.snapshot,
                    project_id=args.project_id,
                    plan_id=args.plan_id,
                )
            except (SkeletonError, OSError) as exc:
                print(f"plan skeleton failed: {exc}", file=sys.stderr)
                return 2
            if args.json_output:
                _print_json(result)
            else:
                print(
                    f"{result['format']}: {len(result['cases'])} case(s) -> plan "
                    f"{result['plan']['id']} ({'valid' if result['plan']['valid'] else 'INVALID'})"
                )
                for entry in result["files"]:
                    print(f"  {entry['status']:9} {entry['path']}")
                if args.snapshot:
                    count = sum(len(case["suggested_actions"]) for case in result["cases"])
                    print(
                        f"  {count} action target suggestion(s). Review generated files and all assertion TODOs."
                    )
                for question in result["open_questions"]:
                    print(f"  open question, case {question['case']}: {question['question']}")
                for warning in result["warnings"]:
                    print(f"  warning, case {warning['case']}: {warning['warning']}")
                print(f"next: testence plan validate {args.plan}")
            return 0 if result["plan"]["valid"] else 3

        if args.plan_command == "validate":
            from .contracts import load_plan
            from .contracts._validation import ContractError

            try:
                plan = load_plan(args.path)
            except ContractError as exc:
                print(f"plan invalid: {exc}", file=sys.stderr)
                return 2
            if args.draft_readiness and (args.check_bindings is None or not args.json_output):
                print(
                    "--draft-readiness requires --check-bindings PROJECT and --json",
                    file=sys.stderr,
                )
                return 2
            draft = None
            if args.profile is not None and args.check_bindings is None:
                print("--profile requires --check-bindings PROJECT", file=sys.stderr)
                return 2
            if args.check_bindings is not None:
                from .readiness import check_plan_bindings

                try:
                    draft = check_plan_bindings(
                        plan, args.check_bindings, profile=args.profile, draft=args.draft_readiness
                    )
                except (OSError, ValueError) as exc:
                    print(f"plan bindings invalid: {exc}", file=sys.stderr)
                    return 2
            summary = plan.summary()
            if args.check_bindings is not None:
                summary["bindings_valid"] = True
            if draft is not None:
                summary["readiness_draft"] = draft
            if args.json_output:
                _print_json(summary)
            else:
                print(
                    f"plan valid: {plan.id} ({len(plan.claims)} claims, "
                    f"{len(plan.scenarios)} scenarios)"
                )
                if args.check_bindings is not None:
                    print("scenario mappings valid (offline). Run plan prepare for readiness.")
            return 0

        from .contracts._validation import ContractError
        from .readiness import ReadinessError, prepare_plan

        try:
            result = prepare_plan(
                args.path,
                args.project,
                profile=args.profile,
                backend=args.backend,
                apply_fixes=args.apply_fixes,
                http_workers=args.http_workers,
            )
        except (ContractError, OSError, ReadinessError, ValueError) as exc:
            print(f"plan prepare failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(result)
        else:
            for fix in result["fixes"]:
                print(
                    f"{fix['status']:7} fix for {fix['check_id']}: "
                    f"recheck={'ok' if fix['check_ok_after'] else 'failed'}"
                )
            for scenario in result["scenarios"]:
                print(f"{scenario['status']:7} {scenario['id']}")
                for blocker in scenario["blockers"]:
                    print(f"         {blocker['detail']}")
            summary = result["summary"]
            print(
                f"{summary['ready']}/{summary['total']} scenarios ready "
                f"in {result['timings']['total_ms']:.1f} ms"
            )
        return 0 if result["status"] == "ready" else 3

    if args.command == "verdict" and args.verdict_command == "validate":
        from .contracts import load_plan, load_verdict
        from .contracts._validation import ContractError

        try:
            verdict_plan = load_plan(args.plan) if args.plan else None
            verdict = load_verdict(
                args.path,
                pack_dir=args.pack or args.path.parent,
                plan=verdict_plan,
            )
        except ContractError as exc:
            print(f"verdict invalid: {exc}", file=sys.stderr)
            return 2
        summary = verdict.summary_document()
        if args.json_output:
            _print_json(summary)
        else:
            label = verdict.verdict or "blocked"
            print(
                f"verdict valid: {label} for {verdict.test_id} "
                f"({len(verdict.claim_results)} claims)"
            )
        return 0

    if args.command == "verdict" and args.verdict_command == "submit":
        from .application import ApplicationError, submit_verdict
        from .contracts._validation import ContractError

        try:
            result = submit_verdict(
                args.path,
                plan_path=args.plan,
                pack_dir=args.pack,
                output_path=args.out,
            )
        except (ApplicationError, ContractError, OSError) as exc:
            print(f"verdict submit failed: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(result)
        else:
            print(f"verdict submitted: {result['output']} ({result['verdict_digest']})")
        return 0

    if args.command == "repair" and args.repair_command == "validate":
        from .contracts import load_plan, load_repair, load_verdict, validate_repair
        from .contracts._validation import ContractError

        try:
            repair_plan = load_plan(args.plan)
            repair_verdict = load_verdict(
                args.verdict,
                pack_dir=args.pack or args.verdict.parent,
                plan=repair_plan,
            )
            proposal = load_repair(args.path)
            validate_repair(
                proposal,
                verdict=repair_verdict,
                verdict_path=args.verdict,
                plan=repair_plan,
                base_path=args.base,
                evidence_root=args.evidence_root,
            )
        except ContractError as exc:
            print(f"repair invalid: {exc}", file=sys.stderr)
            return 2
        summary = proposal.summary_document()
        if args.json_output:
            _print_json(summary)
        else:
            print(f"repair valid: {proposal.kind} for {proposal.case_id}")
        return 0

    if args.command == "delivery" and args.delivery_command == "run":
        from .ci import CIError, run_delivery

        command = [part for part in args.cmd if part != "--"]
        try:
            delivery_result = run_delivery(
                run_dir=args.run_dir,
                run_id=args.run_id,
                project_id=args.project_id,
                launch_id=args.launch_id,
                job_run_id=args.job_run_id,
                artifact_dir=args.artifact_dir,
                receipt_path=args.receipt,
                command=command,
                retries=args.retries,
                timeout_s=args.timeout,
            )
        except CIError as exc:
            print(f"delivery invalid: {exc}", file=sys.stderr)
            return 2
        _print_json(delivery_result.receipt)
        return delivery_result.exit_code

    if args.command == "ci" and args.ci_command == "summary":
        from .controls import ControlError
        from .summary import render_summary

        try:
            text = render_summary(
                args.run_dir, args.negative_run, variant_inventory=args.variant_inventory
            )
        except (OSError, ValueError, ControlError) as exc:
            print(f"ci summary failed: {exc}", file=sys.stderr)
            return 2
        sys.stdout.write(text)
        return 0

    if args.command == "ci" and args.ci_command == "evaluate":
        from .ci import CIError, evaluate_ci, write_ci_receipt

        try:
            receipt = evaluate_ci(
                run_dir=args.run_dir,
                run_id=args.run_id,
                test_exit=args.test_exit,
                quality_mode=args.quality_mode,
                ui_plan=args.ui_plan,
                delivery_receipt=args.delivery_receipt,
                ctrf_path=args.ctrf,
                junit_path=args.junit,
                allow_empty=args.allow_empty,
                testplan_unresolved=args.testplan_unresolved,
                flaky=args.flaky,
                negative_runs=args.negative_run,
                require_variant_proof=args.require_variant_proof,
                variant_inventory=args.variant_inventory,
            )
            write_ci_receipt(args.out, receipt)
        except CIError as exc:
            print(f"ci invalid: {exc}", file=sys.stderr)
            return 2
        if args.json_output:
            _print_json(receipt)
        else:
            print(
                f"ci -> {args.out}: test={receipt['test']['exit_code']} "
                f"quality={receipt['quality']['exit_code']} "
                f"delivery={receipt['delivery']['exit_code']} final={receipt['final_exit']}"
            )
        return int(receipt["final_exit"])

    return 1


if __name__ == "__main__":
    sys.exit(main())
