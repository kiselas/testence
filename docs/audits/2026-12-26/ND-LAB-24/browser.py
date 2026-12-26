"""Interleave writer tables in the same complete single-worker Playwright scenario."""

import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

from replay import prepare, rules

from testence.identity import proof_id, source_case_id

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-22"))
import cycle  # noqa: E402
import review  # noqa: E402


def measure(path, tables, size, bound):
    run = cycle.run

    class Writer(cycle.EvidenceWriter):
        def emit(self, *args, **kwargs):
            start = perf_counter_ns()
            event = super().emit(*args, **kwargs)
            self.elapsed += perf_counter_ns() - start
            self.count += 1
            return event

    def timed(context, direction, i, arm, fault):
        writer = context[1]
        name = f"{fault}-{direction}-{i}-{arm}"
        writer.elapsed = writer.count = 0
        if bound:
            case = source_case_id(name)
            attempt = f"attempt-{direction}-{i + 1}-{arm}"
            writer.bind_test(
                name,
                identity={
                    "project_id": "synthetic",
                    "case_id": case,
                    "variant_id": "default",
                    "attempt_id": attempt,
                    "run_id": "source",
                    "proof_id": proof_id("source", case, "default", attempt),
                    "parameters": {},
                },
                claims=["unit"],
            )
        try:
            with patch.object(rules, "_ORDINARY_FIELDS", tables[arm]):
                row = run(context, direction, i, arm, fault)
        finally:
            if bound:
                writer.unbind_test(name)
        assert row["case"] == name
        if fault == "ok":
            assert writer.count == 14 + 3 * cycle.COUNT
        row.update(write=writer.elapsed / 1e6, count=writer.count)
        return row

    # Both arms use the same source locator. Only the static field table changes.
    with patch.object(cycle, "EvidenceWriter", Writer), patch.object(cycle, "run", timed):
        cycle.measure(path, cycle.oracle, size, balanced=True)
    reconcile(path, bound)


def reconcile(path, bound):
    batch = review.review(path, balanced=True)
    rows = cycle.lines(path / "cycles.jsonl")
    log = cycle.lines(path / "source/run.jsonl")
    assert len(log) == sum(r["count"] for r in rows)
    assert [r["seq"] for r in log] == list(range(1, len(log) + 1))
    by_name = {r["case"]: r for r in rows}
    for e in log:
        r = by_name[e["test"]]
        case = source_case_id(r["case"])
        attempt = (
            f"attempt-{r['direction']}-{r['i'] + 1}-{r['arm']}" if bound else "attempt-direct-1"
        )
        assert e["attempt_id"] == attempt and e["case_id"] == case
        assert e["proof_id"] == proof_id("source", case, "default", attempt)
        assert e["variant_id"] == "default" and e["parameters"] == {}
        if bound:
            assert e["claims"] == ["unit"]
        else:
            assert "claims" not in e
    print("events", len(log))
    for key in ("write", "checks", "cycle"):
        a, b = [[r[key] for r in batch if r["arm"] == arm] for arm in (0, 1)]
        diff = [y - x for x, y in zip(a, b, strict=True)]
        print(
            key,
            "median",
            [round(median(v), 3) for v in (a, b)],
            "paired",
            round(median(diff), 3),
            "delta %",
            round(100 * sum(diff) / sum(a), 3),
            "faster",
            sum(v < 0 for v in diff),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    size = int(sys.argv[3])
    assert size in (2, 100) and mode in ("bound", "direct")
    measure(root / f"{mode}{size}", prepare(root), size, mode == "bound")
