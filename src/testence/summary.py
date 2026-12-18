"""A Markdown summary of what a run proved, for a CI job summary or a pull request.

The headline is proof, not a pass count: required claims backed by verified assertions,
tests whose proof is not verified, and, when negative runs are supplied, claims with a
negative proof (ADR-0033). The number of passed tests comes last and is labelled as what
it is: a test can pass without checking anything.

ASCII only, so a Windows console on cp866 or cp1251 prints it unmangled.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from testence.controls import (
    blunt_warning,
    collateral_report,
    evaluate_negative_proof,
    iter_proof_attempts,
    run_control,
)
from testence.export import LoadedRun
from testence.variant_proof import VariantInventory, binding_label, load_inventory

#: Longest list the summary prints before saying how many more there are.
LIST_LIMIT = 10


def _load(run_dir: Path | str) -> LoadedRun:
    return LoadedRun.from_directory(run_dir)


def _listed(items: list[str]) -> list[str]:
    shown = [f"- `{item}`" for item in items[:LIST_LIMIT]]
    if len(items) > LIST_LIMIT:
        shown.append(f"- and {len(items) - LIST_LIMIT} more")
    return shown


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def render_summary(
    run_dir: Path | str,
    negative_runs: Iterable[Path | str] = (),
    *,
    variant_inventory: Path | str | None = None,
) -> str:
    """Markdown for one run directory, optionally checked against negative runs."""
    green = _load(run_dir)
    inventory = (
        load_inventory(variant_inventory, green.project_id)
        if variant_inventory is not None
        else None
    )
    return summarize(green, [_load(path) for path in negative_runs], inventory=inventory)


def summarize(
    run: LoadedRun, negatives: list[LoadedRun], *, inventory: VariantInventory | None = None
) -> str:
    """Markdown for one loaded run, optionally checked against negative runs."""
    control = run_control(run)
    if inventory and (control or not negatives):
        raise ValueError("--variant-inventory requires an ordinary run and --negative-run")

    tests_by_claim: dict[str, list[str]] = {}
    for attempt in iter_proof_attempts(run):
        for claim in attempt.required_claims:
            tests_by_claim.setdefault(claim, []).append(attempt.assurance)
    claims = sorted(tests_by_claim)
    verified_claims = [
        claim for claim in claims if all(state == "verified" for state in tests_by_claim[claim])
    ]
    not_verified = [
        f"{test.nodeid} ({test.assurance})" for test in run.tests if test.assurance != "verified"
    ]
    flaky = [test.nodeid for test in run.tests if test.flaky]

    lines = [f"### Testence: what run `{run.run_id}` proved", ""]
    if control is not None:
        lines += [
            f"**Negative run** with control `{control.name}`: {control.description}. "
            "A failure here shows that a test can fail for its claim; it is not a verdict "
            "on the product.",
            "",
        ]
        outcomes = evaluate_negative_proof(run, [run])["claims"]
        lines += ["| Targeted claim | Outcome |", "|---|---|"]
        for claim in control.claims:
            outcome = outcomes[claim]["outcome"] if claim in outcomes else "not_run"
            lines.append(f"| `{claim}` | {outcome} |")
        lines.append("")
        if warning := blunt_warning(control.name, collateral_report(run, control)):
            lines += [f"**Warning:** {warning}.", ""]
    else:
        lines += ["| | |", "|---|---|"]
        lines.append(
            f"| Required claims backed by verified assertions | "
            f"{len(verified_claims)} of {len(claims)} |"
        )
        proof = evaluate_negative_proof(run, negatives, inventory=inventory) if negatives else None
        if proof is not None:
            lines.append(
                f"| Claims with negative proof | {proof['counts']['proven']} of {len(claims)} |"
            )
            variants = proof["variants"]
            lines.append(
                f"| Variant-claim bindings with negative proof | {variants['counts']['proven']} of {len(variants['bindings'])} |"
            )
        lines.append(f"| Tests whose proof is not verified | {len(not_verified)} |")
        lines.append(f"| Flaky tests (passed only after a rerun) | {len(flaky)} |")
        if run.integrity_errors:
            lines.append(f"| Integrity errors | {len(run.integrity_errors)} |")
        if run.target_start is not None:
            from testence.target_info import describe

            lines.append(f"| Target | {_cell(describe(run.target_start))} |")
        lines.append("")
        if run.target_changed:
            from testence.target_info import describe

            lines += [
                "**Warning:** the target changed during the run; results may mix two "
                f"builds. At the end: {_cell(describe(run.target_end))}.",
                "",
            ]
        if not_verified:
            lines += ["**Not verified:**", *_listed(not_verified), ""]
        if proof is not None:
            missing = [
                f"{claim} ({entry['outcome']})"
                for claim, entry in proof["claims"].items()
                if entry["outcome"] != "proven"
            ]
            if missing:
                lines += ["**Without negative proof:**", *_listed(missing), ""]
            gaps = [
                binding_label(row)
                for row in proof["variants"]["bindings"]
                if row["outcome"] != "proven"
            ]
            if gaps:
                lines += ["**Variant gaps:**", *_listed(gaps), ""]
            excluded = [
                f"{binding_label(row)}: {', '.join(row['not_applicable'])}"
                for row in proof["variants"]["bindings"]
                if row["not_applicable"]
            ]
            if excluded:
                lines += ["**Controls outside the reviewed scope:**", *_listed(excluded), ""]
            for item in proof["controls"]:
                if warning := blunt_warning(str(item["control"]), item):
                    lines += [f"**Warning:** {warning}.", ""]
        if flaky:
            lines += ["**Flaky:**", *_listed(flaky), ""]

    lines.append(
        f"<sub>Tests passed: {run.passed} of {len(run.tests)}. A pass count is not an "
        "argument: a test can pass without checking anything.</sub>"
    )
    return "\n".join(lines) + "\n"


__all__ = ["LIST_LIMIT", "render_summary", "summarize"]
