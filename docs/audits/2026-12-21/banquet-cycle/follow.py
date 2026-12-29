"""Audit the two reviewed NextDish plans, including pre-existing failures."""

import sys
from collections import Counter
from pathlib import Path

from testence.assurance import ui_steps
from testence.metrics import load_run

DIGEST = {
    "455": "53720a51ab46cf0e0fa7355769f588f006d22a2fa11c590aaf8778cb9aa62ed8",
    "464": "5e7be11864676a08846450a93e717e8521433ca84add400919dbe6ad79191671",
}
WIDTHS = (1280, 390, 320)
NUMBERS = [{"ink": "rgb(152, 104, 52)", "base": "rgb(245, 234, 214)", "ratio": "4.04"}, *[True] * 5]
EXPECTED = {
    "455": {"selected", "preview", "paper"},
    "464": {f"w{w}.numbers" for w in WIDTHS},
}


def inspect(path, number, order, extra=None):
    rows = load_run(path / f"nd058-{number}")
    end = rows[-1]
    assert end["kind"] == "run.end" and end["run_status"] == "failed"
    assert not any(
        end[k] for k in ("broken", "skipped", "deselected", "not_run", "aborted", "reruns")
    )
    assert not end.get("integrity_errors")
    tests = [e for e in rows if e["kind"] == "test.end"]
    assert [t["case_id"][-3:] for t in tests] == order
    results = {}
    for t in tests:
        c = t["case_id"][-3:]
        assert t["assurance"] == "violated"
        group = [e for e in rows if e.get("proof_id") == t["proof_id"]]
        proofs = [e for e in group if e["kind"] == "assertion"]
        assert {e["plan_digest"] for e in proofs} == {"sha256:" + DIGEST[c]}
        assert set(ui_steps(group)) == {
            e["assertion_id"] for e in proofs if e["oracle_kind"] == "ui"
        }
        assert Counter(e["oracle_kind"] for e in proofs) == dict(
            zip(("ui", "api", "custom"), (29, 2, 20) if c == "455" else (60, 1, 20), strict=True)
        )
        items = {e["assertion_id"].removeprefix(t["case_id"] + "."): e for e in proofs}
        assert len(items) == len(proofs)
        failed = {key for key, e in items.items() if e["outcome"] != "passed"}
        assert failed == EXPECTED[c] | ({extra} if extra else set()), failed
        if c == "455":
            for key in ("selected", "preview", "paper"):
                actual = items[key]["actual"]
                wanted = items[key]["expected"]
                if key == "paper":
                    assert actual["content"] == wanted["content"]
                    actual = actual["theme"]
                    wanted = wanted["theme"]
                assert actual == {**wanted, "map": NUMBERS}
            if extra:
                assert items["fields"]["actual"] == {**items["fields"]["expected"], "amount": False}
        else:
            for w in WIDTHS:
                assert items[f"w{w}.numbers"]["actual"] == {"map": NUMBERS}
            if extra:
                check = items[extra]
                observed = check["actual"]
                assert observed["typing"]["boxes"][0]["fits"] is False
                wanted = check["expected"]
                typing = wanted["typing"]
                first, *others = typing["boxes"]
                assert first["fits"] is True
                assert observed == {
                    **wanted,
                    "typing": {**typing, "boxes": [{**first, "fits": False}, *others]},
                }
        results[c] = [(e["assertion_id"], e["outcome"], e["oracle_kind"]) for e in proofs]
        print(number, c, len(proofs), sorted(failed))
    return results


if __name__ == "__main__":
    path = Path(sys.argv[1]) / "runs"
    base = inspect(path, 253, ["455", "464"])
    inspect(path, 254, ["464"], "w320.layout")
    inspect(path, 255, ["455"], "fields")
    assert base == inspect(path, 256, ["464", "455"])
