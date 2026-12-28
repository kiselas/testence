"""Allure TestOps test-plan selection.

A TestOps launch hands the job a plan of test cases to run. Real plans drift from the
code: a case renamed or deleted last week is still in a plan built last month. One such
entry must not cost the whole launch its results, so by default an unresolved entry is
reported (terminal warning, ``testplan.unresolved`` ledger event, export and
``ci evaluate``) while every resolvable entry runs. ``unresolved="fail"`` keeps the
strict behaviour for pipelines that want it. A plan in which nothing resolves still
fails in both modes: a typo must not become a green run of zero tests.

An entry selects by ``id`` (the ``ALLURE_ID`` of every variant that carries it), or by
``selector`` in one of three forms: an allure-pytest ``fullName``
(``package.module#test`` — every variant, since allure-pytest names are
parameter-free), an exact pytest nodeid (one variant), or
``testence://<project>/<case>/<variant>``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .allure_compat import ALLURE_TESTPLAN_ENV as ALLURE_TESTPLAN_ENV
from .allure_compat import UNRESOLVED_POLICIES as UNRESOLVED_POLICIES
from .contracts.document import DocumentError
from .contracts.document import _object as _unique_keys

TESTPLAN_VERSION = "1.0"


class TestPlanError(ValueError):
    pass


@dataclass(frozen=True)
class TestPlanEntry:
    id: str | None = None
    selector: str | None = None

    def describe(self) -> dict[str, str]:
        return {
            **({"id": self.id} if self.id is not None else {}),
            **({"selector": self.selector} if self.selector is not None else {}),
        }


@dataclass(frozen=True)
class TestPlan:
    version: str
    tests: tuple[TestPlanEntry, ...]
    #: Fields this reader does not know. Ignored, and reported, so that a TestOps
    #: release adding one does not break every launch.
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class SelectionCandidate:
    nodeid: str
    project_id: str
    case_id: str
    variant_id: str
    allure_id: str | None = None
    full_name: str | None = None

    @property
    def namespaced_selector(self) -> str:
        return f"testence://{self.project_id}/{self.case_id}/{self.variant_id}"


@dataclass(frozen=True)
class Selection:
    selected: frozenset[int]
    unresolved: tuple[TestPlanEntry, ...] = field(default_factory=tuple)


def load_testplan(path: Path | str) -> TestPlan:
    source = Path(path)
    try:
        raw = source.read_bytes()
    except OSError as exc:
        raise TestPlanError(f"cannot read Allure test plan {source}: {exc}") from exc
    if len(raw) > 1_048_576:
        raise TestPlanError("Allure test plan exceeds 1 MiB")
    try:
        value = json.loads(raw, object_pairs_hook=_unique_keys)
    except (UnicodeDecodeError, json.JSONDecodeError, DocumentError) as exc:
        raise TestPlanError(f"invalid Allure test plan JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise TestPlanError("Allure test plan must be an object")
    warnings: list[str] = []
    unknown = sorted(set(value) - {"version", "tests"})
    if unknown:
        warnings.append("ignored unknown Allure test plan field(s): " + ", ".join(unknown))
    if value.get("version") != TESTPLAN_VERSION:
        raise TestPlanError(f"Allure test plan version must be {TESTPLAN_VERSION!r}")
    raw_tests = value.get("tests")
    if not isinstance(raw_tests, list):
        raise TestPlanError("Allure test plan tests must be an array")
    entries: list[TestPlanEntry] = []
    seen: set[tuple[str | None, str | None]] = set()
    ignored_entry_fields: set[str] = set()
    for index, raw_entry in enumerate(raw_tests):
        path_label = f"Allure test plan tests[{index}]"
        if not isinstance(raw_entry, dict):
            raise TestPlanError(f"{path_label} must be an object")
        ignored_entry_fields.update(set(raw_entry) - {"id", "selector"})
        raw_id = raw_entry.get("id")
        if isinstance(raw_id, bool) or (raw_id is not None and not isinstance(raw_id, (str, int))):
            raise TestPlanError(f"{path_label}.id must be a string or integer")
        entry_id = str(raw_id).strip() if raw_id is not None else None
        selector_value = raw_entry.get("selector")
        if selector_value is not None and not isinstance(selector_value, str):
            raise TestPlanError(f"{path_label}.selector must be a string")
        selector = selector_value.strip().replace("\\", "/") if selector_value else None
        if not entry_id and not selector:
            raise TestPlanError(f"{path_label} requires id or selector")
        entry = TestPlanEntry(entry_id or None, selector)
        key = (entry.id, entry.selector)
        if key in seen:
            # A repeated entry selects nothing new; it is not worth failing a launch.
            continue
        seen.add(key)
        entries.append(entry)
    if ignored_entry_fields:
        warnings.append(
            "ignored unknown Allure test plan entry field(s): "
            + ", ".join(sorted(ignored_entry_fields))
        )
    return TestPlan(TESTPLAN_VERSION, tuple(entries), tuple(warnings))


def resolve(
    plan: TestPlan, candidates: list[SelectionCandidate], *, unresolved: str = "warn"
) -> Selection:
    """Indices of the candidates a plan selects, and the entries that matched none."""
    if unresolved not in UNRESOLVED_POLICIES:
        raise TestPlanError(f"unresolved policy must be one of {', '.join(UNRESOLVED_POLICIES)}")
    # Only index requested keys. Keep IDs and selectors separate even when
    # their spelling coincides. A match can satisfy several different entries.
    ids = {e.id: False for e in plan.tests if e.id is not None}
    selectors = {e.selector: False for e in plan.tests if e.selector is not None}
    namespaced = any(key.startswith("testence://") for key in selectors)
    selected: set[int] = set()
    for index, candidate in enumerate(candidates):
        if candidate.allure_id is not None and candidate.allure_id in ids:
            ids[candidate.allure_id] = True
            selected.add(index)
        if selectors:
            for alias in (
                candidate.nodeid.replace("\\", "/"),
                candidate.namespaced_selector if namespaced else None,
                candidate.full_name or None,
            ):
                if alias is not None and alias in selectors:
                    selectors[alias] = True
                    selected.add(index)
    missing = [
        e
        for e in plan.tests
        if not (
            (e.id is not None and ids[e.id]) or (e.selector is not None and selectors[e.selector])
        )
    ]
    if missing and unresolved == "fail":
        first = missing[0]
        raise TestPlanError(
            f"{len(missing)} Allure test plan entr{'y' if len(missing) == 1 else 'ies'} "
            f"did not resolve (first: id={first.id!r}, selector={first.selector!r})"
        )
    if plan.tests and not selected:
        raise TestPlanError(
            f"no Allure test plan entry resolved to a collected test ({len(missing)} entries); "
            "check the plan against this job's test paths"
        )
    return Selection(frozenset(selected), tuple(missing))


def select_candidates(plan: TestPlan, candidates: list[SelectionCandidate]) -> set[int]:
    """Strict selection: every entry must resolve. Kept for callers of 0.1.0a1."""
    return set(resolve(plan, candidates, unresolved="fail").selected)
