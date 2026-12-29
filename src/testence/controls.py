"""Negative controls and negative proof (ADR-0033).

A *control* is a project-declared way to break the target so that named claims become
false. ``testence run --control NAME`` activates one for a whole run; the run records it
in ``run.start``. A *negative proof* of a claim is a recorded run with a control that
targets the claim, in which the same test (same test and plan digests) failed an
assertion bound to that claim.

Testence never knows how to break a product: the project's test code or fixtures apply
the control when ``testence_control`` names it. This module only declares, activates and
evaluates.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, NamedTuple

from testence.assurance import ASSERTION_ORACLES, ui_steps
from testence.contracts._validation import IDENTIFIER_RE
from testence.evidence.sanitize import REDACTED
from testence.identity import AttemptKey, attempt_coordinates
from testence.variant_proof import Binding, VariantInventory

if TYPE_CHECKING:
    from testence.contracts import PlanSpec
    from testence.export._model import LoadedRun, Test

#: Per-claim outcomes, most informative first after ``proven``. ``proven`` wins over every
#: other piece of evidence for the same claim; among the rest the first listed is reported.
OUTCOMES = ("proven", "stayed_green", "wrong_reason", "inconclusive", "stale", "no_control")

#: ADR-0033 tripwire: a control whose failures are mostly on claims it does not target is
#: too blunt for ``proven`` to carry information. The warning triggers above this share.
BLUNT_SHARE = 0.5


class ControlError(ValueError):
    """A control declaration or activation that cannot be used."""


@dataclass(frozen=True)
class Control:
    """One declared negative control."""

    name: str
    description: str
    claims: tuple[str, ...]

    def targets(self, claim_id: str) -> bool:
        return claim_id in self.claims

    def to_json(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "claims": list(self.claims)}

    @classmethod
    def from_json(cls, document: Mapping[str, Any]) -> Control:
        """The control a run recorded in ``run.start``; validated like a declaration."""
        return _parse(str(document.get("name") or ""), document, where="run.start control")


def _parse(name: str, spec: Any, *, where: str) -> Control:
    if not IDENTIFIER_RE.fullmatch(name):
        raise ControlError(
            f"{where}: control name {name!r} must use lowercase letters, digits, dots, "
            "underscores or hyphens"
        )
    if not isinstance(spec, Mapping):
        raise ControlError(f"{where} {name!r} must be an object with description and claims")
    unknown = sorted(set(spec) - {"name", "description", "claims"})
    if unknown:
        raise ControlError(f"{where} {name!r}: unknown field(s): " + ", ".join(unknown))
    description = spec.get("description")
    if not isinstance(description, str) or not description.strip():
        raise ControlError(f"{where} {name!r}: description must say what the control breaks")
    claims = spec.get("claims")
    if not isinstance(claims, list) or not claims:
        raise ControlError(f"{where} {name!r}: claims must list the claims it makes false")
    bad = [
        claim
        for claim in claims
        if not isinstance(claim, str) or not IDENTIFIER_RE.fullmatch(claim)
    ]
    if bad:
        raise ControlError(f"{where} {name!r}: invalid claim id(s): {bad!r}")
    if len(set(claims)) != len(claims):
        raise ControlError(f"{where} {name!r}: claims must not repeat")
    return Control(name=name, description=description.strip(), claims=tuple(claims))


def declared_controls(extra: Mapping[str, Any]) -> dict[str, Control]:
    """The ``controls`` object of the settings file, validated."""
    raw = extra.get("controls")
    if raw is None:
        return {}
    if not isinstance(raw, Mapping):
        raise ControlError("controls must be an object of name -> {description, claims}")
    return {str(name): _parse(str(name), spec, where="controls") for name, spec in raw.items()}


def resolve_control(extra: Mapping[str, Any], name: str | None) -> Control | None:
    """The control ``--control NAME`` asks for, or ``None`` when none is asked for."""
    if not name:
        return None
    controls = declared_controls(extra)
    if name not in controls:
        known = ", ".join(sorted(controls)) or "none declared in testence.json"
        raise ControlError(f"unknown control {name!r}; declared: {known}")
    return controls[name]


def run_control(run: LoadedRun) -> Control | None:
    """The control a run was executed with, or ``None`` for an ordinary run."""
    for event in run.events:
        if event.get("kind") == "run.start" and isinstance(event.get("control"), Mapping):
            return Control.from_json(event["control"])
    return None


@dataclass(frozen=True)
class ProofAttempt:
    """What proof accounting needs to know about one test's final attempt."""

    nodeid: str
    assurance: str
    test_digest: str
    plan_digest: str
    required_claims: frozenset[str]
    failed_claims: frozenset[str]
    repeated: bool
    project_id: str
    plan_id: str
    case_id: str
    variant_id: str
    required_ids: dict[str, set[str]]
    failed_ids: dict[str, set[str]]
    oracles: dict[tuple[str, str], str] = field(default_factory=dict)
    attempt_id: str = ""

    def binding(self, claim: str) -> Binding:
        return Binding(self.project_id, self.plan_id, self.case_id, self.variant_id, claim)


def _event_key(event: Mapping[str, Any], aliases: dict[str, AttemptKey]) -> AttemptKey:
    """The attempt an event belongs to, keyed the way ``LoadedRun`` keys its tests."""
    if parts := attempt_coordinates(event):
        return parts
    raw = str(event.get("test") or "")
    return str(event.get("nodeid") or "") or aliases.get(raw, raw)


def _test_key(test: Test | ProofAttempt) -> AttemptKey:
    parts = test.project_id, test.case_id, test.variant_id, test.attempt_id
    return parts if all(parts) else test.nodeid


def proof_attempts(run: LoadedRun) -> dict[str, ProofAttempt]:
    """Compatibility view keyed by pytest node ID. Accounting uses all identities."""
    return {row.nodeid: row for row in iter_proof_attempts(run)}


def iter_proof_attempts(run: LoadedRun) -> Iterable[ProofAttempt]:
    starts: dict[AttemptKey, dict[str, Any]] = {}
    failed: dict[AttemptKey, dict[str, set[str]]] = {}
    aliases: dict[str, AttemptKey] = {}
    for event in run.events:
        kind = event.get("kind")
        if kind not in ("test.start", "assertion") or not event.get("test"):
            continue
        if kind == "test.start":
            key = _event_key(event, aliases)
            aliases[str(event["test"])] = key
            starts[key] = event
        elif event.get("outcome") == "failed":
            key = _event_key(event, aliases)
            if claim := event.get("claim_id"):
                ids = failed.setdefault(key, {}).setdefault(str(claim), set())
                if assertion_id := event.get("assertion_id"):
                    ids.add(str(assertion_id))
    # Aliases have served their purpose. Do not retain them while the
    # consumer builds its attempt index and compares UI observations.
    del aliases
    for test in run.tests:
        key = _test_key(test)
        start = starts.get(key, {})
        required: dict[str, set[str]] = {}
        oracles: dict[tuple[str, str], str] = {}
        for item in start.get("assertions") or ():
            if not isinstance(item, Mapping) or not item.get("claim_id"):
                continue
            claim = str(item["claim_id"])
            aid = item.get("id")
            oracle = item.get("oracle")
            if (
                isinstance(aid, str)
                and aid
                and isinstance(oracle, str)
                and oracle in ASSERTION_ORACLES
            ):
                oracles[claim, aid] = oracle
            if item.get("required", True):
                ids = required.setdefault(claim, set())
                if aid:
                    ids.add(str(aid))
        yield ProofAttempt(
            nodeid=test.nodeid,
            assurance=test.assurance,
            test_digest=str(start.get("test_digest") or ""),
            plan_digest=str(start.get("plan_digest") or ""),
            required_claims=frozenset(required),
            failed_claims=frozenset(failed.get(key, {})),
            repeated=_repeated(test),
            project_id=test.project_id,
            plan_id=str(test.plan_id),
            case_id=test.case_id,
            variant_id=test.variant_id,
            required_ids=required,
            failed_ids=failed.get(key, {}),
            oracles=oracles,
            attempt_id=test.attempt_id,
        )


def _repeated(test: Test) -> bool:
    return bool(test.reruns or test.flaky or test.rerun)


def _obscured(value: Any) -> bool:
    return isinstance(value, str) and (REDACTED in value or "<truncated:" in value)


class _UIIndex:
    """Build only for a failed UI pair. Keep targets private to this comparison."""

    def __init__(
        self, run: LoadedRun, plan: PlanSpec | None = None, *, nodes: set[str] | None = None
    ) -> None:
        self.run = run
        self.plan = plan
        self._nodes = nodes
        self._eligible: set[tuple[AttemptKey, str]] | None = None
        self._groups: dict[AttemptKey, list[dict[str, Any]]] | None = None
        self._checks: dict[AttemptKey, dict[str, tuple[Any, ...]]] = {}

    def _group(self) -> dict[AttemptKey, list[dict[str, Any]]]:
        # Node IDs only narrow the search. Keep all collisions and resolve
        # exact attempt coordinates independently on each side of the pair.
        grouped: dict[AttemptKey, list[dict[str, Any]]] = {
            _test_key(test): []
            for test in self.run.tests
            if self._nodes is None or test.nodeid in self._nodes
        }
        aliases: dict[str, AttemptKey] = {}
        for event in self.run.events:
            kind = event.get("kind")
            if kind not in (
                "test.start",
                "step.start",
                "assertion",
                "api.request",
                "step.end",
                "test.end",
            ):
                continue
            key = _event_key(event, aliases)
            bucket = grouped.get(key)
            if kind == "test.start" and event.get("test"):
                # An unrelated start can rebind a selected alias or mask a
                # literal legacy node. Other names cannot reach these buckets.
                name = str(event["test"])
                if bucket is not None or name in grouped:
                    aliases[name] = key
                else:
                    aliases.pop(name, None)
            if bucket is not None:
                bucket.append(event)
        return grouped

    def checks(self, attempt: ProofAttempt) -> dict[str, tuple[Any, ...]]:
        key = _test_key(attempt)
        if key in self._checks:
            return self._checks[key]
        if self._groups is None:
            self._groups = self._group()
        events = self._groups.pop(key, [])
        # Use the same dispatch, scope, nesting and API-interruption rules as
        # assurance, including simultaneous fields sharing a single step.
        steps = ui_steps(events)
        checks: dict[str, tuple[Any, ...]] = {}
        groups: dict[int, list[tuple[str, dict[str, Any]]]] = {}
        unusable: set[int] = set()
        for event in events:
            if event.get("kind") == "test.end":
                break
            if event.get("kind") != "assertion":
                continue
            aid = event.get("assertion_id")
            if not isinstance(aid, str) or aid not in steps:
                continue
            step = steps[aid]
            op = step["operation"]
            method = op["method"]
            expected: Any = event.get("expected")
            if (
                aid in checks
                or event.get("step") != step["step"]
                or not isinstance(expected, dict)
                or any(
                    _obscured(value)
                    for value in (
                        step.get("target"),
                        expected.get("target"),
                        op["engine_type"],
                        op.get("together"),
                    )
                )
            ):
                unusable.add(id(step))
                continue
            # Standalone text can come from the current seed. Tables, visual
            # baselines and simultaneous declarations pin their full contract.
            if method == "expect_text":
                expected = (expected.get("exact"), expected.get("unique"))
            elif method == "expect_value":
                expected = expected.get("value_from_plan")
            elif method in ("expect_visible", "expect_enabled", "expect_disabled"):
                expected = None
            elif method == "expect_together":
                # All siblings refer to one validated start. Retain the complete
                # ordered group even if only one field failed in the control.
                fields = groups.setdefault(id(step), [])
                fields.append((aid, expected))
                expected = fields
            elif method == "expect_screenshot":
                actual = event.get("actual")
                if (
                    event.get("outcome") == "inconclusive"
                    or not isinstance(actual, dict)
                    or not isinstance(actual.get("profile"), dict)
                ):
                    unusable.add(id(step))
                    continue
                profile = actual["profile"]
                expected = (
                    expected.get("baseline_digest"),
                    profile.get("width"),
                    profile.get("height"),
                    actual.get("channel_tolerance"),
                    actual.get("max_changed_pixels"),
                )
            checks[aid] = (method, op["engine_type"], step.get("target"), expected)
        if unusable:
            checks = {aid: item for aid, item in checks.items() if id(steps[aid]) not in unusable}
        self._checks[key] = checks
        return checks

    def approved(self, attempt: ProofAttempt, aid: str) -> bool:
        if self.plan is None or attempt.plan_id != self.plan.id:
            return True
        if self._eligible is None:
            from testence.ui_policy import reviewed_ui_failures

            self._eligible = reviewed_ui_failures(self.run, self.plan)
        return (_test_key(attempt), aid) in self._eligible

    def matches(
        self, green: ProofAttempt, other: _UIIndex, negative: ProofAttempt, aid: str
    ) -> bool:
        check = self.checks(green).get(aid)
        return check is not None and check == other.checks(negative).get(aid)


class _Pair(NamedTuple):
    outcome: str
    reason: str
    required_failures: frozenset[str] = frozenset()


def _pair_outcome(
    claim: str,
    green: ProofAttempt,
    negative: ProofAttempt | None,
    green_ui: _UIIndex,
    negative_ui: _UIIndex,
) -> _Pair:
    """Outcome and a one-line reason for one test of ``G`` against one negative run."""
    if negative is None:
        return _Pair("inconclusive", "the test did not run with the control")
    if (negative.test_digest, negative.plan_digest) != (green.test_digest, green.plan_digest):
        return _Pair("stale", "the test or its plan changed between the green and the negative run")
    if negative.binding(claim) != green.binding(claim):
        return _Pair("stale", "the project, plan, case or variant changed for this test")
    if negative.repeated:
        return _Pair("inconclusive", "the test was repeated in the negative run")
    if negative.assurance == "violated":
        if claim in negative.failed_claims:
            # Assurance checks the observed oracle against its own run's declaration.
            # Equal digests cannot repair a disagreement between the two inventories.
            matching = frozenset(
                aid
                for aid in negative.failed_ids[claim]
                if (oracle := green.oracles.get((claim, aid))) is not None
                and oracle == negative.oracles.get((claim, aid))
            )
            if not matching:
                return _Pair("stale", "no failed assertion retained its claim, ID and oracle kind")
            matching = frozenset(
                aid
                for aid in matching
                if green.oracles[claim, aid] != "ui"
                or green_ui.matches(green, negative_ui, negative, aid)
            )
            if not matching:
                return _Pair(
                    "stale", "no failed UI assertion retained the same bound check and target"
                )
            if negative_ui.plan is not None:
                matching = frozenset(
                    aid
                    for aid in matching
                    if green.oracles[claim, aid] != "ui" or negative_ui.approved(negative, aid)
                )
                if not matching:
                    return _Pair(
                        "stale", "no failed UI assertion followed the approved plan and actions"
                    )
            return _Pair(
                "proven",
                "an assertion bound to the claim failed with the control active",
                matching & green.required_ids[claim] & negative.required_ids.get(claim, set()),
            )
        failed = ", ".join(sorted(negative.failed_claims)) or "none"
        return _Pair("wrong_reason", f"the test failed on other claims: {failed}")
    if negative.assurance == "verified":
        return _Pair("stayed_green", "every assertion passed with the control active")
    return _Pair("inconclusive", f"assurance in the negative run was {negative.assurance}")


def collateral_report(run: LoadedRun, control: Control) -> dict[str, Any]:
    """How many of the claims that failed in a negative run the control does not target.

    The share is visible, never a gate: a blunt control still proves the claims it
    lists, and the warning tells a reviewer that ``proven`` says less than it seems to.
    """
    return _collateral(iter_proof_attempts(run), control)


def _collateral(attempts: Iterable[ProofAttempt], control: Control) -> dict[str, Any]:
    failed: set[str] = set()
    for attempt in attempts:
        failed |= attempt.failed_claims
    collateral = sorted(failed - set(control.claims))
    report: dict[str, Any] = {"failed_claims": len(failed)}
    if collateral:
        report["collateral_claims"] = collateral
    if failed:
        share = round(len(collateral) / len(failed), 3)
        report["collateral_share"] = share
        report["blunt"] = share > BLUNT_SHARE
    return report


def blunt_warning(control_name: str, report: Mapping[str, Any]) -> str | None:
    """The sentence for a control whose failures are mostly collateral, else ``None``."""
    if not report.get("blunt"):
        return None
    return (
        f"control {control_name!r}: {len(report['collateral_claims'])} of "
        f"{report['failed_claims']} failed claims are not ones it targets "
        f"({report['collateral_share']:.0%}); it may be too blunt for proven (ADR-0033)"
    )


def _best(observed: set[str]) -> str:
    return next((outcome for outcome in OUTCOMES if outcome in observed), "no_control")


def _variant_outcome(
    claim: str, green: ProofAttempt, negative: ProofAttempt | None, pair: _Pair
) -> str:
    if (
        negative is None
        or not all(green.binding(claim))
        or not green.test_digest
        or not green.plan_digest
    ):
        return "inconclusive"
    if pair.outcome == "proven" and not pair.required_failures:
        return "wrong_reason"
    return pair.outcome


class _AttemptIndex:
    def __init__(self, run: LoadedRun, plan: PlanSpec | None = None) -> None:
        self.rows = list(iter_proof_attempts(run))
        self.failed_nodes: set[str] = set()
        self.by_node: dict[str, list[ProofAttempt]] = {}
        for row in self.rows:
            self.by_node.setdefault(row.nodeid, []).append(row)
            if (
                row.assurance == "violated"
                and not row.repeated
                and any(
                    row.oracles.get((claim, aid)) == "ui"
                    for claim, ids in row.failed_ids.items()
                    for aid in ids
                )
            ):
                self.failed_nodes.add(row.nodeid)
        self.ui = _UIIndex(run, plan, nodes=self.failed_nodes)

    def match(self, green: ProofAttempt, claim: str) -> ProofAttempt | None:
        candidates = self.by_node.get(green.nodeid, [])
        if len(candidates) == 1:
            return candidates[0]
        # A node ID can occur in two plans. Never pick an arbitrary last
        # attempt if more than one candidate still matches the binding.
        matches = [row for row in candidates if row.binding(claim) == green.binding(claim)]
        return matches[0] if len(matches) == 1 else None


def evaluate_negative_proof(
    green: LoadedRun,
    negatives: Iterable[LoadedRun],
    *,
    inventory: VariantInventory | None = None,
    ui_plan: PlanSpec | None = None,
) -> dict[str, Any]:
    """Per required claim of ``green``: its negative-proof outcome and the evidence."""
    runs = [(run, run_control(run), _AttemptIndex(run, ui_plan)) for run in negatives]
    failed_nodes: set[str] = set()
    # A single injected defect may target thousands of claims. Index them
    # once, preserving the order of the supplied evidence for each claim.
    by_claim: dict[str, list[tuple[str, Control, _AttemptIndex, set[str]]]] = {}
    for run, control, attempts in runs:
        if control is not None:
            failed_nodes.update(attempts.failed_nodes)
            target_set = set(control.claims)
            source = (run.run_id, control, attempts, target_set)
            for claim in control.claims:
                by_claim.setdefault(claim, []).append(source)
    green_ui = _UIIndex(green, nodes=failed_nodes)
    claims: dict[str, dict[str, Any]] = {}
    expected = inventory.bindings if inventory else {}
    outcomes: dict[Binding, set[str]] = {}
    tests: dict[Binding, set[str]] = {}
    failed: dict[Binding, set[str]] = {}
    excluded: dict[Binding, set[str]] = {}
    for attempt in iter_proof_attempts(green):
        for claim in sorted(attempt.required_claims):
            key = attempt.binding(claim)
            tests.setdefault(key, set()).add(attempt.nodeid)
            allowed = expected.get(key)
            evidence = claims.setdefault(claim, {"evidence": []})["evidence"]
            for run_id, active, attempts, targets in by_claim.get(claim, []):
                negative = attempts.match(attempt, claim)
                pair = _pair_outcome(claim, attempt, negative, green_ui, attempts.ui)
                if allowed is not None and active.name not in allowed:
                    excluded.setdefault(key, set()).add(active.name)
                else:
                    result = _variant_outcome(claim, attempt, negative, pair)
                    outcomes.setdefault(key, set()).add(result)
                    if result == "proven":
                        failed.setdefault(key, set()).update(pair.required_failures)
                collateral = sorted(negative.failed_claims - targets) if negative else []
                evidence.append(
                    {
                        "outcome": pair.outcome,
                        "reason": pair.reason,
                        "test": attempt.nodeid,
                        "run_id": run_id,
                        "control": active.name,
                        **({"collateral_claims": collateral} if collateral else {}),
                    }
                )
    for entry in claims.values():
        observed = {item["outcome"] for item in entry["evidence"]}
        entry["outcome"] = _best(observed)
    counts = {outcome: 0 for outcome in OUTCOMES}
    for entry in claims.values():
        counts[entry["outcome"]] += 1
    rows = []
    variant_counts = dict.fromkeys((*OUTCOMES, "missing", "unexpected"), 0)
    for key in sorted(tests.keys() | expected.keys()):
        if key not in tests:
            result = "missing"
        elif inventory and key not in expected:
            result = "unexpected"
        else:
            result = _best(outcomes.get(key, set()))
        variant_counts[result] += 1
        rows.append(
            {
                **key._asdict(),
                "tests": sorted(tests.get(key, set())),
                "outcome": result,
                "failed_assertion_ids": sorted(failed.get(key, set())),
                "not_applicable": sorted(excluded.get(key, set())),
            }
        )
    return {
        "runs": [
            {"run_id": run.run_id, "control": control.name if control else None}
            for run, control, _ in runs
        ],
        "controls": [
            {
                "run_id": run.run_id,
                "control": control.name,
                **_collateral(attempts.rows, control),
            }
            for run, control, attempts in runs
            if control is not None
        ],
        "claims": dict(sorted(claims.items())),
        "counts": counts,
        "variants": {
            "bindings": rows,
            "counts": variant_counts,
            **({"inventory_digest": inventory.digest} if inventory else {}),
        },
    }


__all__ = [
    "BLUNT_SHARE",
    "OUTCOMES",
    "Control",
    "ControlError",
    "ProofAttempt",
    "blunt_warning",
    "collateral_report",
    "declared_controls",
    "evaluate_negative_proof",
    "proof_attempts",
    "resolve_control",
    "run_control",
]
