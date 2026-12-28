"""Falsify the timing probe against known changes, including stale targets."""

import json
import sys
from pathlib import Path
from urllib.parse import quote

from click_boundary import observe, valid
from post_disappearance import PAGE, RESET, RESULT, SAVE

from testence.dsl import Actions, StepFailed
from testence.engine import playwright_cdp
from testence.evidence import EvidenceWriter


def series(folder, channel):
    folder.mkdir()
    engine = playwright_cdp.PlaywrightCdpEngine(
        headed=False, debug_port=0, browser_channel=channel, timeout_ms=650
    )
    errors = []
    expected = {}
    with observe(folder):
        try:
            engine.start()
            page = engine.native_page()
            page.on("pageerror", lambda exc: errors.append(exc))
            with EvidenceWriter(folder, run_id="steps", worker="", project_id="synthetic") as w:
                for kind, target, markup in (
                    (1, SAVE, '<dialog open><button id="submit">Сохранить</button></dialog>'),
                    (
                        2,
                        RESET,
                        '<article class="banquet-row"><h3>Канапе ND442</h3><button id="submit">Вернуть правило</button></article>',
                    ),
                ):
                    for mode in ("late", "early", "replace", "rename", "static", "broken"):
                        name = f"case-{kind}-{mode}"
                        html = PAGE.replace("__CONTENT__", markup).replace("__MODE__", mode)
                        html = html.replace(
                            "else if (dialog)",
                            """else if (mode === 'rename') button.textContent = 'Other';
    else if (mode === 'static') {}
    else if (dialog)""",
                        )
                        page.goto("data:text/html;charset=utf-8," + quote(html))
                        assert not errors
                        a = Actions(engine, w, name)
                        with a.step("outer"), a.step("inner"), a.step("nested"):
                            a.click(target)
                        if mode == "late":
                            page.evaluate("window.finish()")
                        try:
                            a.expect_text(RESULT, "Done", claim_id="change", assertion_id="status")
                        except StepFailed as exc:
                            if mode != "broken" or not isinstance(exc.cause, AssertionError):
                                raise
                        else:
                            assert mode != "broken"
                        assert page.evaluate("window.clicks") == [[True, "submit"]] and not errors
                        expected[name] = (kind, mode)
        finally:
            engine.stop()

    events = [json.loads(line) for line in (folder / "steps/run.jsonl").read_bytes().splitlines()]
    samples = json.loads((folder / "click-boundary.json").read_bytes())
    rows = dict(samples)
    print(channel, "samples", len(samples))
    assert len(samples) == len(rows) == len(expected) == 12
    for name, (kind, mode) in expected.items():
        group = [e for e in events if e["test"] == name]
        click, nested, inner, outer, check = [e for e in group if e["kind"] == "step.end"]
        assert [e["depth"] for e in (click, nested, inner, outer, check)] == [3, 2, 1, 0, 0]
        assert all(e["status"] == "ok" for e in (nested, inner, outer))
        (assertion,) = [e for e in group if e["kind"] == "assertion"]
        assert assertion["claim_id"] == "change" and assertion["assertion_id"] == "status"
        assert assertion["outcome"] == ("failed" if mode == "broken" else "passed")
        assert check["status"] == ("fail" if mode == "broken" else "ok")
        assert click["status"] == "ok" and click["operation"]["dispatch"] == "returned"
        row = rows.pop(click["seq"])
        valid(row)
        assert row["kind"] == kind
        reason = {"replace": 1, "rename": 3, "static": 0, "late": 0}.get(
            mode, 2 if kind == 1 else 1
        )
        assert row["state"] == row["reason"] == reason
        if mode in ("static", "replace", "late"):
            assert row["same"] is (mode != "replace")
            assert click["fingerprint"]["id"] == ("fresh" if mode == "replace" else "submit")
        else:
            assert row["same"] is None and click["fingerprint_status"] == "empty"
            assert not click.get("fingerprint")
    assert not rows
    print(channel, "verified", len(expected))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    root.mkdir()
    for channel in ("chromium", "chromium-headless-shell"):
        series(root / channel, channel)
