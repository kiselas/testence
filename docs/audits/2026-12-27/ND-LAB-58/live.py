"""Cause a real Playwright diagnostic timeout after one trusted click."""

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Target, outcome_snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ND-LAB-57"))
from trial import selector  # noqa: E402


def run(root, broken):
    source = selector("spin")
    assert source.count("length === 11") == 1 and source.count("now() + 120") == 1
    source = source.replace("length === 11", "length === 2").replace("now() + 120", "now() + 700")
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1500)
    engine.defer_render_probe = True
    title = "wrong" if broken else "right"
    store = FingerprintStore(root / (title + ".json"), worker="")
    with patch.object(outcome_snapshot, "SELECTOR", source):
        try:
            engine.start()
            page = engine.native_page()
            page.set_content(
                """<!doctype html><button id="ready">Save</button>
                <output id="message">Pending</output>
                <script>
                window.clicks=[];
                document.querySelector("button").onclick=e=>{
                    clicks.push(e.isTrusted);
                    e.target.id="after";
                    if(e.isTrusted) document.querySelector("output").textContent="RESULT";
                }
                </script>""".replace("RESULT", "Rejected" if broken else "Saved")
            )
            target = Target("role", "button", name="Save")
            with EvidenceWriter(root, run_id=title, worker="", project_id="synthetic") as writer:
                ex = Actions(engine, writer, "case", store=store)
                ex.expect_visible(target, "submit")
                before = store.get("case", "submit")
                assert before and before["id"] == "ready"
                ex.click(target, "submit")
                assert store.get("case", "submit") == before
                try:
                    ex.expect_text(
                        Target("css", "#message"),
                        "Saved",
                        assertion_id="a.visible",
                        claim_id="visible",
                    )
                except StepFailed:
                    if not broken:
                        raise
                else:
                    assert not broken
                assert page.evaluate("clicks") == [True]
                timeline = json.loads(
                    page.locator("testence_scan=lab57").text_content(timeout=1500)
                )
                first, second = timeline["readings"]
                assert first[-1] < second[0] and second[1] - second[0] >= 699
            ledger = [
                json.loads(line) for line in writer.path.read_text(encoding="utf-8").splitlines()
            ]
            initial, click, result = [r for r in ledger if r["kind"] == "step.end"]
            assert initial["fingerprint"] == before and click["status"] == "ok"
            assert click["operation"]["dispatch"] == "returned" and not click.get("fingerprint")
            assert click["fingerprint_issue"] == "timeout" and not click.get("fingerprint_kept")
            assert "fingerprint_issue" not in result and "fingerprint_issue" not in initial
            (check,) = [r for r in ledger if r["kind"] == "assertion"]
            assert result["step"] == check["step"] == "s3" and check["oracle_kind"] == "ui"
            assert (check["claim_id"], check["assertion_id"]) == ("visible", "a.visible")
            assert check["outcome"] == ("failed" if broken else "passed")
            print(
                title,
                click["duration_ms"],
                click["fingerprint_issue"],
                check["outcome"],
                flush=True,
            )
        finally:
            engine.stop()


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    for fault in (False, True):
        run(folder, fault)
