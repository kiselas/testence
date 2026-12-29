"""Delay delivery of a genuine Playwright match beyond the shared deadline."""

import json
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

from rows import check


def run(root):
    base = root / "367ef28"
    sys.path[:0] = [str(base / "src"), str(base / "docs/audits/2026-12-23/together")]
    import measure
    from playwright.sync_api import Locator

    import testence
    from testence import timing_rows
    from testence.dsl.steps import StepFailed
    from testence.engine.playwright_cdp import PlaywrightCdpEngine
    from testence.evidence import EvidenceWriter

    assert Path(testence.__file__).resolve().parent.parent == base / "src"
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, browser_channel="chromium", trace="on")
    path = root / "late"
    engine.start()
    try:
        page = engine.native_page()
        page.set_content(measure.HTML)
        contract = measure.contract(True)
        writer = EvidenceWriter(path, project_id="audit")
        original = Locator.get_attribute
        seen = []

        def hold(locator, name, *args, **kwargs):
            if name != "data-scan":
                return original(locator, name, *args, **kwargs)
            flags = original(locator, name, *args, **kwargs)
            seen.append(flags)
            if len(seen) == 1:
                assert flags == "row,v0,v1"
                page.evaluate("document.querySelector('button').disabled=false")
            else:
                assert len(seen) == 2 and flags == "row,v0,v1,v2"
                # Playwright's remaining budget was rounded up. Hold the
                # answer after the real read, without changing its flags.
                time.sleep((kwargs["timeout"] + 5) / 1000)
            return flags

        expected = set()
        try:
            for i in range(6):
                seen.clear()
                case = f"mismatch-late-{i}"
                expected.add(case)
                ex = measure.bind(writer, case, engine, contract, contract.ledger_context())
                page.evaluate("document.querySelector('button').disabled=true")
                with patch.object(Locator, "get_attribute", hold):
                    try:
                        ex.expect_together("offer", measure.FIELDS, timeout_ms=250)
                    except StepFailed:
                        pass
                    else:
                        raise AssertionError("Late match credited")
                assert len(seen) == 2
                entry = [e for e in engine.wait_ledger() if e["op"] == "observe_together"][-1]
                assert entry["condition"] == "mismatch"
                samples = timing_rows.sample(entry)
                assert samples == (1, 0, 0)
                cost = timing_rows.cost(entry, samples)
                assert cost and cost[:3] == (1, 0, 1)
                writer.emit("test.end", test=case, status="failed")
                writer.unbind_test(case)
                print(
                    json.dumps(
                        dict(case=case, flags=seen, samples=samples, cost=cost, ms=entry["ms"])
                    )
                )
        finally:
            writer.close()
        check(writer.path, expected, measure.FIELDS)
        assert engine.finish_recording(failed=True, directory=path)
    finally:
        engine.stop()


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    run(Path(sys.argv[1]).resolve())
