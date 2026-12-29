"""One real Save, one counted list, one independent GET per isolated order."""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "2026-12-27/ND-LAB-66"))
import scoped  # noqa: E402

trial = scoped.orders.trial
REVS = {"old": "c16b5c0", "new": trial.ROOT}
FIELDS = {
    "heading": ("main h1", "Orders"),
    "count": ("section.list article.entry", "1"),
    "name": ("section.list article.entry a", "Dinner"),
    "state": ("section.list article.entry p", "Ready"),
    "amount": ("section.list article.entry strong", "120"),
}
ITEM = '<article class="entry"><a>Dinner</a><p>Ready</p><strong>120</strong></article>'


def prepare(bench, fault):
    doc = bench.PLAN
    doc["scenarios"][0]["claims"].append("listing")
    doc["claims"].append(
        dict(id="listing", statement="One dinner is ready after Save", oracles=["ui"])
    )
    for key, (target, value) in FIELDS.items():
        doc["assertions"].append(dict(id=key, claim_id="listing", oracle="ui", expected=value))
        doc["x-testence-ui"][key] = dict(
            check="expect_count" if key == "count" else "expect_text",
            target=f"css='{target}'",
            actions=doc["x-testence-ui"]["a.visible"]["actions"],
            together="summary",
        )
    html = '<main><h1>Orders</h1><section class="list">' + ITEM + "</section></main>"
    if fault == "duplicate":
        html = html.replace("<p>", "<p hidden>Wrong</p><p>")
    assert fault in ("duplicate", "clean", "identity")
    change = (
        """if(response.ok) {
            document.querySelector("output").textContent="Saved";
            document.querySelector("aside").innerHTML="""
        + json.dumps(html)
        + ";}"
    )
    bench.FORM = bench.FORM.replace("<script>", "<aside></aside><script>").replace(
        'if(response.ok) document.querySelector("output").textContent="Saved";', change
    )
    assert change in bench.FORM and "if(!event.isTrusted) return;" in bench.FORM
    targets = {k: v[0] for k, v in reversed(FIELDS.items())}
    bench.TEST = bench.TEST.replace(
        'claims=["visible","stored"]', 'claims=["visible","stored","listing"]'
    ).replace(
        "        ex.verify_state(",
        f"""        fields={targets!r}
        ex.expect_together("summary",{{k:Target("css",v) for k,v in fields.items()}}, timeout_ms=1500)
        ex.verify_state(""",
    )
    if fault == "identity":
        bench.TEST = bench.TEST.replace(
            '("number", range(CASES))',
            '("number,sample", [(i, chr(0xd800+i)) for i in range(CASES)], ids=[f"unit-{i}" for i in range(CASES)])',
        ).replace(
            "def test_save(ex,testence_api,number):",
            "def test_save(ex,testence_api,number,sample):\n    assert ord(sample)==0xd800+number",
        )


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        scoped.REVS = REVS
        scoped.compare(folder, script=__file__)
    else:
        rev, name, n, fault = sys.argv[2:]
        trial.prepare = prepare
        trial.cell(folder, REVS[rev], name, int(n), fault)
