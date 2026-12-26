"""Reproduce the two post-click selector shapes on a controlled synthetic page."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

from post_action import previous

from testence.assurance import ui_steps
from testence.dsl import Actions, StepFailed
from testence.engine import Target, outcome_snapshot, playwright_cdp
from testence.evidence import EvidenceWriter

SAVE = Target("role", "button", name="Сохранить")
RESET = Target(
    "css", 'article.banquet-row:has(h3:text-is("Канапе ND442")) button:text-is("Вернуть правило")'
)
RESULT = Target("testid", "status")

# The click is the only way to trigger a change. For the late variant,
# a synthetic application response is released after the diagnostic read.
PAGE = """<!doctype html><meta charset="utf-8">
<main>__CONTENT__</main><output data-testid="status">Waiting</output>
<script>
(() => {
const button = document.querySelector('button');
const dialog = document.querySelector('dialog');
window.clicks = [];
const mode = '__MODE__';
let release;
const ready = new Promise(resolve => { release = resolve; });
window.finish = release;
button.onclick = async event => {
    window.clicks.push([event.isTrusted, event.target.id]);
    if (mode === 'late') await ready;
    if (mode === 'replace') button.replaceWith(Object.assign(button.cloneNode(true),{id:'fresh'}));
    else if (dialog) dialog.close();
    else button.remove();
    document.querySelector('output').textContent = mode === 'broken' ? 'Wrong' : 'Done';
};
})();
</script>"""


def series(folder, channel):
    before = previous()
    engine = playwright_cdp.PlaywrightCdpEngine(
        headed=False, debug_port=0, browser_channel=channel, timeout_ms=650
    )
    try:
        engine.start()
        engine._pw.selectors.register(
            "previous_scan",
            before.SELECTOR.replace("__CURRENT_FINGERPRINT__", engine._CURRENT_FINGERPRINT),
            content_script=True,
        )
        page = engine.native_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(error))
        cases = {}
        with EvidenceWriter(folder, run_id="steps", worker="", project_id="synthetic") as w:
            for label, target, markup in (
                ("save", SAVE, '<dialog open><button id="submit">Сохранить</button></dialog>'),
                (
                    "reset",
                    RESET,
                    '<article class="banquet-row"><h3>Канапе ND442</h3><button id="submit">Вернуть правило</button></article>',
                ),
            ):
                for mode in ("late", "early", "replace", "broken"):
                    for variant, module in (("prior", before), ("current", outcome_snapshot)):
                        name = f"{label}-{mode}-{variant}"
                        page.set_content(
                            PAGE.replace("__CONTENT__", markup).replace("__MODE__", mode)
                        )
                        assert not errors
                        assert (
                            page.evaluate("typeof document.querySelector('button').onclick")
                            == "function"
                        )
                        actions = Actions(engine, w, name)
                        with patch.object(playwright_cdp, "outcome_snapshot", module):
                            actions.click(target)
                        if mode == "late":
                            page.evaluate("window.finish()")
                        try:
                            actions.expect_text(
                                RESULT, "Done", claim_id="change", assertion_id="status"
                            )
                        except StepFailed as exc:
                            if mode != "broken" or not isinstance(exc.cause, AssertionError):
                                raise
                        else:
                            assert mode != "broken"
                        assert page.evaluate("window.clicks") == [[True, "submit"]]
                        if mode != "replace":
                            if label == "save":
                                assert page.locator("dialog[open]").count() == 0
                            else:
                                assert page.locator("button").count() == 0
                        assert not errors
                        cases[name] = mode
    finally:
        engine.stop()
    events = [json.loads(line) for line in (folder / "steps/run.jsonl").read_bytes().splitlines()]
    results = {}
    for case, mode in cases.items():
        group = [e for e in events if e["test"] == case]
        assert list(ui_steps(group)) == ["status"]
        click, check = [e for e in group if e["kind"] == "step.end"]
        (claim,) = [e for e in group if e["kind"] == "assertion"]
        assert claim["claim_id"] == "change" and claim["assertion_id"] == "status"
        assert claim["outcome"] == ("failed" if mode == "broken" else "passed")
        assert check["status"] == ("fail" if mode == "broken" else "ok")
        assert click["status"] == "ok" and click["operation"]["dispatch"] == "returned"
        fp = click.get("fingerprint")
        expected = {"late": "submit", "replace": "fresh"}.get(mode)
        if expected:
            assert fp["id"] == expected and "fingerprint_status" not in click
        else:
            assert not fp and click["fingerprint_status"] == "empty"
        key = case.rsplit("-", 1)[0]
        if key in results:
            assert results[key] == fp
        results[key] = fp
    assert len(cases) == 16 and len(results) == 8
    print(channel, len(cases), "single clicks", len(results), "matched pairs")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    root.mkdir()
    for channel in ("chromium", "chromium-headless-shell"):
        series(root / channel, channel)
