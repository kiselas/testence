"""Local paired banquet evidence. Do not award assurance from timings."""

import sys
from collections import Counter
from pathlib import Path

from testence.assurance import ui_steps
from testence.comparison import compare_runs
from testence.metrics import load_run


def inspect(suite, number):
    rows = load_run(suite / f"nd058-{number}")
    assert rows[-1]["run_status"] == "passed" and not rows[-1].get("integrity_errors")
    ends = [e for e in rows if e["kind"] == "test.end"]
    assert len(ends) == 2 and all(e["assurance"] == "verified" for e in ends)
    assert {e["case_id"] for e in ends} == {"banquets.ru.core-453", "banquets.ru.core-454"}
    result = {}
    for end in ends:
        group = [e for e in rows if e.get("proof_id") == end["proof_id"]]
        proofs = [e for e in group if e["kind"] == "assertion"]
        assert all(e["outcome"] == "passed" for e in proofs)
        assert set(ui_steps(group)) == {
            e["assertion_id"] for e in proofs if e["oracle_kind"] == "ui"
        }
        suffix = end["case_id"][-3:]
        counts = (30, 2, 16) if suffix == "453" else (18, 2, 22)
        sources = Counter(e["oracle_kind"] for e in proofs)
        assert sources == dict(zip(("ui", "api", "custom"), counts, strict=True))
        result[suffix] = [
            (e["step"], e["intent"], e.get("target"), e.get("operation"))
            for e in group
            if e["kind"] == "step.start"
        ]
        assert len(result[suffix]) == (137 if suffix == "453" else 106)
        print(
            number,
            suffix,
            [e["duration_ms"] for e in group if e["kind"] == "test.phase"],
            end["duration_ms"],
        )
    return result


if __name__ == "__main__":
    path = Path(sys.argv[1]) / "runs"
    cases = {n: inspect(path, n) for n in (239, 240, 241, 243, 244, 247)}
    for old, new in ((239, 240), (239, 241), (244, 243), (241, 247)):
        assert cases[old] == cases[new]
        result = compare_runs(path / f"nd058-{old}", path / f"nd058-{new}")
        assert not result["changes"]
        assert all(
            result[k]["required"] == result[k]["observed"] == 90 for k in ("baseline", "current")
        )
        print(old, new, "90/90, no differences")
