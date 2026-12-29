"""Verify complete negative receipts and classify the injected delta, without logging page content."""

import sys
from collections import Counter
from pathlib import Path

from testence.assurance import ui_steps
from testence.metrics import load_run


def check(suite: Path, number: int, *, injected: bool = False, combined: bool = False) -> dict:
    rows = load_run(suite / f"nd058-{number}")
    assert rows[-1]["run_status"] == "failed"
    assert not any(
        rows[-1][k] for k in ("skipped", "aborted", "broken", "not_run", "reruns", "deselected")
    )
    assert not rows[-1].get("integrity_errors")
    ends = [e for e in rows if e["kind"] == "test.end"]
    assert [e["case_id"][-3:] for e in ends] == (["455", "453", "454"] if combined else ["455"])
    result = {}
    for end in ends:
        case = end["case_id"][-3:]
        group = [e for e in rows if e.get("proof_id") == end["proof_id"]]
        proofs = [e for e in group if e["kind"] == "assertion"]
        assert set(ui_steps(group)) == {
            e["assertion_id"] for e in proofs if e["oracle_kind"] == "ui"
        }
        counts = {"453": (30, 2, 16), "454": (18, 2, 22), "455": (29, 2, 20)}[case]
        assert Counter(e["oracle_kind"] for e in proofs) == dict(
            zip(("ui", "api", "custom"), counts, strict=True)
        )
        assert len(proofs) == len({e["assertion_id"] for e in proofs})
        failures = {e["assertion_id"].split(".")[-1] for e in proofs if e["outcome"] != "passed"}
        if case == "455":
            assert end["assurance"] == "violated"
            assert failures == {"selected", "preview", "paper"} | (
                {"fields"} if injected else set()
            )
            result = {
                e["assertion_id"].split(".")[-1]: e["actual"]
                for e in proofs
                if e["oracle_kind"] == "custom"
            }
            assert result["fields"]["amount"] is (not injected)
            assert all(v is True for k, v in result["fields"].items() if k != "amount")
            for view in (result["selected"], result["preview"], result["paper"]["theme"]):
                assert view["heading"] is (view is result["selected"])
                assert view["map"] == [
                    {"ink": "rgb(152, 104, 52)", "base": "rgb(245, 234, 214)", "ratio": "4.04"},
                    *[True] * 5,
                ]
                assert view["surface"] and view["light"]
            assert result["paper"]["content"] == next(
                e["expected"]["content"] for e in proofs if e["assertion_id"].endswith(".paper")
            )
        else:
            assert end["assurance"] == "verified" and not failures
        print(number, case, len(proofs), sorted(failures))
    return result


if __name__ == "__main__":
    path = Path(sys.argv[1]) / "runs"
    baseline = check(path, 249)
    control = check(path, 250, injected=True)
    again = check(path, 251, combined=True)
    for key in (
        "list",
        "editor",
        "join",
        "organizer",
        "selected",
        "paper",
        "preview",
        "navigation",
        "fields",
    ):
        assert baseline[key] == again[key]
        if key != "fields":
            assert baseline[key] == control[key]
