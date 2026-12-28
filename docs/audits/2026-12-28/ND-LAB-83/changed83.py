"""An equal-length edit to exactly one positive form. Do not edit the test or UI plan."""

import json
import os
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "bench"))
import persistence_proof as bench  # noqa: E402

from testence.metrics import read_raw_run  # noqa: E402


class Edited(bench.Handler):
    forms = Counter()

    def send(self, body, status=200, content_type="application/json"):
        if content_type == "text/html":
            with self.server.lock:
                self.forms[self.path] += 1
            if self.path == "/form/reference":
                edited = body.replace("<output data-testid=", "<output\tdata-testid=", 1)
                assert len(edited.encode()) == len(body.encode())
                assert sum(a != b for a, b in zip(body, edited, strict=True)) == 1
                body = edited
        super().send(body, status, content_type)


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    out = Path(sys.argv[1]).resolve()
    data = bench.run(out, bench.VALID, handler=Edited, channel="chromium-headless-shell")
    assert Edited.forms == Counter("/form/" + v for v in bench.VALID)
    assert data["pytest"] == data["quality"] == 0 and set(data["results"].values()) == {"verified"}
    rows = read_raw_run(out / "runs" / data["id"])
    assert sum(e["kind"] == "assertion" and e["outcome"] == "passed" for e in rows) == 8
    assert (
        sum(
            e["kind"] == "step.end"
            and e.get("operation", {}).get("method") == "click"
            and e["status"] == "ok"
            for e in rows
        )
        == 4
    )
    assert not any("form_integrity" in e for e in rows)
    print(json.dumps(dict(forms=Edited.forms, changed=1, checked=0)))
