"""Pytest integration: lifecycle ledger, per-test evidence, failure packs.

The pytest hooks own result recording so a test exists even when it never requests
``ex`` or fails before that fixture can be created. ``ex`` remains the author-facing
Actions fixture and contributes browser evidence when it is present.
"""

from __future__ import annotations

import hashlib
import os
import platform
import re
import sys
import time
import warnings
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import urlsplit

import pytest

if sys.version_info < (3, 11):
    from exceptiongroup import BaseExceptionGroup

from testence import __version__, allure_compat, host, kernels
from testence.actors import ActorError, Actors
from testence.assurance import POLICY_DIGEST
from testence.auth import AuthContext, from_settings
from testence.auth.base import session_secrets
from testence.auth.strategies import api_headers_from_storage, is_custom_scheme
from testence.config import Settings, SettingsError
from testence.contracts import PlanSpec, load_plan
from testence.contracts._validation import ContractError
from testence.contracts.plan import collection_plan_loader
from testence.controls import Control, ControlError, resolve_control
from testence.dsl import Actions
from testence.engine import Engine, create_engine, engine_capabilities
from testence.engine.browserless import HTTP_SCHEMES, BrowserlessSession
from testence.engine.protocol import network_incomplete
from testence.evidence import RUN_ID_ENV, EvidenceWriter, new_run_id
from testence.fingerprints import DEFAULT_STORE, FingerprintStore
from testence.identity import TestIdentity, proof_id, source_case_id, variant_id
from testence.isolation import TestNamespace
from testence.oracle_suggest import net_digest
from testence.persistence import PersistenceTracker, Rule, persistence_rules
from testence.reruns import RERUNS_ENV, Reruns, rerun_count
from testence.schedule import (
    SCHEDULES,
    durations_from_history,
    longest_first,
    xdist_group_key,
    xdist_groups,
)
from testence.tracebacks import FULL_TRACE_ENV, FULL_TRACE_HINT, shorten
from testence.triage import assemble_pack
from testence.triage.heal import propose

if TYPE_CHECKING:
    # urllib.request and http.client cost start-up that a run without the API
    # fixture never uses; the fixture imports the client when it is requested.
    from testence._xdist_handoff import ParkedQueue
    from testence.api import ApiClient, Recorder
    from testence.fixture_profile import FixtureTimings
    from testence.profiling import Profiler

_WARM_ENGINE: Engine | None = None
_WARM_ENGINE_KEY: tuple[Any, ...] | None = None
_WARM_ENGINE_ANY_FAILED = False


def _engine_key(settings: Settings) -> tuple[Any, ...]:
    """Fields that change the browser connection or context contract."""
    return (
        settings.base_url,
        settings.api_prefix,
        settings.cdp_url,
        getattr(settings, "execution_mode", "isolated"),
        settings.browser_channel,
        getattr(settings, "debug_port", 0),
        settings.headed,
        settings.timeout_ms,
        settings.verify_tls,
        settings.ca_bundle,
        tuple(sorted((str(key), repr(value)) for key, value in settings.extra.items())),
    )


def _acquire_warm_engine(settings: Settings) -> Engine:
    global _WARM_ENGINE, _WARM_ENGINE_KEY, _WARM_ENGINE_ANY_FAILED
    key = _engine_key(settings)
    if _WARM_ENGINE is not None and _WARM_ENGINE_KEY != key:
        close_warm_engine()
    if _WARM_ENGINE is None:
        _WARM_ENGINE = create_engine(settings)
        _WARM_ENGINE.start()
        _WARM_ENGINE_KEY = key
        _WARM_ENGINE_ANY_FAILED = False
    return _WARM_ENGINE


def close_warm_engine() -> None:
    """Close the engine retained by an opt-in warm CLI process, if any."""
    global _WARM_ENGINE, _WARM_ENGINE_KEY, _WARM_ENGINE_ANY_FAILED
    if _WARM_ENGINE is not None:
        _WARM_ENGINE.stop(keep_browser=_WARM_ENGINE_ANY_FAILED)
    _WARM_ENGINE = None
    _WARM_ENGINE_KEY = None
    _WARM_ENGINE_ANY_FAILED = False


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("testence")
    group.addoption(
        "--testence-variant-inventory",
        metavar="FILE",
        help="check the selected required PlanSpec bindings against a reviewed inventory before setup",
    )
    group.addoption(
        "--testence-fixture-timing",
        action="store_true",
        help="measure fixture setup and request finalizers by scope and name",
    )
    group.addoption(
        "--testence-base-url", default=None, help="target server; overrides settings/env"
    )
    group.addoption(
        "--testence-profile", default=None, help="settings profile to use (e.g. staging, local)"
    )
    group.addoption(
        "--testence-auth",
        default=None,
        help="auth scheme: none|form|api-session|bearer|basic|attached",
    )
    group.addoption(
        "--testence-cdp",
        default=None,
        help="attach to a running Chrome (e.g. http://127.0.0.1:9222) instead of launching",
    )
    group.addoption(
        "--testence-browser-channel",
        default=None,
        help="browser channel to launch (default: Playwright-bundled chromium)",
    )
    group.addoption("--testence-headless", action="store_true", default=False)
    group.addoption(
        "--testence-browser-reuse",
        action="store_true",
        default=False,
        help="keep one owned browser per worker; create a fresh context for every test",
    )
    group.addoption("--testence-runs-root", default=None)
    group.addoption("--testence-api-prefix", default=None)
    group.addoption(
        "--testence-empty-testplan",
        choices=("fail", "noop"),
        default=os.environ.get("TESTENCE_EMPTY_TESTPLAN", "fail"),
        help="policy for an explicitly empty Allure test plan (default: fail)",
    )
    group.addoption(
        "--testence-allure-results",
        default=os.environ.get("TESTENCE_ALLURE_RESULTS") or None,
        help=(
            "write Allure results into this directory as each test ends, for "
            "allurectl watch (same bytes as testence export --to allure)"
        ),
    )
    group.addoption(
        "--testence-reruns",
        default=os.environ.get(RERUNS_ENV) or None,
        metavar="N",
        help=(
            "repeat a failed test up to N times (0-5); every attempt is recorded and a "
            "pass after a repeat is reported as flaky (env TESTENCE_RERUNS)"
        ),
    )
    group.addoption(
        "--testence-control",
        default=None,
        metavar="NAME",
        help=(
            "run with one negative control declared under controls in testence.json; "
            "the run proves that tests fail for their claims, never product behaviour "
            "(ADR-0033)"
        ),
    )
    group.addoption(
        "--testence-schedule",
        choices=SCHEDULES,
        default=os.environ.get("TESTENCE_SCHEDULE") or "default",
        help=(
            "order of tests under pytest-xdist: longest-first starts the slowest tests "
            "(by earlier test.end durations) first; balanced also limits upfront work "
            "under --dist load or balances the initial groups under --dist loadgroup; "
            "without history the order is unchanged (env TESTENCE_SCHEDULE)"
        ),
    )
    group.addoption(
        "--testence-test-timeout",
        default=None,
        metavar="SECONDS",
        help="fail a test that runs longer, with the stack where it hung; the process "
        "lives (env TESTENCE_TEST_TIMEOUT, testence.json test_timeout_s, marker timeout_s)",
    )
    group.addoption(
        "--testence-full-trace",
        action="store_true",
        default=_as_bool(os.environ.get(FULL_TRACE_ENV, "")),
        help=(
            "keep the frames of Testence and Playwright below the test in failure "
            "tracebacks, for debugging Testence itself (env TESTENCE_FULL_TRACE=1)"
        ),
    )
    group.addoption(
        "--testence-testplan-unresolved",
        choices=allure_compat.UNRESOLVED_POLICIES,
        default=os.environ.get("TESTENCE_TESTPLAN_UNRESOLVED", "warn"),
        help=(
            "Allure test plan entries that match no collected test: warn and run the "
            "rest (default), or fail before execution"
        ),
    )


def pytest_configure(config: pytest.Config) -> None:
    """Name the run before xdist spawns anyone.

    Workers are subprocesses of this process, so an environment variable set here
    reaches all of them — which is how every worker writes its ledger into one run
    directory instead of inventing a directory each. ``setdefault``: a worker runs
    this hook too and must keep the inherited value.
    """
    config.addinivalue_line(
        "markers",
        "testence_parallel: declares worker-isolated seed/cleanup for explicit parallel debug",
    )
    config.addinivalue_line(
        "markers",
        "testence(plan, claims, case_id, allure_id, title, description, severity, labels, "
        "links, tms, anonymous, fresh_page, timeout_s): bind a test to a PlanSpec case "
        "and/or describe it for reports; anonymous=True runs ex without logging in; "
        "fresh_page=True opts out of page_reuse: module; timeout_s is the test's deadline",
    )
    reruns = rerun_count(config)
    if reruns and config.getoption("--testence-control"):
        # A repeated attempt can erase the defect signature the control exists to show.
        raise pytest.UsageError("--testence-control cannot be combined with --testence-reruns")
    if reruns and not config.pluginmanager.has_plugin("testence-reruns"):
        config.pluginmanager.register(Reruns(reruns), "testence-reruns")
    inventory = config.getoption("--testence-variant-inventory", default=None)
    if inventory is not None:
        from .variant_collection import VariantCollection

        config.pluginmanager.register(VariantCollection(inventory), "testence-variant-inventory")
    config.stash[_RECORD_KEY] = _asked_to_record(config)
    try:
        from testence import allure_hooks
    except ImportError:  # the allure package is not installed
        pass
    else:
        config.stash[_ALLURE_DYNAMIC_KEY] = allure_hooks.install(config)
    if RUN_ID_ENV not in os.environ:
        run_id = new_run_id()
        os.environ[RUN_ID_ENV] = run_id
        config.stash[_OWN_RUN_ID_KEY] = run_id
    _plan_schedule(config)


#: Durations (ms by node id) the controller hands to its workers for longest-first.
_DURATIONS_KEY = pytest.StashKey[dict[str, float]]()


def _plan_schedule(config: pytest.Config) -> None:
    """Read the history once on the controller and plan worker ordering."""
    schedule = config.getoption("--testence-schedule", default="default")
    if schedule not in ("longest-first", "balanced"):
        return
    balanced = schedule == "balanced"
    workerinput = getattr(config, "workerinput", None)
    if isinstance(workerinput, dict):
        durations = workerinput.get("testence_durations")
        if (durations or balanced) and not config.pluginmanager.has_plugin("testence-schedule"):
            workers = int(workerinput.get("workercount", 0)) if balanced else 0
            config.pluginmanager.register(
                _LongestFirst(
                    durations or {}, workers, workerinput.get("testence_dist") == "loadgroup"
                ),
                "testence-schedule",
            )
        return  # the controller read the history (pytest_configure_node)
    dist = str(getattr(config.option, "dist", "no") or "no")
    if dist not in ("load", "loadgroup"):
        if dist != "no":
            raise pytest.UsageError(
                f"--testence-schedule {schedule} works with --dist load or loadgroup"
            )
        return  # a serial run has no workers to balance
    try:
        runs_root = _settings_from_config(config).runs_root
    except (OSError, ValueError, SettingsError):
        return  # the session reports invalid settings itself
    durations = durations_from_history(runs_root, exclude_run=os.environ.get(RUN_ID_ENV, ""))
    if not durations:
        return
    config.stash[_DURATIONS_KEY] = durations
    if dist == "loadgroup":
        # xdist sorts groups by their number of tests unless told to keep the
        # collection order, which is the longest-first order the workers build.
        config.option.loadscopereorder = False
    elif balanced and getattr(config.option, "maxschedchunk", None) is None:
        # A default xdist load batch can pin the entire slow prefix on one
        # worker. Keep xdist's minimum initial pair and refill on demand.
        config.option.maxschedchunk = 1


def pytest_unconfigure(config: pytest.Config) -> None:
    """Take back the run id this session put into the environment.

    Left behind, it named every later pytest session in the process — an embedder
    calling ``pytest.main`` twice — as if the CLI had started it, so a suite that
    never used Testence recorded a run, and into the first session's directory.
    """
    own = config.stash.get(_OWN_RUN_ID_KEY, None)
    if own is not None and os.environ.get(RUN_ID_ENV) == own:
        del os.environ[RUN_ID_ENV]


def _asked_to_record(config: pytest.Config) -> bool:
    """Whether this session records a run whatever its tests use.

    The ``testence`` CLI names the run in the environment before it starts pytest,
    and a ``--testence-*`` option on the command line is a request for a Testence
    session — which is how a whole suite, Testence tests or not, is recorded for
    Allure. Otherwise a session records only once a collected test uses Testence
    (``_uses_testence``). An xdist worker takes the controller's answer, because it
    inherits the run id the controller put into the environment.
    """
    workerinput = getattr(config, "workerinput", None)
    if isinstance(workerinput, dict):
        return bool(workerinput.get("testence_record", False))
    return (
        RUN_ID_ENV in os.environ
        or any(config.getoption(option) for option in _RECORDING_OPTIONS)
        or rerun_count(config) > 0
    )


#: Options that configure a Testence session. The two Allure test plan policies are
#: not among them: they only matter to a session that is already recording.
_RECORDING_OPTIONS = (
    "--testence-variant-inventory",
    "--testence-fixture-timing",
    "--testence-base-url",
    "--testence-profile",
    "--testence-auth",
    "--testence-cdp",
    "--testence-browser-channel",
    "--testence-headless",
    "--testence-runs-root",
    "--testence-api-prefix",
    "--testence-allure-results",
)


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node: Any) -> None:
    """Hand the controller's recording decision to an xdist worker."""
    node.workerinput["testence_record"] = node.config.stash.get(_RECORD_KEY, False)
    # xdist resets the worker's own dist option to "no".
    node.workerinput["testence_dist"] = node.config.option.dist
    state = _ACTIVE_STATE
    if node.config.option.dist == "each" and state is not None and state.parked_queues:
        # A clone can collect everything but receive only the parked suffix.
        # This marker alone never transfers an obligation.
        node.workerinput["testence_each_replacement"] = True
    durations = node.config.stash.get(_DURATIONS_KEY, None)
    if durations:
        node.workerinput["testence_durations"] = durations


def _uses_testence(item: pytest.Item) -> bool:
    if item.get_closest_marker("testence") is not None:
        return True
    return any(
        name == "ex" or name.startswith("testence_") for name in getattr(item, "fixturenames", ())
    )


@dataclass(frozen=True)
class _TestContract:
    plan: PlanSpec
    path: str
    claims: tuple[str, ...]
    case_id: str
    persistence: dict[str, Rule]

    def ledger_context(self) -> dict[str, Any]:
        from testence.table import declarations as table_declarations
        from testence.together import declarations

        grouped = declarations(self.plan)
        tables = table_declarations(self.plan)
        assertions = [
            {
                "id": assertion.id,
                "claim_id": assertion.claim_id,
                "oracle": assertion.oracle,
                "required": assertion.required,
                **({"simultaneous": grouped[assertion.id]} if assertion.id in grouped else {}),
                **({"table": tables[assertion.id]} if assertion.id in tables else {}),
                **(
                    {"persistence": self.persistence[assertion.id].declaration()}
                    if assertion.id in self.persistence
                    else {}
                ),
                **({"expected": assertion.expected} if assertion.expected else {}),
            }
            for assertion in self.plan.assertions
            if assertion.claim_id in self.claims
        ]
        scenario = next(item for item in self.plan.scenarios if item.id == self.case_id)
        return {
            "plan": {
                "schema": self.plan.schema,
                "project_id": self.plan.project_id,
                "id": self.plan.id,
                "path": self.path,
                "digest": self.plan.digest,
            },
            "claims": list(self.claims),
            "scenario_title": scenario.title,
            "claim_statements": [
                {"id": claim.id, "statement": claim.statement}
                for claim in self.plan.claims
                if claim.id in self.claims
            ],
            "assertions": assertions,
            "plan_digest": self.plan.digest,
            "policy_digest": POLICY_DIGEST,
            **({"owner": self.plan.owner} if self.plan.owner else {}),
            **({"risk": scenario.risk} if scenario.risk else {}),
            "capabilities": list(scenario.capabilities),
            "requirements": [
                {"id": item.id, **({"url": item.url} if item.url else {})}
                for item in self.plan.requirements
            ],
            "issues": [
                {"id": item.id, **({"url": item.url} if item.url else {})}
                for item in self.plan.issues
            ],
        }


_SEVERITIES = ("blocker", "critical", "normal", "minor", "trivial")
_METADATA_FIELDS = frozenset(
    {"allure_id", "title", "description", "severity", "labels", "links", "tms"}
)

#: Case-id shapes of the systems whose JUnit properties Testence writes by name.
#: Any other system is accepted verbatim and exported as ``tms.<system>``.
_TMS_PATTERNS = {
    "testrail": re.compile(r"^C?[1-9][0-9]*$"),
    "xray": re.compile(r"^[A-Z][A-Z0-9_]*-[1-9][0-9]*$"),
}
_CONTRACT_FIELDS = frozenset({"plan", "claims", "case_id"})
#: How the test runs: ``anonymous=True`` keeps ``ex`` from logging in;
#: ``fresh_page=True`` gives it a page of its own under ``page_reuse: module``.
_SESSION_FIELDS = frozenset({"anonymous", "fresh_page", "timeout_s"})


@dataclass(frozen=True)
class _TestMetadata:
    """How a test is described to people and reporting tools. No plan required."""

    allure_id: str | None = None
    title: str | None = None
    description: str | None = None
    labels: tuple[tuple[str, str], ...] = ()
    links: tuple[tuple[str, str, str], ...] = ()
    tms: tuple[tuple[str, tuple[str, ...]], ...] = ()

    def allure_overrides(self) -> dict[str, Any]:
        document: dict[str, Any] = {}
        if self.title:
            document["title"] = self.title
        if self.description:
            document["description"] = self.description
        if self.labels:
            document["labels"] = [{"name": name, "value": value} for name, value in self.labels]
        if self.links:
            document["links"] = [
                {"type": kind, "url": url, "name": name} for kind, url, name in self.links
            ]
        return document


def _optional_text(kwargs: dict[str, Any], field: str) -> str | None:
    value = kwargs.get(field)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ContractError(f"@pytest.mark.testence {field} must be a non-empty string")
    return value.strip()


def _resolve_metadata(item: pytest.Item) -> _TestMetadata:
    marker = item.get_closest_marker("testence")
    kwargs = dict(marker.kwargs) if marker is not None else {}
    raw_allure_id = kwargs.get("allure_id")
    if raw_allure_id is not None and (
        isinstance(raw_allure_id, bool) or not isinstance(raw_allure_id, (str, int))
    ):
        raise ContractError("@pytest.mark.testence allure_id must be a string or integer")
    allure_id = str(raw_allure_id).strip() if raw_allure_id is not None else None
    if raw_allure_id is not None and not allure_id:
        raise ContractError("@pytest.mark.testence allure_id must not be empty")
    labels: list[tuple[str, str]] = []
    severity = _optional_text(kwargs, "severity")
    if severity is not None:
        if severity not in _SEVERITIES:
            raise ContractError(
                "@pytest.mark.testence severity must be one of " + ", ".join(_SEVERITIES)
            )
        labels.append(("severity", severity))
    raw_labels = kwargs.get("labels", {})
    if not isinstance(raw_labels, dict):
        raise ContractError("@pytest.mark.testence labels must be a mapping of name to value(s)")
    for name, value in raw_labels.items():
        values = value if isinstance(value, (list, tuple)) else [value]
        if not isinstance(name, str) or not name.strip() or not values:
            raise ContractError("@pytest.mark.testence labels need non-empty names and values")
        for entry in values:
            if not isinstance(entry, (str, int)) or isinstance(entry, bool) or not str(entry):
                raise ContractError(
                    f"@pytest.mark.testence label {name!r} values must be strings or integers"
                )
            labels.append((name.strip(), str(entry)))
    raw_links = kwargs.get("links", [])
    if not isinstance(raw_links, (list, tuple)):
        raise ContractError("@pytest.mark.testence links must be a list")
    links: list[tuple[str, str, str]] = []
    for entry in raw_links:
        if isinstance(entry, str):
            entry = {"url": entry}
        if not isinstance(entry, dict) or not isinstance(entry.get("url"), str):
            raise ContractError("@pytest.mark.testence links must be URLs or {url, name, type}")
        url = entry["url"].strip()
        kind = str(entry.get("type") or "link")
        if not url or kind not in {"link", "issue", "tms"}:
            raise ContractError("@pytest.mark.testence link type must be link, issue or tms")
        links.append((kind, url, str(entry.get("name") or url)))
    return _TestMetadata(
        allure_id=allure_id or allure_compat.allure_id(item),
        title=_optional_text(kwargs, "title"),
        description=_optional_text(kwargs, "description"),
        labels=tuple(labels),
        links=tuple(links),
        tms=_resolve_tms(kwargs.get("tms", {})),
    )


def _resolve_tms(raw: Any) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """``tms={"testrail": "C123", "xray": "PROJ-12", ...}``: case ids per system.

    TestRail ids gain their ``C`` prefix; an Xray result names exactly one Test
    issue, so Xray takes a single key.
    """
    if not isinstance(raw, dict):
        raise ContractError("@pytest.mark.testence tms must be a mapping of system to case id(s)")
    resolved: list[tuple[str, tuple[str, ...]]] = []
    for system, value in raw.items():
        if not isinstance(system, str) or not re.fullmatch(r"[a-z][a-z0-9_-]*", system):
            raise ContractError(
                f"@pytest.mark.testence tms system {system!r} must be a lowercase name"
            )
        values = list(value) if isinstance(value, (list, tuple)) else [value]
        ids: list[str] = []
        for entry in values:
            if (
                isinstance(entry, bool)
                or not isinstance(entry, (str, int))
                or not str(entry).strip()
            ):
                raise ContractError(
                    f"@pytest.mark.testence tms {system!r} ids must be strings or integers"
                )
            case = str(entry).strip()
            pattern = _TMS_PATTERNS.get(system)
            if pattern is not None and not pattern.fullmatch(case):
                raise ContractError(
                    f"@pytest.mark.testence tms {system!r} id {case!r} is malformed"
                )
            if system == "testrail" and not case.startswith("C"):
                case = f"C{case}"
            ids.append(case)
        if not ids:
            raise ContractError(f"@pytest.mark.testence tms {system!r} needs at least one id")
        if system == "xray" and len(ids) != 1:
            raise ContractError("@pytest.mark.testence tms 'xray' takes exactly one Test key")
        resolved.append((system, tuple(ids)))
    return tuple(sorted(resolved))


_METADATA_KEY = pytest.StashKey[_TestMetadata]()
_WATCH_KEY = pytest.StashKey[Any]()
_EXPIRED_KEY = pytest.StashKey[list[Any]]()
_CONTRACT_KEY = pytest.StashKey[_TestContract | None]()
_IDENTITY_KEY = pytest.StashKey[dict[str, Any]]()
_TESTPLAN_NOOP_KEY = pytest.StashKey[bool]()


def _resolve_contract(
    item: pytest.Item,
    root: Path,
    available_capabilities: frozenset[str] | None = None,
    *,
    plan_loader: Callable[[Path], PlanSpec] = load_plan,
) -> _TestContract | None:
    """Resolve each plan anew inside the canonical root of this collection."""
    marker = item.get_closest_marker("testence")
    if marker is None:
        return None
    if marker.args:
        raise ContractError("@pytest.mark.testence accepts keyword arguments only")
    unknown = sorted(set(marker.kwargs) - _CONTRACT_FIELDS - _METADATA_FIELDS - _SESSION_FIELDS)
    if unknown:
        raise ContractError("unknown testence marker field(s): " + ", ".join(unknown))
    if not _CONTRACT_FIELDS & set(marker.kwargs):
        # Metadata only: a test described for reports without a PlanSpec.
        return None
    plan_value = marker.kwargs.get("plan")
    if not isinstance(plan_value, str) or not plan_value.strip():
        raise ContractError("@pytest.mark.testence requires plan='specs/<feature>.md'")
    raw_claims = marker.kwargs.get("claims")
    if isinstance(raw_claims, str):
        claims = (raw_claims,)
    elif isinstance(raw_claims, (list, tuple)) and all(
        isinstance(claim, str) for claim in raw_claims
    ):
        claims = tuple(raw_claims)
    else:
        raise ContractError("@pytest.mark.testence requires claims=['claim.id', ...]")

    candidate = (root / plan_value).resolve()
    if candidate != root and root not in candidate.parents:
        raise ContractError("testence plan path must stay inside the repository")
    plan = plan_loader(candidate)
    plan.require_claims(claims)
    case_value = marker.kwargs.get("case_id")
    if case_value is not None and not isinstance(case_value, str):
        raise ContractError("@pytest.mark.testence case_id must be a string")
    case_id = plan.resolve_case(case_value, claims)
    scenario = next(candidate for candidate in plan.scenarios if candidate.id == case_id)
    if available_capabilities is not None:
        missing = sorted(set(scenario.capabilities) - available_capabilities)
        if missing:
            raise ContractError(
                f"case {case_id!r} requires unsupported engine capability: {', '.join(missing)}"
            )
    return _TestContract(
        plan,
        candidate.relative_to(root).as_posix(),
        claims,
        case_id,
        persistence_rules(plan, getattr(getattr(item, "callspec", None), "params", {}), claims),
    )


def _fail_worker_collection(
    config: pytest.Config, nodeid: str, items: list[pytest.Item], message: str
) -> None:
    # UsageError still sends xdist a nonempty collection from pytest's finally
    # block. Report the failure before the scheduler receives any runnable IDs.
    config.hook.pytest_collectreport(
        report=pytest.CollectReport(
            nodeid=nodeid,
            outcome="failed",
            longrepr=f"{message} Aborted collection of {len(items)} items.",
            result=[],
        )
    )
    items.clear()


class _LongestFirst:
    """Orders a worker's collection by the controller's durations, after every other
    plugin has filtered it. Every worker gets the same durations and sorts stably, so
    the collections xdist compares stay identical."""

    def __init__(
        self, durations: dict[str, float], workers: int = 0, grouped: bool = False
    ) -> None:
        self.durations = durations
        self.workers = workers
        self.grouped = grouped

    @pytest.hookimpl(wrapper=True)
    def pytest_collection_modifyitems(self, items: list[pytest.Item]) -> Iterator[None]:
        yield  # every other implementation, filters included, has run
        if self.workers > 1 and not self.grouped:
            for item in items:
                if not xdist_groups(item):
                    continue
                _fail_worker_collection(
                    item.config,
                    item.nodeid,
                    items,
                    "--testence-schedule balanced requires --dist loadgroup for xdist_group tests.",
                )
                return
        items[:] = longest_first(
            items,
            self.durations,
            nodeid=_test_id,
            group=xdist_group_key,
            prefetch_workers=self.workers if self.grouped else 0,
        )


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    state = config.stash.get(_LIFECYCLE_KEY, None)
    plan_loader = collection_plan_loader()
    root = config.rootpath.resolve()
    available_capabilities = (
        engine_capabilities(create_engine(state.settings)) if state is not None else None
    )
    for item in items:
        try:
            contract = _resolve_contract(
                item,
                root,
                available_capabilities=available_capabilities,
                plan_loader=plan_loader,
            )
            item.stash[_CONTRACT_KEY] = contract
            item.stash[_METADATA_KEY] = _resolve_metadata(item)
            project_id = (
                contract.plan.project_id
                if contract is not None and contract.plan.project_id != "legacy"
                else (state.settings.project_id if state is not None else "unconfigured")
            )
            raw_parameters = dict(getattr(getattr(item, "callspec", None), "params", {}) or {})
            nodeid = _test_id(item)
            item_variant_id, parameters = variant_id(raw_parameters, nodeid=nodeid)
            item.stash[_IDENTITY_KEY] = {
                "project_id": project_id,
                "case_id": contract.case_id if contract is not None else source_case_id(nodeid),
                "variant_id": item_variant_id,
                "parameters": parameters,
            }
        except ContractError as exc:
            message = f"{_test_id(item)}: invalid Testence contract: {exc}"
            if _xdist_worker(config):
                _fail_worker_collection(config, item.nodeid, items, message)
                return
            raise pytest.UsageError(message) from exc
    _warn_about_allure_identity(config, items)
    try:
        _apply_testplan(config, items)
    except pytest.UsageError as exc:
        if not _xdist_worker(config):
            raise
        _fail_worker_collection(config, allure_compat.ALLURE_TESTPLAN_ENV, items, str(exc))


def _warn_about_allure_identity(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Two different tests claiming one TestOps case merge their histories."""
    owners: dict[str, set[str]] = {}
    for item in items:
        metadata = item.stash.get(_METADATA_KEY, None)
        if metadata is None or not metadata.allure_id:
            continue
        owners.setdefault(metadata.allure_id, set()).add(
            allure_compat.full_name(_test_id(item), getattr(item, "originalname", None))
        )
    for allure_id, names in sorted(owners.items()):
        if len(names) > 1:
            warnings.warn(
                pytest.PytestWarning(
                    f"Allure ID {allure_id} is set on {len(names)} different tests "
                    f"({', '.join(sorted(names))}); their TestOps results will share one case"
                ),
                stacklevel=1,
            )
    from testence.evidence.sanitize import is_sensitive_key

    for item in items:
        params = getattr(getattr(item, "callspec", None), "params", {}) or {}
        for name, value in params.items():
            if (
                is_sensitive_key(name)
                and isinstance(value, (str, int))
                and str(value)
                and any(
                    candidate in _test_id(item)
                    for candidate in (
                        str(value),
                        str(value).encode("unicode_escape").decode("ascii"),
                    )
                )
            ):
                warnings.warn(
                    pytest.PytestWarning(
                        f"{_test_id(item).partition('[')[0]}: parameter {name!r} "
                        "puts its value into the test id, "
                        "which every report and upload shows; give parametrize ids=..."
                    ),
                    stacklevel=1,
                )
    if config.pluginmanager.hasplugin("allure_pytest") and getattr(
        config.option, "allure_report_dir", None
    ):
        warnings.warn(
            pytest.PytestWarning(
                "allure-pytest is also writing results (--alluredir); uploading both it and "
                "the Testence export creates duplicate results in Allure"
            ),
            stacklevel=1,
        )


def _apply_testplan(config: pytest.Config, items: list[pytest.Item]) -> None:
    raw_path = os.environ.get(allure_compat.ALLURE_TESTPLAN_ENV)
    if raw_path is None:
        return
    if not raw_path.strip():
        raise pytest.UsageError(f"{allure_compat.ALLURE_TESTPLAN_ENV} must not be empty")
    from testence.testplan import SelectionCandidate, TestPlanError, load_testplan, resolve

    try:
        plan = load_testplan(raw_path)
        if not plan.tests:
            if config.getoption("--testence-empty-testplan") != "noop":
                raise TestPlanError(
                    "Allure test plan selected zero tests; pass "
                    "--testence-empty-testplan=noop for an intentional no-op"
                )
            deselected = list(items)
            items[:] = []
            config.stash[_TESTPLAN_NOOP_KEY] = True
            if deselected:
                config.hook.pytest_deselected(items=deselected)
            return
        needs_names = any(entry.selector is not None for entry in plan.tests)
        candidates: list[SelectionCandidate] = []
        for item in items:
            nodeid = _test_id(item)
            identity = item.stash[_IDENTITY_KEY]
            metadata = item.stash.get(_METADATA_KEY, None)
            candidates.append(
                SelectionCandidate(
                    nodeid=nodeid,
                    project_id=str(identity["project_id"]),
                    case_id=str(identity["case_id"]),
                    variant_id=str(identity["variant_id"]),
                    allure_id=metadata.allure_id if metadata is not None else None,
                    full_name=allure_compat.full_name(nodeid, getattr(item, "originalname", None))
                    if needs_names
                    else None,
                )
            )
        selection = resolve(
            plan, candidates, unresolved=config.getoption("--testence-testplan-unresolved")
        )
    except TestPlanError as exc:
        raise pytest.UsageError(str(exc)) from exc
    for message in plan.warnings:
        warnings.warn(pytest.PytestWarning(message), stacklevel=1)
    if selection.unresolved:
        _report_unresolved(config, selection.unresolved)
    selected_indices = selection.selected
    selected = [item for index, item in enumerate(items) if index in selected_indices]
    deselected = [item for index, item in enumerate(items) if index not in selected_indices]
    items[:] = selected
    if deselected:
        config.hook.pytest_deselected(items=deselected)


def _report_unresolved(config: pytest.Config, entries: tuple[Any, ...]) -> None:
    """A stale plan entry is visible in the terminal, the ledger, exports and CI."""
    described = [entry.describe() for entry in entries]
    shown = "; ".join(
        ", ".join(f"{key}={value}" for key, value in item.items()) for item in described[:10]
    )
    more = f" and {len(described) - 10} more" if len(described) > 10 else ""
    warnings.warn(
        pytest.PytestWarning(
            f"{len(described)} Allure test plan entr{'y' if len(described) == 1 else 'ies'} "
            f"matched no collected test and did not run: {shown}{more}"
        ),
        stacklevel=1,
    )
    state = config.stash.get(_LIFECYCLE_KEY, None)
    if state is not None and not state.closed:
        state.writer.emit(
            "testplan.unresolved",
            count=len(described),
            policy=config.getoption("--testence-testplan-unresolved"),
            entries=described,
        )


def _code_digest(path: Any) -> str:
    try:
        return hashlib.sha256(Path(str(path)).read_bytes()).hexdigest()
    except OSError:
        return ""


def _code_hash(path: Any) -> str:
    """Short digest of the file a test is defined in.

    Scopes flakiness to one version of the test: a case that goes fail -> pass while
    being authored has changed code, and calling that a flake made the suite's own
    metric read 44.4 % where nothing had ever flapped.
    """
    return _code_digest(path)[:12]


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[Any]):
    if call.when == "call" or call.when == "teardown" or call.excinfo is not None:
        _stop_watch(item)
    # Before the report renders the failure: it should start at the test, not under
    # a screen of Testence and Playwright frames whose message the step repeats.
    hidden = 0
    if call.excinfo is not None and not _full_trace(item.config):
        hidden = shorten(call.excinfo)
    outcome = yield
    report = outcome.get_result()
    _apply_expiry(item, report, call)
    if hidden and report.failed and hasattr(report.longrepr, "addsection"):
        from testence.dsl.steps import StepFailed

        message = f"{hidden} {FULL_TRACE_HINT}"
        exc = call.excinfo.value if call.excinfo is not None else None
        if isinstance(exc, StepFailed) and type(exc.earlier_step) is int:
            message = (
                f"Earlier failed step: s{exc.earlier_step} (see step.end in run.jsonl)\n" + message
            )
        report.longrepr.addsection("testence", message)
    item.stash.setdefault(_REPORTS_KEY, {})[report.when] = report  # type: ignore[misc]
    state = item.config.stash.get(_LIFECYCLE_KEY, None)
    if state is None or state.closed:
        return
    payload: dict[str, Any] = {
        "nodeid": _test_id(item),
        "display_name": item.name,
        "phase": report.when,
        "status": report.outcome,
        "duration_ms": round(float(report.duration) * 1000, 1),
    }
    wasxfail = getattr(report, "wasxfail", None)
    if wasxfail:
        payload["xfail_reason"] = str(wasxfail)
        payload["xfail"] = bool(report.skipped)
        payload["xpass"] = bool(report.passed or report.failed)
    if report.failed or report.skipped:
        payload["error"] = _report_error(report, state.writer)
    if report.failed and not item.stash.get(_ERROR_KEY, None):
        item.stash[_ERROR_KEY] = {
            "error_kind": _error_kind(call.excinfo.value if call.excinfo else None),
            "error_trace": _report_trace(report, state.writer),
        }
    if report.when == "call" and report.passed:
        _final_screenshot(item, state)
    state.writer.emit("test.phase", test=_test_id(item), **payload)
    if report.when == "call":
        _record_net(item, state)
    if report.failed:
        engine = item.stash.get(_ENGINE_KEY, None)
        if engine is not None:
            # The report exists before fixture teardown. Mark it here so a session
            # engine knows to preserve the browser even when this is the last test.
            engine._testence_state["any_failed"] = True  # type: ignore[attr-defined]
        if report.when != "teardown" and not item.stash.get(_PACK_ATTEMPTED_KEY, False):
            item.stash[_PACK_ATTEMPTED_KEY] = True
            pack = _failure_pack(item, state, _test_id(item), _report_error(report, state.writer))
            if pack:
                item.stash[_PACK_KEY] = pack


def _record_net(item: pytest.Item, state: _LifecycleState) -> None:
    """One ``net`` event with the test's API traffic, for ``testence oracle suggest``.

    Best effort: a digest must never cost the test its result, and a test without a
    browser has nothing to record.
    """
    engine = item.stash.get(_ENGINE_KEY, None)
    if engine is None:
        return
    try:
        bodies = bool(getattr(engine, "capture_network_bodies", False))
        digest = net_digest(engine.network_log(), bodies=bodies)
        if network_incomplete(engine, 0):
            if digest is None:
                digest = {"reads": [], "mutations": [], "bodies": bodies}
            digest["capture_incomplete"] = True
        if digest is not None:
            state.writer.emit("net", test=_test_id(item), **digest)
    except Exception:  # noqa: BLE001 - see above
        return


_REPORTS_KEY = pytest.StashKey[dict]()
_ERROR_KEY = pytest.StashKey[dict[str, Any]]()
_FINAL_SCREENSHOT_KEY = pytest.StashKey[str]()
_PLAN_SCENARIO_KEY = pytest.StashKey[dict[str, Any]]()


@dataclass
class _LifecycleState:
    settings: Settings
    writer: EvidenceWriter
    started_at: float
    started: dict[str, float]
    items: dict[str, pytest.Item]
    finished: set[str]
    counts: dict[str, int]
    attempts: dict[tuple[str, str, str], int]
    deselected: int = 0
    collection_errors: int = 0
    closed: bool = False
    #: Tests this process collected and will run; None for an xdist worker (it
    #: collects the whole suite and runs a share) or a controller (it collects none).
    selected: int | None = None
    #: Attempts recorded as reruns; they are not counted among the outcomes.
    reruns: int = 0
    #: ``target_info`` of the settings and what its first read answered.
    target_spec: Any = None
    target_start: dict[str, Any] | None = None
    profiler: Profiler | None = None
    fixture_timings: FixtureTimings | None = None
    parked_queues: list[ParkedQueue] | None = None


_LIFECYCLE_KEY = pytest.StashKey[_LifecycleState]()
_RECORD_KEY = pytest.StashKey[bool]()
#: The run id this session put into the environment itself, if it did.
_OWN_RUN_ID_KEY = pytest.StashKey[str]()
_SETTINGS_ERROR_KEY = pytest.StashKey[str]()
_ACTIONS_KEY = pytest.StashKey[Actions]()
_ENGINE_KEY = pytest.StashKey[Engine]()
#: The test pytest runs after this one in this process (None for the last).
_NEXT_ITEM_KEY = pytest.StashKey[Any]()
#: page_reuse: module — the page kept for the next test: {"key", "engine", "auth"}.
_KEPT_PAGE_KEY = pytest.StashKey[dict[str, Any]]()
_FINGERPRINTS_KEY = pytest.StashKey[FingerprintStore]()
_PACK_KEY = pytest.StashKey[str]()
_PACK_ATTEMPTED_KEY = pytest.StashKey[bool]()
_CAPTURE_KEY = pytest.StashKey[dict[str, Any]]()
#: Earlier attempts of this test that were repeated (``--testence-reruns``).
_RETRIES_KEY = pytest.StashKey[int]()
#: Listens to ``allure.dynamic.*`` when the ``allure`` package is installed.
_ALLURE_DYNAMIC_KEY = pytest.StashKey[Any]()
_ACTIVE_STATE: _LifecycleState | None = None

#: Per-test wait budgets for the end-of-run summary (reset per pytest process).
_RUN_WAITS: list[dict[str, Any]] = []


def _settings_from_config(config: pytest.Config) -> Settings:
    return Settings.load(
        config.rootpath,
        profile=config.getoption("--testence-profile"),
        base_url=config.getoption("--testence-base-url"),
        auth=config.getoption("--testence-auth"),
        cdp_url=config.getoption("--testence-cdp"),
        browser_channel=config.getoption("--testence-browser-channel"),
        api_prefix=config.getoption("--testence-api-prefix"),
        runs_root=config.getoption("--testence-runs-root"),
        headed=False if config.getoption("--testence-headless") else None,
    )


_ALLURE_NAMINGS = ("allure-pytest", "nodeid")


def _allure_naming(settings: Settings) -> str:
    """``export.allure.naming``: allure-pytest identities (default) or 0.1.0a1 nodeids."""
    export = settings.extra.get("export") or {}
    allure = export.get("allure") if isinstance(export, dict) else None
    naming = (
        (allure or {}).get("naming", "allure-pytest")
        if isinstance(allure, dict)
        else "allure-pytest"
    )
    if naming not in _ALLURE_NAMINGS:
        raise pytest.UsageError("export.allure.naming must be one of " + ", ".join(_ALLURE_NAMINGS))
    return str(naming)


def _allure_parameters(settings: Settings) -> str:
    """``export.allure.parameters``: redacted display values (default) or digests only."""
    export = settings.extra.get("export") or {}
    allure = export.get("allure") if isinstance(export, dict) else None
    value = (allure or {}).get("parameters", "values") if isinstance(allure, dict) else "values"
    if value not in ("values", "digest"):
        raise pytest.UsageError("export.allure.parameters must be values or digest")
    return str(value)


def _xdist_worker(config: pytest.Config) -> str:
    """This session's xdist worker id; ``""`` for the controller or a plain run.

    Read from xdist's own worker input, not ``PYTEST_XDIST_WORKER``: a pytest started
    as a subprocess by a test inside an xdist worker inherits that variable without
    being a worker, and wrote a ``run-gw3.jsonl`` shard with no controller ledger —
    a run that no reader can finish.
    """
    workerinput = getattr(config, "workerinput", None)
    if isinstance(workerinput, dict):
        return str(workerinput.get("workerid") or "")
    return ""


def _new_lifecycle(config: pytest.Config) -> _LifecycleState:
    try:
        settings = _settings_from_config(config)
    except (OSError, ValueError, SettingsError) as exc:
        # A usage error is one line naming the setting; an exception escaping a
        # session hook is an INTERNALERROR traceback that reads like a crash.
        raise pytest.UsageError(f"invalid Testence settings: {exc}") from exc
    _browser_reuse(config, settings)
    try:
        control = resolve_control(settings.extra, config.getoption("--testence-control"))
    except ControlError as exc:
        raise pytest.UsageError(f"invalid Testence control: {exc}") from exc
    page_reuse = _page_reuse(settings)  # a typo stops the session before any test runs
    _session_deadline(config, settings)
    from testence import target_info

    try:
        target_spec = target_info.parse_spec(settings.extra.get("target_info"))
    except ValueError as exc:
        raise pytest.UsageError(f"invalid Testence settings: {exc}") from exc
    try:
        redaction_policy = settings.redaction_policy()
        redact_values = settings.redaction_values()
        durability = str(settings.evidence_config().get("durability", "test"))
    except ValueError as exc:
        raise pytest.UsageError(f"invalid Testence evidence settings: {exc}") from exc
    writer = EvidenceWriter(
        settings.runs_root,
        worker=_xdist_worker(config),
        project_id=settings.project_id,
        redact_values=redact_values,
        redaction_policy=redaction_policy,
        deferred=not config.stash.get(_RECORD_KEY, True),
        durability=durability,
    )
    stream_dir = config.getoption("--testence-allure-results")
    if stream_dir:
        from testence.export.stream import AllureStream

        writer.add_listener(AllureStream(Path(stream_dir), writer.run_dir).consume)
    run_fields: dict[str, Any] = {"control": control.to_json()} if control else {}
    # xdist resets the local option on workers. Keep the controller's choice
    # independently of the worker inventories, including on an empty shard.
    dist = (getattr(config, "workerinput", None) or {}).get("testence_dist") or getattr(
        config.option, "dist", "no"
    )
    if dist and dist != "no" and not config.option.collectonly:
        run_fields["xdist_dist"] = dist
    writer.emit(
        "run.start",
        testence=__version__,
        # Names only: export applies the same policy again to evidence written
        # before a rule existed (ADR-0024).
        redaction=redaction_policy.to_json(),
        allure_naming=_allure_naming(settings),
        allure_parameters=_allure_parameters(settings),
        **run_fields,
        fingerprint={
            "os": host.os_name(),
            "python": platform.python_version(),
            "kernels": kernels.active_backend(),
            "worker": writer.worker or "(single)",
            "browser_reuse": _browser_reuse(config, settings),
            "page_reuse": page_reuse,
            **settings.describe(),
        },
    )
    target_start: dict[str, Any] | None = None
    # Read once for the run: by the controller of an xdist run or the only process,
    # never by a worker, and not for a collection that runs nothing.
    if target_spec is not None and not writer.worker and not config.option.collectonly:
        target_start = target_info.read(target_spec, settings)
        writer.emit("target.info", phase="start", **target_start)
    writer.emit("collection.start")
    return _LifecycleState(
        settings=settings,
        writer=writer,
        started_at=time.perf_counter(),
        started={},
        items={},
        finished=set(),
        counts={
            status: 0 for status in ("passed", "failed", "broken", "skipped", "aborted", "not_run")
        },
        attempts={},
        target_spec=target_spec if target_start is not None else None,
        target_start=target_start,
    )


def pytest_sessionstart(session: pytest.Session | None) -> None:
    """Start evidence before collection; warm pytest sessions remain isolated."""
    global _ACTIVE_STATE
    _RUN_WAITS.clear()
    # Kept as a harmless seam for embedders that only reset the warm-run summary.
    if session is None:
        return
    try:
        state = _new_lifecycle(session.config)
    except pytest.UsageError as exc:
        if session.config.stash.get(_RECORD_KEY, True):
            raise
        # Not a Testence session yet: a broken testence.json must not stop a suite
        # that never uses Testence. Collection raises it once a test does.
        session.config.stash[_SETTINGS_ERROR_KEY] = str(exc)
        return
    session.config.stash[_LIFECYCLE_KEY] = state
    if session.config.getoption("--testence-fixture-timing", default=False):
        from .fixture_profile import FixtureTimings

        state.fixture_timings = FixtureTimings()
        session.config.pluginmanager.register(state.fixture_timings, "testence-fixture-timing")
    _ACTIVE_STATE = state


def pytest_collectreport(report: pytest.CollectReport) -> None:
    state = _ACTIVE_STATE
    if state is None or state.closed:
        return
    if report.failed:
        state.collection_errors += 1
        state.writer.emit(
            "collection.error",
            nodeid=report.nodeid,
            error=_report_error(report, state.writer),
        )
    elif report.skipped:
        state.writer.emit(
            "collection.skip",
            nodeid=report.nodeid,
            reason=_report_error(report, state.writer),
        )


def pytest_deselected(items: list[pytest.Item]) -> None:
    state = _ACTIVE_STATE
    if state is None or state.closed or not items:
        return
    state.deselected += len(items)
    state.writer.emit(
        "collection.deselected",
        count=len(items),
        nodeids=[_test_id(item) for item in items],
    )


@pytest.hookimpl(tryfirst=True, specname="pytest_collection_finish")
def pytest_debug_worker_collection_finish(session: pytest.Session) -> None:
    worker = getattr(session.config, "workerinput", {})
    if path := worker.get("testence_debug_receipt"):
        from testence.debug_worker import record_worker_selection

        record_worker_selection(session, path)


def _static_identity(item: pytest.Item, project_id: str, nodeid: str) -> dict[str, Any]:
    identity = item.stash.get(_IDENTITY_KEY, None)
    if identity is not None:
        return identity
    return {
        "project_id": project_id,
        "case_id": source_case_id(nodeid),
        "variant_id": variant_id({}, nodeid=nodeid)[0],
        "parameters": {},
    }


def pytest_collection_finish(session: pytest.Session) -> None:
    global _ACTIVE_STATE
    uses_testence = any(_uses_testence(item) for item in session.items)
    settings_error = session.config.stash.get(_SETTINGS_ERROR_KEY, "")
    if settings_error and uses_testence:
        raise pytest.UsageError(settings_error)
    state = session.config.stash.get(_LIFECYCLE_KEY, None)
    if state is None or state.closed:
        return
    if not state.writer.active:
        if not uses_testence:
            # Nothing here uses Testence: record nothing and leave no files behind.
            state.closed = True
            state.writer.close()
            if _ACTIVE_STATE is state:
                _ACTIVE_STATE = None
            return
        state.writer.activate()
    worker = getattr(session.config, "workerinput", {})
    if (
        worker.get("workerid") == "gw0"
        and worker.get("workercount", 0) > 1
        and worker.get("testence_dist") != "loadgroup"
        and any(item.get_closest_marker("xdist_group") is not None for item in session.items)
    ):
        warnings.warn(
            pytest.PytestWarning(
                f"xdist_group is ignored by --dist {worker.get('testence_dist')}. "
                "Use --dist loadgroup to keep each group on one worker."
            ),
            stacklevel=1,
        )
    if not state.writer.worker and not getattr(session.config.option, "numprocesses", None):
        from testence.profiling import Profiler

        state.profiler = Profiler(limit=3)
        state.writer.observe_timings(state.profiler.feed)
    cases: list[dict[str, Any]] = []
    for item in session.items:
        nodeid = _test_id(item)
        identity = dict(_static_identity(item, state.settings.project_id, nodeid))
        identity.update(nodeid=nodeid, display_name=item.name)
        contract = item.stash.get(_CONTRACT_KEY, None)
        if contract is not None:
            identity.update(contract.ledger_context())
        metadata = item.stash.get(_METADATA_KEY, None)
        if metadata is not None and metadata.allure_id:
            identity["allure_id"] = metadata.allure_id
        cases.append(identity)
    distribution: dict[str, Any] = {}
    if worker.get("testence_dist"):
        distribution = {
            "xdist_dist": worker["testence_dist"],
            "xdist_workers": worker.get("workercount"),
        }
        if worker.get("testence_each_replacement"):
            distribution["each_replacement"] = True
    state.writer.emit(
        "collection.end",
        **distribution,
        selected=len(session.items),
        deselected=state.deselected,
        errors=state.collection_errors,
        nodeids=[case["nodeid"] for case in cases],
        cases=cases,
    )
    if not state.writer.worker:
        state.selected = len(session.items)


def _full_trace(config: pytest.Config) -> bool:
    return bool(config.getoption("--testence-full-trace") or config.getoption("fulltrace", False))


def _as_bool(value: str) -> bool:
    return value.strip().lower() in ("1", "true", "yes", "on")


def _test_id(item: pytest.Item) -> str:
    """The item's node ID without pytest-xdist's ``@<group>`` suffix.

    The full node ID is the collision-free source identity until schema /2 introduces
    an explicit logical case_id; display names stay separate for reports. Under
    ``--dist loadgroup`` xdist appends ``@`` and the installed version's group
    key to the node ID so its scheduler can keep a group on
    one worker. That suffix names a scheduling choice, not the test: taken into the
    ledger it gave two variants of one test two case IDs, both different from the
    serial run. The suffix is rebuilt from the item's own markers and removed only
    when the node ID ends with it, so a parameter value containing ``@`` stays.
    Lifecycle bookkeeping keeps ``item.nodeid``: pytest reports that one to hooks.
    """
    nodeid = item.nodeid
    group = xdist_group_key(item)
    if group is not None:
        return nodeid.removesuffix("@" + group)
    return nodeid


def _report_error(
    report: pytest.TestReport | pytest.CollectReport, writer: EvidenceWriter | None = None
) -> str:
    """The failure's message; with a ``writer``, masked before it is clipped."""
    crash = getattr(getattr(report, "longrepr", None), "reprcrash", None)
    message = getattr(crash, "message", None)
    if message:
        return str(message)
    longreprtext = getattr(report, "longreprtext", None)
    if longreprtext:
        return _tail(str(longreprtext), 4000, writer)
    return _tail(str(getattr(report, "longrepr", "")), 4000, writer)


def _tail(text: str, size: int, writer: EvidenceWriter | None) -> str:
    """The last ``size`` characters of ``text``, after the run's secrets are masked.

    Cutting first could split a secret: the fragment that stayed matched no known form
    and reached the ledger.
    """
    return (writer.mask_text(text) if writer is not None else text)[-size:]


_FAILURE_PRIORITY = {"oracle": 0, "assertion": 1, "infrastructure": 2, "test_code": 3}


def _error_kind(exc: BaseException | None) -> str:
    """Why a phase failed, as Allure separates ``failed`` from ``broken``.

    ``assertion`` and ``oracle`` are the product disagreeing with the test; anything
    else is the environment (``infrastructure``) or the test's own code. A DSL step
    failure is classified by what it wraps.
    """
    from testence.dsl.steps import StepFailed

    # Keep a flat exception or a simple step on the common path.
    if isinstance(exc, StepFailed) and not isinstance(exc.cause, (StepFailed, BaseExceptionGroup)):
        exc = exc.cause
    if not isinstance(exc, (StepFailed, BaseExceptionGroup)):
        return _leaf_error_kind(exc)

    # A broken read or test bug must remain visible even if other checks
    # proved a mismatch. A group can be shared by multiple branches. Only
    # a reference to an active ancestor is a cycle in a mutable step cause.
    pending: list[tuple[BaseException, bool]] = [(exc, False)]
    active: set[int] = set()
    done: set[int] = set()
    result = "oracle"
    while pending:
        error, closing = pending.pop()
        key = id(error)
        if closing:
            active.remove(key)
            done.add(key)
            continue
        if key in done:
            continue
        if key in active:
            return "test_code"
        if isinstance(error, (StepFailed, BaseExceptionGroup)):
            active.add(key)
            pending.append((error, True))
            if isinstance(error, StepFailed):
                pending.append((error.cause, False))
            else:
                pending.extend((child, False) for child in error.exceptions)
        else:
            kind = _leaf_error_kind(error)
            if kind == "test_code":
                return kind
            if _FAILURE_PRIORITY[kind] > _FAILURE_PRIORITY[result]:
                result = kind
    return result


def _leaf_error_kind(exc: BaseException | None) -> str:
    from testence.oracle import OracleFailed, OracleInconclusive

    if exc is None:
        return "test_code"
    if isinstance(exc, OracleFailed):
        return "oracle"
    if isinstance(exc, OracleInconclusive):
        # The authoritative source gave no usable answer: nothing was disproved.
        return "infrastructure"
    if isinstance(exc, AssertionError) or isinstance(exc, pytest.fail.Exception):
        return "assertion"
    module = type(exc).__module__ or ""
    if module.startswith("playwright") or isinstance(exc, (TimeoutError, ConnectionError)):
        return "infrastructure"
    return "test_code"


def _report_trace(report: pytest.TestReport, writer: EvidenceWriter | None = None) -> str:
    text = getattr(report, "longreprtext", None) or str(getattr(report, "longrepr", "") or "")
    return _tail(str(text), 8000, writer)


def _final_screenshot(item: pytest.Item, state: _LifecycleState) -> None:
    """``evidence.screenshots: always``: the passing page, taken while fixtures live."""
    if _screenshot_policy(state.settings) != "always":
        return
    engine = item.stash.get(_ENGINE_KEY, None)
    if engine is None or not getattr(engine, "capture_screenshots", False):
        return
    target = state.writer.test_dir(_test_id(item)) / "final.png"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        engine.screenshot(str(target))
    except Exception as exc:  # noqa: BLE001 - evidence must never change the result
        state.writer.emit(
            "note",
            test=_test_id(item),
            text="final screenshot failed",
            error=f"{type(exc).__name__}: {exc}",
        )
        return
    item.stash[_FINAL_SCREENSHOT_KEY] = target.relative_to(state.writer.run_dir).as_posix()


def _screenshot_policy(settings: Settings) -> str:
    return str(settings.evidence_config().get("screenshots", "on-failure"))


def _allure_dynamic(item: pytest.Item) -> Any:
    """The session's ``allure.dynamic.*`` listener, if the allure package is installed."""
    config = getattr(item, "config", None)
    return config.stash.get(_ALLURE_DYNAMIC_KEY, None) if config is not None else None


def _wait_sites(item: pytest.Item, digest: str) -> dict[str, Any]:
    """Best-effort source hints, never dynamic measurements or verdicts."""
    try:
        from testence.wait_sites import test_sites

        name = getattr(item, "originalname", None) or item.name.split("[", 1)[0]
        line = item.location[1]
        if line is None:
            return {}
        sites = test_sites(item.path, digest, name, line + 1)
        return {"wait_sites": sites} if sites else {}
    except Exception:
        return {}


def _start_test(item: pytest.Item, state: _LifecycleState) -> None:
    if item.nodeid in state.started and item.nodeid not in state.finished:
        return
    state.finished.discard(item.nodeid)
    item.stash[_REPORTS_KEY] = {}
    item.stash[_PACK_ATTEMPTED_KEY] = False
    item.stash[_PACK_KEY] = ""
    item.stash[_CAPTURE_KEY] = {"status": "not_requested"}
    item.stash[_ERROR_KEY] = {}
    item.stash[_FINAL_SCREENSHOT_KEY] = ""
    dynamic = _allure_dynamic(item)
    if dynamic is not None:
        dynamic.begin()
    test_id = _test_id(item)
    contract = item.stash.get(_CONTRACT_KEY, None)
    static_identity = _static_identity(item, state.settings.project_id, test_id)
    attempt_key = (
        str(static_identity["project_id"]),
        str(static_identity["case_id"]),
        str(static_identity["variant_id"]),
    )
    attempt_number = state.attempts.get(attempt_key, 0) + 1
    state.attempts[attempt_key] = attempt_number
    attempt_id = f"attempt-{state.writer.worker or 'controller'}-{attempt_number}"
    raw_parameters = static_identity.get("parameters")
    parameters = (
        {str(key): str(value) for key, value in raw_parameters.items()}
        if isinstance(raw_parameters, dict)
        else {}
    )
    identity = TestIdentity(
        project_id=attempt_key[0],
        case_id=attempt_key[1],
        variant_id=attempt_key[2],
        attempt_id=attempt_id,
        run_id=state.writer.run_id,
        proof_id=proof_id(state.writer.run_id, attempt_key[1], attempt_key[2], attempt_id),
        parameters=parameters,
    )
    context = contract.ledger_context() if contract is not None else {}
    item.stash[_PLAN_SCENARIO_KEY] = (
        {
            "title": context["scenario_title"],
            "claims": context["claim_statements"],
            "plan": context["plan"]["path"],
        }
        if contract is not None
        else {}
    )
    metadata = item.stash.get(_METADATA_KEY, None) or _TestMetadata()
    if metadata.allure_id:
        context["allure_id"] = metadata.allure_id
    node_path = getattr(item, "path", "")
    test_digest_value = _code_digest(node_path)
    test_digest = f"sha256:{test_digest_value}" if test_digest_value else "unknown"
    bound_identity = identity.as_dict()
    for field in ("owner", "risk", "requirements", "issues", "allure_id"):
        if field in context:
            bound_identity[field] = context[field]
    state.writer.bind_test(
        test_id,
        pytest_nodeid=item.nodeid,
        identity=bound_identity,
        plan=context.get("plan"),
        claims=context.get("claims", ()),
        assertions=context.get("assertions", ()),
        plan_digest=context.get("plan_digest", "unknown"),
        test_digest=test_digest,
        policy_digest=context.get("policy_digest", POLICY_DIGEST),
    )
    state.started[item.nodeid] = time.perf_counter()
    state.items[item.nodeid] = item
    state.writer.emit(
        "test.start",
        test=test_id,
        display_name=item.name,
        file=str(node_path),
        code=test_digest_value[:12],
        **_wait_sites(item, test_digest_value),
        nodeid=_test_id(item),
        markers=sorted({mark.name for mark in item.iter_markers()}),
        allure=_allure_record(item, metadata),
        **({"tms": {system: list(ids) for system, ids in metadata.tms}} if metadata.tms else {}),
    )


def _allure_record(item: pytest.Item, metadata: _TestMetadata) -> dict[str, Any]:
    """allure-pytest-compatible identity plus the metadata the test declares.

    Best effort: a report field must never cost the test its lifecycle record.
    """
    try:
        document = allure_compat.record(item, _test_id(item))
    except Exception:  # noqa: BLE001 - foreign item types and unusual marks
        return {}
    overrides = metadata.allure_overrides()
    document["labels"] = [*document["labels"], *overrides.pop("labels", [])]
    document["links"] = [*document["links"], *overrides.pop("links", [])]
    document.update(overrides)
    scenario = item.stash.get(_PLAN_SCENARIO_KEY, None)
    if scenario:
        document["plan_scenario"] = scenario
    return document


def _failed(report: pytest.TestReport) -> bool:
    """A failed phase, including one relabelled ``rerun`` because it is repeated."""
    return bool(report.failed) or report.outcome == "rerun"


def _execution_outcome(reports: dict[str, pytest.TestReport]) -> tuple[str, str]:
    for phase in ("setup", "teardown"):
        report = reports.get(phase)
        if report is not None and _failed(report):
            return "broken", phase

    call = reports.get("call")
    if call is not None and _failed(call):
        return "failed", "call"

    for phase in ("setup", "call", "teardown"):
        report = reports.get(phase)
        if report is not None and report.skipped:
            return "skipped", phase

    if call is not None and call.passed and "teardown" in reports:
        return "passed", "call"
    return "aborted", next(
        (phase for phase in ("setup", "call", "teardown") if phase not in reports),
        "unknown",
    )


def _failure_pack(
    item: pytest.Item,
    state: _LifecycleState,
    test_id: str,
    error: str,
) -> str | None:
    engine = item.stash.get(_ENGINE_KEY, None)
    actions = item.stash.get(_ACTIONS_KEY, None)
    fingerprints = item.stash.get(_FINGERPRINTS_KEY, None)
    # A test that only used ``testence_api`` has a browser (its login) but no ``ex``:
    # it still gets a pack, whose history holds the calls it made. Healing needs ``ex``.
    if engine is None:
        item.stash[_CAPTURE_KEY] = {"status": "no_engine"}
        return None
    engine._testence_state["any_failed"] = True  # type: ignore[attr-defined]
    started = time.perf_counter()
    status = "failed"
    diagnostics: dict[str, Any] = {}
    try:
        heal = None
        failure = actions.last_failure if actions is not None else None
        if failure is not None and failure.target is not None and fingerprints is not None:
            known = fingerprints.get(test_id, failure.intent)
            heal = propose(engine, failure.intent, failure.target, known, diagnostics=diagnostics)
        pack_dir = assemble_pack(
            engine,
            state.writer,
            test_id,
            error=error,
            oracle_diff=state.writer.last_oracle_diff(test_id),
            heal=heal,
            diagnostics=diagnostics,
        )
        path = str(pack_dir.relative_to(state.writer.run_dir))
        status = "saved"
        return path
    except Exception as exc:  # Evidence collection must never replace the pytest result.
        state.writer.emit(
            "note",
            test=test_id,
            text="failure pack capture failed",
            error=f"{type(exc).__name__}: {exc}",
        )
        return None
    finally:
        item.stash[_CAPTURE_KEY] = {
            "status": status,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            **diagnostics,
        }


def _finalize_test(item: pytest.Item, state: _LifecycleState) -> None:
    if item.nodeid in state.finished or item.nodeid not in state.started:
        return
    test_id = _test_id(item)
    reports = item.stash.get(_REPORTS_KEY, {})
    status, phase = _execution_outcome(reports)
    errors = [_report_error(report, state.writer) for report in reports.values() if _failed(report)]
    # The failed phase of an attempt that is repeated is relabelled ``rerun``.
    rerun = any(report.outcome == "rerun" for report in reports.values())
    retries = int(item.stash.get(_RETRIES_KEY, 0))
    error = errors[0] if errors else ""
    pack = item.stash.get(_PACK_KEY, None)
    if status in ("failed", "broken") and not item.stash.get(_PACK_ATTEMPTED_KEY, False):
        item.stash[_PACK_ATTEMPTED_KEY] = True
        pack = _failure_pack(item, state, test_id, error)
    duration_ms = round((time.perf_counter() - state.started[item.nodeid]) * 1000, 1)
    xfail_reason = next(
        (str(report.wasxfail) for report in reports.values() if getattr(report, "wasxfail", None)),
        None,
    )
    xfail_marker = item.get_closest_marker("xfail")
    strict_xpass = bool(
        xfail_marker is not None
        and reports.get("call") is not None
        and reports["call"].failed
        and "XPASS(strict)" in _report_error(reports["call"])
    )
    if xfail_reason is None and xfail_marker is not None:
        marker_reason = xfail_marker.kwargs.get("reason")
        xfail_reason = str(marker_reason) if marker_reason else "xfail"
    payload: dict[str, Any] = {
        "nodeid": _test_id(item),
        "display_name": item.name,
        "status": status,
        "phase": phase,
        "duration_ms": duration_ms,
        "failure_capture": item.stash[_CAPTURE_KEY],
    }
    if error:
        payload["error"] = error
        error_details: dict[str, Any] = item.stash.get(_ERROR_KEY, {})
        payload.update(error_details)
    if pack:
        payload["pack"] = pack
    if item.stash.get(_FINAL_SCREENSHOT_KEY, ""):
        payload["screenshot"] = item.stash[_FINAL_SCREENSHOT_KEY]
    engine = item.stash.get(_ENGINE_KEY, None)
    recordings = getattr(engine, "_testence_state", {}).get("recordings") if engine else None
    if recordings:
        # Run-relative paths of the trace and video files; stored raw (redaction: none).
        payload["recordings"] = recordings
    if rerun:
        payload["rerun"] = True
    elif retries:
        payload["retries"] = retries
        if status == "passed":
            payload["flaky"] = True
    dynamic = _allure_dynamic(item)
    heard = dynamic.take() if dynamic is not None else {}
    for attached in heard.pop("attachments", []):
        try:
            state.writer.attach(test_id, attached["name"], attached["body"], attached["media_type"])
        except Exception as exc:  # noqa: BLE001 - an attachment never costs a test its result
            state.writer.emit(
                "note",
                test=test_id,
                text="allure.attach could not be kept",
                error=f"{type(exc).__name__}: {exc}",
            )
    if heard:
        # allure.dynamic.* calls of this attempt; the export lays them over test.start.
        payload["allure_dynamic"] = heard
    if xfail_reason:
        payload["xfail_reason"] = xfail_reason
        payload["xfail"] = any(
            report.skipped and getattr(report, "wasxfail", None) for report in reports.values()
        )
        payload["xpass"] = strict_xpass or any(
            (report.passed or report.failed) and getattr(report, "wasxfail", None)
            for report in reports.values()
        )
    state.writer.emit("test.end", test=test_id, **payload)
    if rerun:
        state.reruns += 1
    else:
        state.counts[status] += 1
    state.finished.add(item.nodeid)
    state.writer.unbind_test(test_id)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_protocol(item: pytest.Item, nextitem: pytest.Item | None):
    state = item.config.stash.get(_LIFECYCLE_KEY, None)
    if state is None or state.closed:
        yield
        return
    item.stash[_RETRIES_KEY] = 0
    item.stash[_NEXT_ITEM_KEY] = nextitem
    _start_test(item, state)
    try:
        yield
    finally:
        _finalize_test(item, state)


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_logstart(nodeid: str, location: tuple[str, int | None, str]) -> None:
    """Start a new attempt when a failed test is repeated.

    ``--testence-reruns`` (``testence.reruns``) runs every attempt inside one
    ``pytest_runtest_protocol`` and calls this before each, as pytest-rerunfailures
    does. An attempt whose teardown already reported is over: it is
    recorded as a rerun with its own evidence, and the next one gets a new attempt
    id, so a pass after a repeat is never recorded as the same attempt as the failure.
    """
    state = _ACTIVE_STATE
    if state is None or state.closed:
        return
    item = state.items.get(nodeid)
    if item is None or nodeid in state.finished:
        return
    if "teardown" not in item.stash.get(_REPORTS_KEY, {}):
        return
    retries = int(item.stash.get(_RETRIES_KEY, 0))
    _finalize_test(item, state)
    item.stash[_RETRIES_KEY] = retries + 1
    _start_test(item, state)


@pytest.hookimpl(optionalhook=True, trylast=True)
def pytest_handlecrashitem(crashitem: str, report: pytest.TestReport, sched: Any) -> None:
    """Observe the scheduler after removal. Never reschedule a test or edit its report."""
    state = _ACTIVE_STATE
    if state is None or state.closed or state.writer.worker:
        return
    from testence._xdist_handoff import ParkedQueue

    queue = ParkedQueue.capture(sched, getattr(report, "node", None), crashitem)
    if queue is not None:
        if state.parked_queues is None:
            state.parked_queues = []
        state.parked_queues.append(queue)


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any, error: object | None) -> None:
    state = _ACTIVE_STATE
    if state is None or state.closed:
        return
    if state.parked_queues:
        replacement = getattr(getattr(node, "gateway", None), "id", None)
        for index, queue in enumerate(state.parked_queues):
            if queue.transferred_to(node):
                state.parked_queues.pop(index)
                if isinstance(replacement, str) and replacement and replacement != queue.source:
                    state.writer.emit(
                        "worker.handoff",
                        crashed_worker=queue.source,
                        replacement_worker=replacement,
                        first_index=queue.first,
                        selected=queue.selected,
                    )
                break
    if error is None:
        return
    # A recording session's controller ledger is already on disk and keeps the
    # crash. Otherwise the run is recorded at close only if a worker wrote a shard:
    # a crash alone does not make a suite that never used Testence write files.
    state.writer.emit(
        "worker.crash",
        crashed_worker=getattr(getattr(node, "gateway", None), "id", "unknown"),
        error=str(error),
    )


def _run_status(exitstatus: int | pytest.ExitCode) -> str:
    value = int(exitstatus)
    return {
        int(pytest.ExitCode.OK): "passed",
        int(pytest.ExitCode.TESTS_FAILED): "failed",
        int(pytest.ExitCode.INTERRUPTED): "interrupted",
        int(pytest.ExitCode.INTERNAL_ERROR): "internal_error",
        int(pytest.ExitCode.USAGE_ERROR): "usage_error",
        int(pytest.ExitCode.NO_TESTS_COLLECTED): "no_tests",
    }.get(value, "unknown")


def _close_lifecycle(state: _LifecycleState, exitstatus: int | pytest.ExitCode) -> None:
    if state.closed:
        return
    for item in state.items.values():
        _finalize_test(item, state)
    writer = state.writer
    if not writer.active and not writer.worker and any(writer.run_dir.glob("run-*.jsonl")):
        # An xdist controller collects nothing itself, so it learns that the run is
        # a Testence run only from the shards its workers wrote.
        writer.activate()
    if state.selected is not None:
        # A case that never reached its protocol (-x, --maxfail, an interrupt) has
        # no test.end, so the summary must count it here to add up.
        state.counts["not_run"] = max(0, state.selected - len(state.finished))
    if state.target_spec is not None:
        from testence import target_info

        end = target_info.read(state.target_spec, state.settings)
        moved = target_info.changed(state.target_start, end)
        state.writer.emit("target.info", phase="end", changed=moved, **end)
    extra: dict[str, Any] = {}
    if state.fixture_timings is not None:
        extra["fixture_timing"] = state.fixture_timings.snapshot()
    state.writer.emit(
        "run.end",
        **extra,
        duration_ms=round((time.perf_counter() - state.started_at) * 1000, 1),
        exit_code=int(exitstatus),
        run_status=_run_status(exitstatus),
        collection_errors=state.collection_errors,
        deselected=state.deselected,
        passed=state.counts["passed"],
        failed=state.counts["failed"],
        broken=state.counts["broken"],
        skipped=state.counts["skipped"],
        aborted=state.counts["aborted"],
        not_run=state.counts["not_run"],
        reruns=state.reruns,
    )
    state.closed = True
    state.writer.close()


def pytest_sessionfinish(session: pytest.Session, exitstatus: int | pytest.ExitCode) -> None:
    kept = session.config.stash.get(_KEPT_PAGE_KEY, None)
    if kept is not None:
        # An interrupted run (-x, Ctrl+C) can end with a page kept for a next test.
        del session.config.stash[_KEPT_PAGE_KEY]
        with suppress(Exception):
            kept["engine"].stop()
    global _ACTIVE_STATE
    if session.config.stash.get(_TESTPLAN_NOOP_KEY, False) and int(exitstatus) == int(
        pytest.ExitCode.NO_TESTS_COLLECTED
    ):
        exitstatus = pytest.ExitCode.OK
        session.exitstatus = pytest.ExitCode.OK
    state = session.config.stash.get(_LIFECYCLE_KEY, None)
    if state is not None:
        _close_lifecycle(state, exitstatus)
    if _ACTIVE_STATE is state:
        _ACTIVE_STATE = None


def pytest_terminal_summary(terminalreporter: Any) -> None:
    """One table answering "where did the time go" — the wait ledger, aggregated."""
    from testence.timing_waits import WaitOutcomes, render_waits, wait_row

    waits = WaitOutcomes()
    config = getattr(terminalreporter, "config", None)
    state = config.stash.get(_LIFECYCLE_KEY, None) if config is not None else None
    if state is not None and state.writer.active and not state.writer.worker:
        try:
            from testence.profiling import render

            if state.profiler is not None and state.profiler.ended:
                profile = state.profiler.result()
            else:
                # xdist controller reads all worker shards after completion.
                from testence._terminal_profile import terminal_profile
                from testence.metrics import read_raw_run

                profile, lines = terminal_profile(
                    read_raw_run(state.writer.run_dir), include_waits=not _RUN_WAITS
                )
                for line in lines:
                    terminalreporter.write_line(line)
            for line in render(profile):
                terminalreporter.write_line(line)
        except Exception:
            terminalreporter.write_line("Testence profile unavailable. Check the run ledger.")
    if not _RUN_WAITS:
        return
    write = terminalreporter.write_line
    total_wall = sum(row["wall_ms"] for row in _RUN_WAITS)
    total_wait = sum(row["waited_ms"] for row in _RUN_WAITS)
    write("")
    write(
        f"testence wait budget: {total_wait / 1000:.1f}s waited of "
        f"{total_wall / 1000:.1f}s test wall-clock"
    )

    # By operation first: this is the line that names the thing to fix. Per-test
    # rows say which case is slow; this says why, across the whole suite.
    rollup: dict[str, dict[str, float]] = {}
    for row in _RUN_WAITS:
        waits.observe(row)
        for op, stats in (row.get("by_op") or {}).items():
            acc = rollup.setdefault(op, {"ms": 0.0, "n": 0})
            acc["ms"] += stats["ms"]
            acc["n"] += stats["n"]
    for line in render_waits(wait_row([waits], complete=True)):
        write(line)
    for op, stats in sorted(rollup.items(), key=lambda kv: -kv[1]["ms"])[:8]:
        share = (stats["ms"] / total_wait * 100) if total_wait else 0
        write(
            f"  {op:22s} {stats['ms'] / 1000:6.1f}s  x{int(stats['n']):<4d} "
            f"{share:4.0f}%  avg {stats['ms'] / max(stats['n'], 1):5.0f}ms"
        )

    for row in sorted(_RUN_WAITS, key=lambda r: -r["waited_ms"])[:10]:
        worst: dict[str, Any] = row["top"][0] if row["top"] else {"op": "-", "detail": "", "ms": 0}
        detail = str(worst.get("detail") or "")[:60]
        write(
            f"  {row['test']}: waited {row['waited_ms'] / 1000:.1f}s "
            f"of {row['wall_ms'] / 1000:.1f}s "
            f"(worst: {worst['op']} {detail} {worst['ms']:.0f}ms)"
        )


@pytest.fixture(scope="session")
def testence_settings(request: pytest.FixtureRequest) -> Settings:
    """Resolved configuration: settings file → .env → env → CLI flags."""
    state = request.config.stash.get(_LIFECYCLE_KEY, None)
    return state.settings if state is not None else _settings_from_config(request.config)


@pytest.fixture(scope="session")
def testence_writer(request: pytest.FixtureRequest) -> EvidenceWriter:
    state = request.config.stash.get(_LIFECYCLE_KEY, None)
    if state is None:
        raise RuntimeError("Testence lifecycle writer was not initialized")
    if state.closed and not state.writer.active:
        raise RuntimeError(
            "this session records no Testence run: no collected test declares a Testence "
            "fixture (ex, testence_*) or the testence marker. Request the fixture in the "
            "test signature instead of request.getfixturevalue(), or run through "
            "`testence run`"
        )
    return state.writer


@contextmanager
def _lifecycle_phase(writer: EvidenceWriter, test: str, phase: str) -> Iterator[None]:
    started = time.perf_counter()
    ok = False
    try:
        yield
        ok = True
    finally:
        writer.emit(
            "note",
            test=test,
            text="lifecycle timing",
            lifecycle_phase=phase,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
            ok=ok,
        )


def _browser_reuse(config: pytest.Config, settings: Settings) -> bool:
    configured = settings.extra.get("browser_reuse", False)
    if type(configured) is not bool:
        raise pytest.UsageError("extra.browser_reuse must be a boolean")
    enabled = configured or config.getoption("--testence-browser-reuse", default=False)
    if enabled and (
        settings.cdp_url
        or settings.execution_mode != "isolated"
        or settings.extra.get("user_data_dir")
        or os.environ.get("TESTENCE_WARM_ENGINE") == "1"
    ):
        raise pytest.UsageError(
            "browser reuse requires isolated mode without an attached/persistent/warm session"
        )
    return bool(enabled)


def _engine_phase_notes(
    writer: EvidenceWriter, test: str, engine: Engine, parent: str, *, start: int = 0
) -> None:
    for entry in getattr(engine, "wait_ledger", lambda: [])()[start:]:
        if entry.get("op") in {
            "driver.start",
            "browser.connect",
            "browser.launch",
            "browser.persistent_launch",
            "context.create",
            "context.configure",
            "trace.start",
            "trace.stop",
            "motion.script",
            "page.create",
            "page.emulation",
            "page.observers",
            "context.close",
            "browser.process_close",
            "driver.stop",
        }:
            writer.emit(
                "note",
                test=test,
                text="engine lifecycle timing",
                lifecycle_phase=entry["op"],
                duration_ms=entry["ms"],
                nested_in=entry.get("nested_in", parent),
                ok=entry["ok"],
            )
        elif entry.get("op") == "close.deadline_exceeded":
            writer.emit(
                "note",
                test=test,
                text="engine close deadline exceeded; its browser and driver were killed",
                lifecycle_phase=entry["op"],
                step=entry.get("detail", ""),
                duration_ms=entry["ms"],
                nested_in=parent,
                ok=False,
            )


def _first_navigation(
    writer: EvidenceWriter, test: str, engine: Engine, *, auth_start: int | None = None
) -> None:
    """Keep the first measured goto, including a failed login, across ex.reset_taps()."""
    state = getattr(engine, "_testence_state", None)
    if not isinstance(state, dict) or state.get("navigation_reported"):
        return
    for index, entry in enumerate(_ledger(engine)):
        if entry.get("op") == "goto":
            state["navigation_reported"] = True
            writer.emit(
                "note",
                test=test,
                text="first engine navigation",
                lifecycle_phase="navigation.first",
                nested_in="auth" if auth_start is not None and index >= auth_start else "goto",
                duration_ms=entry.get("ms"),
                ok=entry.get("ok"),
            )
            break


def _start_browser_owner(owner: Engine) -> None:
    from testence.engine.playwright_cdp import PlaywrightCdpEngine

    # Subclasses and third-party wrappers may rely on their own start contract.
    if type(owner) is PlaywrightCdpEngine:
        owner.start_worker_browser()
    else:
        owner.start()


@pytest.fixture(scope="session")
def _testence_browser_owner(
    testence_settings: Settings,
    testence_writer: EvidenceWriter,
) -> Iterator[Engine]:
    owner = create_engine(testence_settings)
    try:
        try:
            with _lifecycle_phase(testence_writer, "", "browser.worker_start"):
                _start_browser_owner(owner)
        finally:
            _engine_phase_notes(testence_writer, "", owner, "browser.worker_start")
        yield owner
    finally:
        mark = len(getattr(owner, "wait_ledger", lambda: [])())
        with _lifecycle_phase(testence_writer, "", "browser.worker_close"):
            owner.stop()
        _engine_phase_notes(testence_writer, "", owner, "browser.worker_close", start=mark)


def _recording_destination(
    engine: Engine, writer: EvidenceWriter, test_id: str
) -> Path | Callable[[], Path]:
    from testence.engine.playwright_cdp import PlaywrightCdpEngine

    # Custom engines and subclasses still receive an existing Path.
    if type(engine) is PlaywrightCdpEngine:
        return lambda: writer.test_dir(test_id)
    return writer.test_dir(test_id)


@pytest.fixture
def testence_engine(
    request: pytest.FixtureRequest,
    testence_settings: Settings,
    testence_writer: EvidenceWriter,
) -> Iterator[Engine]:
    global _WARM_ENGINE_ANY_FAILED
    mode = (
        "warm"
        if os.environ.get("TESTENCE_WARM_ENGINE") == "1"
        else ("attached" if testence_settings.cdp_url else testence_settings.execution_mode)
    )
    warm = mode == "warm"
    reuse = _browser_reuse(request.config, testence_settings)
    test_id = _test_id(request.node)
    page_key = _page_key(request.node, testence_settings) if mode == "isolated" else None
    kept = _take_kept_page(request.config, testence_writer, page_key, test_id)
    if kept is not None:
        engine = kept["engine"]
        state_kept: dict[str, Any] = {"any_failed": False, "mode": "page-reuse"}
        if kept.get("auth") is not None:
            state_kept["auth"] = kept["auth"]
        engine._testence_state = state_kept  # type: ignore[attr-defined]
        if request.node.stash.get(_BROWSERLESS_KEY, None) is not None:
            # Asked for after a browserless login: the kept page, already signed in
            # the same way, is the test's engine from now on (see below).
            request.node.stash[_ENGINE_KEY] = engine
        try:
            yield engine
        finally:
            _first_navigation(testence_writer, test_id, engine)
            _release_page(request, testence_settings, testence_writer, engine, page_key)
        return
    if reuse:
        owner = request.getfixturevalue("_testence_browser_owner")
        if getattr(owner, "deadline_killed", False):
            # A test deadline killed the worker's browser: start it again, once.
            mark = len(_ledger(owner))
            try:
                with _lifecycle_phase(testence_writer, test_id, "browser.worker_restart"):
                    owner.stop()
                    _start_browser_owner(owner)
            finally:
                _engine_phase_notes(
                    testence_writer, "", owner, "browser.worker_restart", start=mark
                )
        with _lifecycle_phase(testence_writer, _test_id(request.node), "context.fresh"):
            engine = owner.sibling()
        mode = "reused"
    else:
        engine = (
            _acquire_warm_engine(testence_settings) if warm else create_engine(testence_settings)
        )
    if warm:
        if hasattr(engine, "reset_session"):
            engine.reset_session()
        else:  # compatibility path for pre-R1 custom engines
            engine.reset_taps()
    elif not reuse:
        try:
            with _lifecycle_phase(testence_writer, _test_id(request.node), "browser.start"):
                engine.start()
        except Exception as exc:
            from testence.engine import browser_launch_hint

            channel = str(getattr(testence_settings, "browser_channel", ""))
            message = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
            raise RuntimeError(
                f"the {channel!r} browser did not start ({message}); "
                f"fix: {browser_launch_hint(channel, str(exc))}; "
                "run `testence doctor` for a full check"
            ) from exc
        finally:
            _engine_phase_notes(testence_writer, _test_id(request.node), engine, "browser.start")
    if reuse:
        _engine_phase_notes(testence_writer, _test_id(request.node), engine, "context.fresh")
    session = request.node.stash.get(_BROWSERLESS_KEY, None)
    if session is not None:
        # The browser was asked for after a browserless login (request.getfixturevalue
        # of `ex` or `testence_engine` in the test body): it gets that session, and it
        # is the test's engine from now on — the failure pack, any_failed, recordings
        # and the final screenshot read the real browser, not the stand-in.
        _carry_session(session, engine)
        request.node.stash[_ENGINE_KEY] = engine
    state: dict[str, Any] = {"any_failed": False, "mode": mode}
    engine._testence_state = state  # type: ignore[attr-defined]
    try:
        yield engine
    finally:
        _first_navigation(testence_writer, test_id, engine)
        finish = getattr(engine, "finish_recording", None)
        if callable(finish):
            mark = len(_ledger(engine))
            try:
                with _lifecycle_phase(testence_writer, _test_id(request.node), "recording"):
                    state["recordings"] = [
                        {
                            **entry,
                            "path": Path(entry["path"])
                            .resolve()
                            .relative_to(testence_writer.run_dir.resolve())
                            .as_posix(),
                        }
                        for entry in finish(
                            failed=bool(state["any_failed"]),
                            directory=_recording_destination(engine, testence_writer, test_id),
                        )
                    ]
            except Exception as exc:  # noqa: BLE001 - a recording never changes the result
                testence_writer.emit(
                    "note",
                    test=_test_id(request.node),
                    text="trace/video could not be saved",
                    error=f"{type(exc).__name__}: {exc}",
                )
            finally:
                _engine_phase_notes(testence_writer, test_id, engine, "recording", start=mark)
        if warm:
            _WARM_ENGINE_ANY_FAILED = _WARM_ENGINE_ANY_FAILED or state["any_failed"]
        elif page_key is not None and not state.get("recordings"):
            _release_page(request, testence_settings, testence_writer, engine, page_key)
        else:
            # CI/default isolation owns and closes its browser even after failure.
            # Attached mode only detaches; the launcher's browser is never ours.
            _close_engine(
                testence_writer,
                _test_id(request.node),
                engine,
                "context.release" if reuse else "browser.close",
                keep_browser=mode == "attached" and state["any_failed"],
            )


def _close_engine(
    writer: EvidenceWriter, test_id: str, engine: Engine, phase: str, *, keep_browser: bool
) -> None:
    mark = len(getattr(engine, "wait_ledger", lambda: [])())
    with _lifecycle_phase(writer, test_id, phase):
        engine.stop(keep_browser=keep_browser)
    _engine_phase_notes(writer, test_id, engine, phase, start=mark)


def _session_deadline(config: pytest.Config, settings: Settings | None) -> float | None:
    """The deadline of every test: the option, then the environment, then the setting."""
    from testence.deadline import TIMEOUT_ENV, parse_timeout

    try:
        option = config.getoption("--testence-test-timeout", default=None)
        if option not in (None, ""):
            return parse_timeout(option, "--testence-test-timeout")
        if os.environ.get(TIMEOUT_ENV):
            return parse_timeout(os.environ[TIMEOUT_ENV], TIMEOUT_ENV)
        if settings is not None:
            return parse_timeout(settings.extra.get("test_timeout_s"), "test_timeout_s")
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from exc
    return None


def _test_deadline(item: pytest.Item) -> float | None:
    from testence.deadline import parse_timeout

    marker = item.get_closest_marker("testence")
    if marker is not None and "timeout_s" in marker.kwargs:
        try:
            return parse_timeout(marker.kwargs["timeout_s"], "@pytest.mark.testence timeout_s")
        except ValueError as exc:
            raise ContractError(str(exc)) from exc
    state = item.config.stash.get(_LIFECYCLE_KEY, None)
    return _session_deadline(item.config, state.settings if state is not None else None)


def _start_watch(item: pytest.Item, phase: str) -> None:
    from testence.deadline import Watchdog
    from testence.engine import kill_started_browsers

    deadline = _test_deadline(item)
    if deadline is not None:
        item.stash[_WATCH_KEY] = Watchdog(deadline, phase, kill=kill_started_browsers)


def _stop_watch(item: pytest.Item) -> None:
    """Stop the running watch and keep what it saw for the phase's report."""
    from testence.deadline import DeadlineExceeded

    watch = item.stash.get(_WATCH_KEY, None)
    if watch is None:
        return
    while True:
        try:
            expiry = watch.stop()
            break
        except DeadlineExceeded:
            # Scheduled before the watch stopped and delivered here: already handled.
            continue
    del item.stash[_WATCH_KEY]
    if expiry is not None:
        item.stash.setdefault(_EXPIRED_KEY, []).append(expiry)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_setup(item: pytest.Item):
    _start_watch(item, "setup")
    yield


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_call(item: pytest.Item):
    watch = item.stash.get(_WATCH_KEY, None)
    if watch is not None:
        watch.phase = "call"
    yield


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(item: pytest.Item, nextitem: pytest.Item | None):
    _stop_watch(item)
    _start_watch(item, "teardown")
    yield


def _apply_expiry(item: pytest.Item, report: pytest.TestReport, call: Any) -> None:
    """A phase whose deadline passed fails, saying where the test was."""
    expired = [e for e in item.stash.get(_EXPIRED_KEY, []) if e.phase == report.when]
    if not expired:
        return
    expiry = expired[-1]
    if expiry.in_driver and getattr(call, "excinfo", None) is not None:
        expiry.use_traceback(call.excinfo.tb)
    message = expiry.message()
    if report.passed:
        report.outcome = "failed"
        report.longrepr = f"DeadlineExceeded: {message}"
    elif hasattr(report.longrepr, "addsection"):
        report.longrepr.addsection("testence deadline", message)  # type: ignore[union-attr]
    else:
        report.longrepr = f"{report.longrepr}\n\nDeadlineExceeded: {message}"
    state = item.config.stash.get(_LIFECYCLE_KEY, None)
    if state is not None and not state.closed:
        state.writer.emit("test.deadline", test=_test_id(item), **expiry.to_json())


def _page_reuse(settings: Settings) -> str:
    value = settings.extra.get("page_reuse", "test")
    if value not in ("test", "module"):
        raise pytest.UsageError('page_reuse must be "test" or "module"')
    return str(value)


def _page_key(item: pytest.Item, settings: Settings) -> tuple[str, str] | None:
    """The module and login a test shares its page under; None for a page of its own.

    ``page_reuse: module`` hands one tab and context from test to test of a module
    while they log in the same way; ``fresh_page=True`` on the testence marker opts a
    test out. Trace and video belong to one test's context, so they turn it off.
    """
    if _page_reuse(settings) != "module" or os.environ.get("TESTENCE_WARM_ENGINE") == "1":
        return None
    if settings.cdp_url:
        return None
    evidence = settings.evidence_config()
    if evidence.get("trace", "off") != "off" or evidence.get("video", "off") != "off":
        return None
    marker = item.get_closest_marker("testence")
    if marker is not None and marker.kwargs.get("fresh_page"):
        return None
    login = "anonymous" if _anonymous(item) else (settings.auth or "none").lower()
    return (item.nodeid.split("::", 1)[0], login)


def _login_held(engine: Engine, auth: Any) -> bool:
    """Whether the browser still holds what the login put into it.

    A test that signed out, or lost its session, must not hand an "authenticated" page
    to the next test: every cookie and storage key of the login must still be there
    (a cookie's value may rotate, its presence may not lapse). Headers set on the
    context cannot be lost by the page.
    """
    if not isinstance(auth, AuthContext):
        return True  # anonymous, or a login that left nothing in the browser
    try:
        present = {c.get("name"): c.get("value") for c in engine.cookies()}
        if any(not present.get(cookie.get("name")) for cookie in auth.cookies):
            return False
        return all(engine.storage_item(key) is not None for key in auth.storage)
    except Exception:  # noqa: BLE001 - a page that cannot answer is not handed on
        return False


def _take_kept_page(
    config: pytest.Config, writer: EvidenceWriter, key: tuple[str, str] | None, test_id: str
) -> dict[str, Any] | None:
    """The page the previous test kept for this one, ready to use; else close it."""
    kept = config.stash.get(_KEPT_PAGE_KEY, None)
    if kept is None:
        return None
    del config.stash[_KEPT_PAGE_KEY]
    engine = kept["engine"]
    if key is None or kept["key"] != key:
        # Closed during this test's setup, for the test that kept it: a run-level event,
        # not one of a test whose test.end is already written.
        writer.emit("note", text="kept page released", kept_by=kept["test"], taken_by=test_id)
        _close_engine(writer, "", engine, "page.release", keep_browser=False)
        return None
    try:
        with _lifecycle_phase(writer, test_id, "page.reuse"):
            closed = engine.prepare_reuse()
    except Exception as exc:  # noqa: BLE001 - a page that cannot be handed on is closed
        writer.emit(
            "note",
            test=test_id,
            text="kept page could not be reused",
            error=f"{type(exc).__name__}: {exc}",
        )
        _close_engine(writer, test_id, engine, "page.release", keep_browser=False)
        return None
    writer.emit(
        "note",
        test=test_id,
        text="page reused",
        reused_from=kept["test"],
        closed_tabs=closed,
    )
    return dict(kept)


def _release_page(
    request: pytest.FixtureRequest,
    settings: Settings,
    writer: EvidenceWriter,
    engine: Engine,
    key: tuple[str, str] | None,
) -> None:
    """Keep this test's page for the next test of the module, or close it."""
    test_id = _test_id(request.node)
    state = getattr(engine, "_testence_state", {})
    following = request.node.stash.get(_NEXT_ITEM_KEY, None)
    reason = ""
    reports = request.node.stash.get(_REPORTS_KEY, {})
    if key is None:
        reason = "own page"
    elif state.get("any_failed") or any(report.failed for report in reports.values()):
        # From the reports, not only from `ex`: a test that used testence_engine or
        # testence_api alone, or failed in setup after the browser started, also
        # leaves a page nobody should inherit.
        reason = "the test failed"
    elif following is None or _page_key(following, settings) != key:
        reason = "the next test does not share it"
    else:
        blockers = getattr(engine, "reuse_blockers", lambda: ["engine cannot hand on a page"])()
        if blockers:
            reason = "the test left " + ", ".join(blockers)
        elif not _login_held(engine, state.get("auth")):
            reason = "the test signed out (its login is gone from the browser)"
    if reason:
        if key is not None:
            writer.emit("note", test=test_id, text="page not kept", reason=reason)
        _close_engine(
            writer,
            test_id,
            engine,
            "context.release" if _browser_reuse(request.config, settings) else "browser.close",
            keep_browser=False,
        )
        return
    request.config.stash[_KEPT_PAGE_KEY] = {
        "key": key,
        "engine": engine,
        "auth": state.get("auth"),
        "test": test_id,
    }


#: Fixtures whose test drives a browser; any of them in a test's closure means the
#: login goes through that browser.
_BROWSER_FIXTURES = frozenset({"ex", "testence_engine"})
_BROWSERLESS_KEY = pytest.StashKey[BrowserlessSession]()


def _browser_needed(request: pytest.FixtureRequest, settings: Settings) -> bool:
    """Whether this test's login needs a browser: it drives one, or its scheme does."""
    if _BROWSER_FIXTURES & set(request.fixturenames):
        return True
    if is_custom_scheme(settings.auth) or settings.extra.get("api_auth_from_storage"):
        return True
    return (settings.auth or "none").lower() not in HTTP_SCHEMES


def _session_engine(request: pytest.FixtureRequest, settings: Settings) -> Engine:
    """The engine a login of this test writes into: the browser, or a browserless session."""
    if _browser_needed(request, settings):
        return cast(Engine, request.getfixturevalue("testence_engine"))
    session = request.node.stash.get(_BROWSERLESS_KEY, None)
    if session is None:
        session = request.node.stash[_BROWSERLESS_KEY] = BrowserlessSession()
    return cast(Engine, session)


def _carry_session(session: BrowserlessSession, engine: Engine) -> None:
    """Put a browserless login into a browser asked for later in the same test."""
    if session.cookies():
        engine.add_cookies(session.cookies())
    if session.extra_http_headers():
        engine.set_extra_http_headers(session.extra_http_headers())
    for key, value in session.storage_snapshot().items():
        engine.set_storage_item(key, value)


@pytest.fixture
def testence_auth(
    request: pytest.FixtureRequest,
    testence_settings: Settings,
    testence_writer: EvidenceWriter,
) -> AuthContext:
    """Authenticated session for one isolated test, using the configured scheme.

    Logged as an evidence event (scheme and names only) so a failed run always
    shows whether it was authenticated — a surprisingly common root cause. A test
    that uses no browser and a scheme that logs in over HTTP starts no browser.
    """
    # Resolved before the phase starts, so a browser launch is not timed as login.
    engine = _session_engine(request, testence_settings)
    state = getattr(engine, "_testence_state", None)
    shared = state.get("auth") if isinstance(state, dict) else None
    if isinstance(shared, AuthContext):
        # page_reuse: module — the page this test took over is logged in already.
        testence_writer.emit(
            "note",
            test=_test_id(request.node),
            text="lifecycle timing",
            lifecycle_phase="auth",
            duration_ms=0,
            ok=True,
            reused=True,
        )
        testence_writer.emit("note", text="authenticated", auth=shared.describe(), reused=True)
        return shared
    auth_start = len(_ledger(engine))
    started = time.perf_counter()
    try:
        with _lifecycle_phase(testence_writer, _test_id(request.node), "auth"):
            adapter = from_settings(testence_settings)
            context = adapter.authenticate(engine)
            spec = testence_settings.extra.get("api_auth_from_storage")
            if spec and context.scheme != "none":
                context.headers.update(
                    api_headers_from_storage(
                        spec, engine, timeout_ms=min(testence_settings.timeout_ms, 10_000)
                    )
                )
    finally:
        _first_navigation(testence_writer, _test_id(request.node), engine, auth_start=auth_start)
    # A token, cookie or stored value produced at run time is masked like a
    # configured secret.
    for value in session_secrets(context):
        testence_writer.remember_secret(value)
    if isinstance(state, dict) and state.get("mode") != "browserless":
        state["auth"] = context  # handed on with the page under page_reuse: module
    testence_writer.emit(
        "note",
        text="authenticated",
        auth=context.describe(),
        duration_ms=round((time.perf_counter() - started) * 1000, 1),
    )
    return context


@pytest.fixture
def testence_api(
    request: pytest.FixtureRequest,
    testence_settings: Settings,
    testence_auth: AuthContext,
    testence_writer: EvidenceWriter,
) -> Iterator[ApiClient]:
    """API client sharing the browser's session — for oracles and seeding.

    Every call is recorded as an ``api.request`` event of this test, and a failed test
    that used only this client still gets a failure pack carrying those calls. A test
    without ``ex`` whose scheme logs in over HTTP runs without a browser; its calls
    are then its wait ledger (``test.waits``).
    """
    from testence.api import ApiClient, evidence_recorder

    test_id = _test_id(request.node)
    session = request.node.stash.get(_BROWSERLESS_KEY, None)
    engine = session if session is not None else request.getfixturevalue("testence_engine")
    request.node.stash.setdefault(_ENGINE_KEY, cast(Engine, engine))
    record = evidence_recorder(testence_writer, test_id)

    def recorder(**fields: Any) -> None:
        if session is not None:
            path = urlsplit(str(fields.get("url", ""))).path or "/"
            session.record_wait(
                "api.request",
                f"{fields.get('method', '')} {path}",
                float(fields.get("duration_ms", 0.0)),
                "error" not in fields,
            )
        record(**fields)

    client = ApiClient.from_settings(testence_settings, testence_auth, recorder=recorder)
    started = time.perf_counter()
    try:
        yield client
    finally:
        client.close()
        if session is not None and _ACTIONS_KEY not in request.node.stash:
            # No `ex` summarized this test's waits: the calls, plus the browser's own
            # waits if a browser was asked for later.
            current = request.node.stash.get(_ENGINE_KEY, None)
            browser = [] if current is session else _ledger(current)
            _emit_waits(testence_writer, test_id, browser + session.wait_ledger(), started)


@pytest.fixture
def testence_actor(
    request: pytest.FixtureRequest,
    testence_settings: Settings,
    testence_writer: EvidenceWriter,
    testence_fingerprints: FingerprintStore,
) -> Iterator[Actors]:
    """Sessions for the other users of a test: ``testence_actor("viewer")``.

    Each role declared under ``users`` logs in with its own credentials and gets its
    own ``auth``, ``api`` and, on demand, ``ex`` on a browser of its own. The main
    ``ex`` and ``testence_api`` stay the configured user.
    """
    test_id = _test_id(request.node)

    def make_actions(engine: Engine) -> Actions:
        engine.reset_taps()
        return Actions(engine, testence_writer, test_id, store=testence_fingerprints)

    def note(**fields: Any) -> None:
        testence_writer.emit("note", test=test_id, **fields)

    def spawn_browser() -> Engine:
        main = request.getfixturevalue("testence_engine")
        open_session = getattr(main, "sibling", None)
        if open_session is None:
            raise ActorError(
                f"{type(main).__name__} cannot open a second isolated session; a second "
                "user needs a Testence-launched Playwright browser"
            )
        engine = open_session()
        engine._testence_state = {"any_failed": False, "mode": "isolated"}
        return engine  # type: ignore[no-any-return]

    def api_recorder(role: str) -> Recorder:
        from testence.api import evidence_recorder

        return evidence_recorder(testence_writer, test_id, role=role)

    actors = Actors(
        testence_settings,
        spawn_browser=spawn_browser,
        make_actions=make_actions,
        remember=testence_writer.remember_secret,
        note=note,
        api_recorder=api_recorder,
    )
    try:
        yield actors
    finally:
        actors.close()


@pytest.fixture
def testence_namespace(
    request: pytest.FixtureRequest,
    testence_settings: Settings,
    testence_writer: EvidenceWriter,
) -> TestNamespace:
    """Stable per-attempt marker for project-owned seed and cleanup adapters."""
    role = str(testence_settings.extra.get("session_expected_role") or "anonymous")
    worker = _xdist_worker(request.config) or "controller"
    # A rerun is a new attempt: it must not find, or clean up, the data of the
    # attempt it repeats.
    attempt = testence_writer.context_for(_test_id(request.node)).get("attempt_id")
    return TestNamespace(
        project_id=testence_settings.project_id,
        run_id=testence_writer.run_id,
        worker_id=worker,
        case_id=source_case_id(_test_id(request.node)),
        role=role,
        attempt_id=str(attempt or "attempt-1"),
    )


@pytest.fixture
def testence_seed_marker(testence_namespace: TestNamespace) -> str:
    return testence_namespace.marker


@pytest.fixture(scope="session")
def testence_control(request: pytest.FixtureRequest, testence_settings: Settings) -> Control | None:
    """The negative control this run was started with (``--control``), or ``None``.

    The test applies it: a response adapter, a seed variant or a flag on a synthetic
    target. Testence only records which control was active (ADR-0033).
    """
    try:
        return resolve_control(
            testence_settings.extra, request.config.getoption("--testence-control")
        )
    except ControlError as exc:
        raise pytest.UsageError(f"invalid Testence control: {exc}") from exc


@pytest.fixture(scope="session")
def testence_fingerprints(
    request: pytest.FixtureRequest, testence_writer: EvidenceWriter
) -> Iterator[FingerprintStore]:
    """Memory of the last green run, for heal proposals. Lives in the project repo
    so a proposed edit can be read against what the element used to be."""
    store = FingerprintStore(
        Path(request.config.rootpath) / DEFAULT_STORE,
        redact_values=testence_writer.redact_values,
        redaction_policy=testence_writer.redaction_policy,
        live_secrets=lambda: testence_writer.redact_values,
    )
    yield store
    store.flush()


def _anonymous(item: pytest.Item) -> bool:
    marker = item.get_closest_marker("testence")
    return bool(marker is not None and marker.kwargs.get("anonymous"))


@pytest.fixture
def ex(
    request: pytest.FixtureRequest,
    testence_settings: Settings,
    testence_engine: Engine,
    testence_writer: EvidenceWriter,
    testence_fingerprints: FingerprintStore,
):
    """The DSL, in a browser logged in with the configured ``auth`` scheme.

    A test that asked only for ``ex`` used to run anonymous, land on a blank page and
    fail on its first target; a test of the login page itself or of public pages says
    ``@pytest.mark.testence(anonymous=True)``.
    """
    if (testence_settings.auth or "none").lower() != "none" and not _anonymous(request.node):
        request.getfixturevalue("testence_auth")
    else:
        testence_writer.emit(
            "note",
            test=_test_id(request.node),
            text="authentication not required",
            lifecycle_phase="auth",
            duration_ms=0,
            skipped=True,
        )
    test_id = _test_id(request.node)
    contract = request.node.stash.get(_CONTRACT_KEY, None)
    request.node.stash[_ACTIONS_KEY] = actions = Actions(
        testence_engine,
        testence_writer,
        test_id,
        plan=contract.plan if contract else None,
        store=testence_fingerprints,
        persistence=PersistenceTracker(contract.persistence, testence_settings.base_url)
        if contract and contract.persistence
        else None,
        fingerprints=str(testence_settings.evidence_config().get("fingerprints", "every-green")),
    )
    request.node.stash[_ENGINE_KEY] = testence_engine
    request.node.stash[_FINGERPRINTS_KEY] = testence_fingerprints
    secondary: list[dict[str, Any]] = []
    actions._secondary_waits = (testence_engine, secondary)
    _first_navigation(testence_writer, test_id, testence_engine)
    testence_engine.reset_taps()
    started = time.perf_counter()
    try:
        yield actions
    finally:
        actions.finish()
        # Wait budget remains evidence supplied by the browser fixture; the terminal
        # execution outcome is owned by pytest_runtest_protocol.
        ledger = _ledger(testence_engine)
        ledger.extend(secondary)
        session = request.node.stash.get(_BROWSERLESS_KEY, None)
        if session is not None:
            # A browser asked for after a browserless login: the API calls made before
            # and after it are this test's waits too.
            ledger += session.wait_ledger()
        _emit_waits(testence_writer, test_id, ledger, started)


def _ledger(engine: Any) -> list[dict[str, Any]]:
    reader = getattr(engine, "wait_ledger", None)
    return list(reader()) if callable(reader) else []


def _emit_waits(
    writer: EvidenceWriter, test_id: str, ledger: list[dict[str, Any]], started: float
) -> None:
    """One ``test.waits`` event summarizing a test's wait ledger, if it has one."""
    ledger = [entry for entry in ledger if not entry.get("nested_in")]
    if not ledger:
        return
    duration_ms = round((time.perf_counter() - started) * 1000, 1)
    waited_ms = round(sum(entry["ms"] for entry in ledger), 1)
    top = sorted(ledger, key=lambda entry: -entry["ms"])[:5]
    from testence.timing_waits import summarize_operations

    by_op = summarize_operations(ledger)
    extra = {}
    if "open(navigate)" in by_op:
        from .timing_navigation import summarize_probes

        extra["router_probes"] = summarize_probes(ledger)
    writer.emit(
        "test.waits",
        test=test_id,
        waited_ms=waited_ms,
        ops=len(ledger),
        by_op=by_op,
        top=top,
        **extra,
    )
    _RUN_WAITS.append(
        {
            "test": test_id,
            "wall_ms": duration_ms,
            "waited_ms": waited_ms,
            "ops": len(ledger),
            "top": top,
            "by_op": by_op,
        }
    )
