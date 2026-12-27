"""Reporting exporters: ledger → integration formats (ADR-0013).

``run.jsonl`` is the only source of truth; every reporting system is a *sink*, fed
after the run by a pure function of the ledger. Nothing in the framework or in a
test suite imports a reporting library — capture is ambient, so a call site cannot
forget to record, and there is no second version of what happened.

**No format is special.** Allure is one module behind the same seam as everything
else; an exporter is a module exposing exactly two symbols::

    name: str
    export(run: LoadedRun, out_dir: Path) -> list[Path]

It receives the parsed, merged ledger (never raw files) and returns the files it
wrote. That is the whole contract, deliberately: an exporter that needs more
framework API means the *ledger* is missing data — extend schema ``testence/2`` by
appending a field, never by instrumenting test code.

Two ways to register one:

- in-tree, listed in :data:`BUILTIN_EXPORTERS` and stdlib-only (ADR-0007);
- out-of-tree, via the ``testence.exporters`` entry-point group — the mechanism the
  pytest plugin already uses for ``pytest11``. A third party ships its own
  distribution, with its own dependencies, and never touches this tree.

Modules are imported only when their name is requested, so a run that exports
nothing pays nothing, and deleting one exporter breaks exactly its own goldens.
"""

from __future__ import annotations

import importlib
from collections.abc import Sequence
from pathlib import Path, PureWindowsPath
from typing import Any, Protocol

from ._model import ATTACHMENT_POLICIES, LoadedRun, Step, Test

__all__ = [
    "ATTACHMENT_POLICIES",
    "BUILTIN_EXPORTERS",
    "ENTRY_POINT_GROUP",
    "Exporter",
    "ExporterError",
    "LoadedRun",
    "Step",
    "Test",
    "available",
    "export_many",
    "export_run",
    "load",
]

#: In-tree exporters. One line per format is the entire cost of shipping one.
BUILTIN_EXPORTERS: dict[str, str] = {
    "allure": "testence.export.allure",
    "ctrf": "testence.export.ctrf",
    "junit": "testence.export.junit",
}

#: Entry-point group third-party exporters register under.
ENTRY_POINT_GROUP = "testence.exporters"


class Exporter(Protocol):
    """Structural type of an exporter module (documentation, and what tests check)."""

    name: str

    def export(self, run: LoadedRun, out_dir: Path) -> list[Path]: ...


class ExporterError(RuntimeError):
    """Raised for an unknown or malformed exporter — never for a bad ledger."""


def _discovered() -> dict[str, Any]:
    """Third-party exporters, by name. Discovery never breaks the CLI: a broken
    distribution in the environment must not stop a built-in export."""
    try:
        from importlib.metadata import entry_points

        return {entry.name: entry for entry in entry_points(group=ENTRY_POINT_GROUP)}
    except Exception:  # noqa: BLE001  # pragma: no cover - environment-dependent
        return {}


def available() -> dict[str, str]:
    """Every registered exporter, name → where it came from."""
    found = {name: "built-in" for name in BUILTIN_EXPORTERS}
    for name, entry in _discovered().items():
        if name in found:
            continue
        dist = getattr(getattr(entry, "dist", None), "name", None)
        found[name] = f"entry point ({dist})" if dist else "entry point"
    return found


def load(name: str) -> Exporter:
    """Resolve an exporter by name, built-ins first.

    Built-ins win on purpose: an installed package must not silently redefine what
    ``--to allure`` means in a pipeline that has been green for a year.
    """
    module: Any
    if name in BUILTIN_EXPORTERS:
        module = importlib.import_module(BUILTIN_EXPORTERS[name])
    else:
        entry = _discovered().get(name)
        if entry is None:
            known = ", ".join(sorted(available())) or "none"
            raise ExporterError(f"unknown exporter {name!r}; available: {known}")
        try:
            module = entry.load()
        except Exception as exc:  # a third party's import error, reported as theirs
            raise ExporterError(f"exporter {name!r} failed to import: {exc}") from exc

    missing = [symbol for symbol in ("name", "export") if not hasattr(module, symbol)]
    if missing:
        raise ExporterError(
            f"exporter {name!r} ({getattr(module, '__name__', module)}) is missing "
            f"{', '.join(missing)}; an exporter must expose `name: str` and "
            "`export(run, out_dir) -> list[Path]`"
        )
    if not callable(module.export):
        raise ExporterError(f"exporter {name!r} has a non-callable `export`")
    return module


def default_out_dir(run_dir: Path, name: str) -> Path:
    """Where an export lands unless asked otherwise: ``<run-dir>/<name>-results``.

    Uniform across formats, and for Allure it is the directory ``allurectl`` already
    expects to be handed.
    """
    return Path(run_dir) / f"{name}-results"


def export_run(
    run_dir: Path | str,
    name: str,
    out_dir: Path | str | None = None,
    *,
    attachments: str = "full",
) -> list[Path]:
    """Render one integration format from a finished run.

    The ledger is read through :func:`testence.metrics.load_run`, so shard merging
    (ADR-0012) applies here exactly as it does for metrics and the HTML report. The
    run's recorded redaction policy is applied again before any exporter sees it, so
    evidence written before a rule existed does not leave in clear text (ADR-0024).
    ``attachments`` selects which pack files exporters may ship: ``full``,
    ``minimal`` (no network, ARIA or screenshot) or ``none``.
    """
    root = Path(run_dir)
    target = Path(out_dir) if out_dir is not None else default_out_dir(root, name)
    return _export_targets(root, [(name, target)], attachments, None)


def export_many(
    run_dir: Path | str,
    names: Sequence[str],
    out_dir: Path | str | None = None,
    *,
    attachments: str = "full",
    html: bool = False,
) -> list[Path]:
    """Read one finished run for several independent exporters.

    The output root contains <name>-results directories and optionally
    report.html. Resolve every exporter before writing. Files already
    written remain if a later exporter fails. Attachments are read on demand.
    """
    if not isinstance(names, Sequence) or isinstance(names, str) or not names:
        raise ExporterError("expected a non-empty sequence of exporter names")
    root = Path(run_dir)
    base = Path(out_dir) if out_dir is not None else root
    targets = []
    seen: set[str] = set()
    for name in names:
        if (
            not isinstance(name, str)
            or not name
            or PureWindowsPath(name).name != name
            or ":" in name
            or name in (".", "..")
        ):
            raise ExporterError(f"invalid exporter name for a batch: {name!r}")
        if name.casefold() in seen:
            raise ExporterError(f"duplicate exporter {name!r}")
        seen.add(name.casefold())
        targets.append((name, default_out_dir(base, name)))
    report = base / "report.html" if html else None
    resolved = base.resolve()
    for _, path in targets:
        if path.resolve() != resolved / path.name:
            raise ExporterError(f"redirected batch output: {path}")
        if path.exists() and not path.is_dir():
            raise ExporterError(f"expected a batch directory: {path}")
    if report is not None and (
        report.resolve() != resolved / report.name or (report.exists() and not report.is_file())
    ):
        raise ExporterError(f"invalid HTML output: {report}")
    return _export_targets(root, targets, attachments, report)


def _copy_json(value: Any) -> Any:
    """Share only immutable scalars from the reconciled JSON records."""
    if type(value) is dict:
        return {key: _copy_json(child) for key, child in value.items()}
    if type(value) is list:
        return [_copy_json(child) for child in value]
    return value


def _export_targets(
    root: Path, targets: list[tuple[str, Path]], attachments: str, report: Path | None
) -> list[Path]:
    from testence.evidence.reconcile import _reconcile
    from testence.evidence.sanitize import recorded_policy, redact_events
    from testence.metrics import load_run

    if attachments not in ATTACHMENT_POLICIES:
        raise ExporterError(
            f"unknown attachment policy {attachments!r}; use {', '.join(ATTACHMENT_POLICIES)}"
        )
    outputs = [(load(name), target) for name, target in targets]
    events = load_run(root)
    policy = recorded_policy(events)
    clean = redact_events(events, policy)
    del events
    files: list[Path] = []
    if report is not None:
        from testence.report.html import _render_redacted

        report.parent.mkdir(parents=True, exist_ok=True)
        files.append(_render_redacted(clean, root, report))
    # Apply the same post-redaction reconciliation as LoadedRun.from_events
    # once. Redaction created fresh rows and HTML has finished reading them.
    reconciled = _reconcile(clean, copy_events=False)[0]
    del clean
    for index, (exporter, target) in enumerate(outputs, 1):
        # A plugin may retain or mutate even nested fields. Transfer ownership
        # of the original clean records only to the last (or sole) consumer.
        run = LoadedRun._from_reconciled(
            reconciled if index == len(outputs) else _copy_json(reconciled), root
        )
        run.redaction_policy = policy
        run.attachments = attachments
        target.mkdir(parents=True, exist_ok=True)
        files.extend(exporter.export(run, target))
        del run
    return files
