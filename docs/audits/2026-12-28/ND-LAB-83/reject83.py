"""One changed response must invalidate both the positive and the mixed benchmark."""

import sys
from collections import Counter
from pathlib import Path

from changed83 import Edited, bench, read_raw_run

if __name__ == "__main__":
    assert __debug__
    out = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    assert mode in ("valid", "all")
    cases = bench.VALID if mode == "valid" else list(bench.OUTCOMES)
    try:
        bench.run(
            out, cases, handler=Edited, channel="chromium-headless-shell", check_integrity=True
        )
    except RuntimeError as err:
        assert str(err) == "Missing or invalid form integrity evidence"
    else:
        raise AssertionError("accepted changed form")
    assert Edited.forms == Counter("/form/" + v for v in cases)
    assert not (out / "result.json").exists()
    rows = read_raw_run(out / "runs" / f"fresh-{out.name}")
    notes = [e for e in rows if "form_integrity" in e]
    assert len(notes) == len(cases)
    assert {e["test"].split("[")[-1][:-1]: e["form_integrity"] for e in notes} == {
        v: ("changed" if v == "reference" else "ok") for v in cases
    }
    seen = [e for e in rows if e.get("test", "").endswith("[reference]")]
    assert [e["outcome"] for e in seen if e["kind"] == "assertion"] == ["passed", "passed"]
    assert (
        sum(
            e["kind"] == "step.end"
            and e.get("operation", {}).get("method") == "click"
            and e["status"] == "ok"
            for e in seen
        )
        == 1
    )
    assert sum(e["kind"] == "persistence.write" for e in seen) == 1
    print(
        mode,
        "forms",
        len(notes),
        "changed",
        [(e["event_id"], e["test"]) for e in notes if e["form_integrity"] == "changed"],
    )
