"""An accepted POST must not turn a transparent confirmation into UI proof."""

import json
import os
import sys
from collections import Counter
from pathlib import Path

from orders78 import scope77


def prepare(bench, mode):
    scope77.prepare(bench, mode)
    anchor = 'document.querySelector("output").textContent="Saved";'
    assert bench.FORM.count(anchor) == 1
    bench.FORM = bench.FORM.replace(
        anchor, 'document.querySelector("output").style.opacity="0";' + anchor
    )
    bench.write(folder / "hidden.actual.json", bench.FORM)
    main = bench.main

    def measured():
        try:
            main()
        finally:
            bench.write(
                folder / "stored.json",
                dict(
                    writes=bench.TargetApp.writes,
                    remaining=len(bench.TargetApp.orders),
                    counts=bench.TargetApp.counts,
                ),
            )

    bench.main = measured


def verify():
    receipt = json.loads((folder / "stored.json").read_bytes())
    assert receipt["writes"] == Counter(f"order-{i}" for i in range(4))
    assert not receipt["remaining"]
    assert receipt["counts"] == {
        "GET /form": 4,
        "POST /login": 4,
        "POST /save": 4,
        "DELETE /state": 4,
        "GET /state": 8,
    }
    path = folder / "hidden"
    result = json.loads((path / "ci.json").read_bytes())
    assert (
        result["test"]["exit_code"] in (1, 2)
        and result["quality"]["exit_code"] == 10
        and result["final_exit"]
    )
    assert "INTERNALERROR" not in (path / "pytest.log").read_text(encoding="utf-8")
    proofs = set()
    for log in (path / "runs/session-hidden").glob("run-gw*.jsonl"):
        rows = list(map(json.loads, log.read_bytes().splitlines()))
        for event in rows:
            if event["kind"] != "test.start":
                continue
            assert event["proof_id"] not in proofs
            proofs.add(event["proof_id"])
            events = [e for e in rows if e.get("proof_id") == event["proof_id"]]
            steps = [e for e in events if e["kind"] == "step.end"]
            assert [e["step"] for e in steps] == ["s1", "s2", "s3", "s4", "s5"]
            assert [e["status"] for e in steps] == ["ok"] * 4 + ["fail"]
            assert (
                steps[3]["operation"]["method"] == "click"
                and steps[4]["operation"]["method"] == "expect_text"
            )
            assert not any(e["kind"] == "oracle" for e in events)
            (check,) = [e for e in events if e["kind"] == "assertion"]
            assert (
                check["claim_id"],
                check["assertion_id"],
                check["step"],
                check["oracle_kind"],
                check["outcome"],
            ) == ("visible", "a.visible", "s5", "ui", "failed")
            assert check["expected"] == dict(target="testid='message'", text="Saved", exact=True)
            assert "expected text 'Saved' exactly" in check["actual"]["error"]
            assert [e["method"] for e in events if e["kind"] == "api.request"] == [
                "GET",
                "DELETE",
                "GET",
            ]
    assert len(proofs) == 4
    print("hidden", len(proofs), receipt)


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    folder = Path(sys.argv[1]).resolve()
    if sys.argv[2] == "verify":
        verify()
    else:
        assert sys.argv[2] == "run" and not os.environ.get("ALLURE_TESTPLAN_PATH")
        scope77.folder = folder
        scope77.name = "hidden"
        scope77.arm = "panel"
        scope77.orders77.folder = folder
        scope77.orders77.name = "hidden"
        scope77.orders77.arm = "large"
        trial = scope77.orders77.run.cycle.trial
        trial.prepare = prepare
        trial.cell(folder, folder.parent / "candidate", "hidden", 4, "stock")
