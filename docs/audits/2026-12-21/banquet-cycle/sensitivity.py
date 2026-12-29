"""Find successful click/fill operations whose refusal leaves all synthetic UI action rules satisfied."""

from back import indexed, reference
from rehearsal import actions, check
from stand import probe_back, probe_dense, probe_first, probe_isolation

from testence.contracts import PlanSpec

COUNTS = {
    "nextdish.banquet-first.ru": 13,
    "nextdish.banquet-isolation.ru": 28,
    "nextdish.banquet-dense.ru": 31,
    "nextdish.banquet-back.ru": 31,
}


def verify(plan: PlanSpec, events: list[dict]) -> None:
    check(not actions(plan, events), "Expected all original action rules")
    matrix = indexed(plan, events)
    check(
        matrix and matrix == reference(plan, events), "Action sensitivity differs from full replay"
    )
    missing = [i for i in sorted(matrix) if not matrix[i]]
    print("sample audit", plan.id, len(matrix), "unbound", missing, flush=True)  # noqa: T201
    check(len(matrix) == COUNTS[plan.id] and not missing, "Missing or unbound click/fill operation")


def main() -> None:
    assets = probe_first.bundle(journey=True)
    for name, trial in (
        ("first", probe_first.trial),
        ("isolation", probe_isolation.trial),
        ("dense", probe_dense.trial),
        ("back", probe_back.trial),
    ):
        probe_first.rehearse(name, assets, trial, separate=False, review=verify)


if __name__ == "__main__":
    main()
