"""Run the new cross-variant assertions on retained, synthetic transition evidence only."""

import argparse
import runpy
from itertools import product
from pathlib import Path

from testence.metrics import load_run


def main(code, project):
    valid = project, load_run(project / "runs/fresh-valid")
    tests = runpy.run_path(str(code / "tests/test_ui_transitions.py"))
    tests["test_exact_transition_and_intermediate_api_read_are_valid"](valid)
    swaps = tests["test_other_variant_cannot_supply_a_whole_ui_check_or_api_observation"]
    declarations = tests["test_approved_inventory_cannot_be_rewritten_behind_the_same_plan_digest"]
    aids = ("a.visible", "a.stored")
    for aid, field in product(aids, ("variant_id", "worker", "parameters", "attempt_id")):
        swaps(valid, aid, field)
    for aid, change in product(
        aids, ("optional", "alias", "missing", "oracle", "claim", "integer")
    ):
        declarations(valid, aid, change)
    links = tests["test_linked_evidence_must_match_the_reviewed_variant"]
    for kind, field in product(
        ("api.request", "persistence.write", "oracle"),
        ("parameters", "plan_digest", "test_digest", "policy_digest"),
    ):
        links(valid, kind, field)
    report = tests["test_report_cannot_hide_or_relabel_a_recorded_variant"]
    for change in (
        "proof_id",
        "variant_id",
        "parameters",
        "attempt_id",
        "project_id",
        "case_id",
        "double",
        "lost",
        "folded",
    ):
        report(valid, change)
    tests["test_report_preserves_a_recorded_rerun_under_the_same_variant"](valid)
    print(
        "Rejected 16 swaps, 12 edits, 12 links and 9 report mutations. Restored 16 controls and one retry."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("code", type=Path)
    parser.add_argument("project", type=Path)
    args = parser.parse_args()
    main(args.code, args.project)
