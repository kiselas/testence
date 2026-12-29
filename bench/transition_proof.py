"""Synthetic Save transitions. All variants write and return the correct fresh state."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

from persistence_proof import PLAN, Handler, run

GOOD = ["reference", "setup-read"]
GAPS = ["prior-screen", "other-button", "double-click", "other-result"]

TEST = """import pytest
from testence.engine import Target
from testence.oracle import ExpectedState

@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.testence(plan="plan.json",case_id="save",claims=["ready","visible","stored"])
def test_save(ex,testence_api,variant):
    message = Target("testid","message")
    save = Target("role","button",name="Save")
    state = "/api/state/"+variant
    form = "/form/"+variant
    ex.goto("/pending" if variant=="prior-screen" else form)
    ex.expect_text(message,"Pending",claim_id="ready",assertion_id="a.ready")
    if variant=="setup-read":
        assert testence_api.get_fresh(state).json=={"stored":False}
    if variant=="prior-screen":
        ex.goto(form)
    if variant=="other-button":
        ex.click(Target("role","button",name="Preview"))
    if variant=="double-click":
        ex.click(save)
        assert ex.settle()
    mark = ex.engine.net_mark()
    ex.click(save)
    if variant=="other-result":
        # A previous networkidle event cannot prove this POST has finished.
        # Do not let navigation abort the original response.
        response = ex.engine.wait_for_response(
            "/api/save/"+variant, method="POST", since=mark, timeout_ms=1500
        )
        assert response is not None and response.status == 201
        assert ex.settle()
        ex.goto("/receipt")
    ex.expect_text(message,"Saved",claim_id="visible",assertion_id="a.visible")
    ex.verify_state("persisted",lambda:testence_api.get_fresh(state),
        ExpectedState.fields("stored",{"stored":True}),claim_id="stored",assertion_id="a.stored")
"""


def reviewed(strict):
    spec = deepcopy(PLAN)
    spec["scenarios"][0]["claims"].insert(0, "ready")
    spec["claims"].insert(0, dict(id="ready", statement="The form starts Pending", oracles=["ui"]))
    spec["assertions"].insert(
        0, dict(id="a.ready", claim_id="ready", oracle="ui", expected="Pending")
    )
    rules = spec["x-testence-ui"]
    rules["a.ready"] = dict(check="expect_text", target="testid='message'")
    rules["a.visible"]["transition_from" if strict else "actions_after"] = "a.ready"
    return spec


class Screen(Handler):
    def do_GET(self):
        if self.path in {"/pending", "/receipt"}:
            message = "Pending" if self.path == "/pending" else "Saved"
            self.send(f'<output data-testid="message">{message}</output>', content_type="text/html")
            return
        if not self.path.startswith("/form/"):
            return super().do_GET()
        variant = self.path.split("/")[-1]
        assert variant in GOOD + GAPS
        before = "Saved" if variant == "prior-screen" else "Pending"
        change = variant in GOOD or variant == "double-click"
        self.send(
            f'<button>Save</button><button>Preview</button><output data-testid="message">{before}</output>'
            + """<script>
            const [save,preview]=document.querySelectorAll('button')
            const show=()=>document.querySelector('output').textContent='Saved'
            preview.onclick=show
            save.onclick=async()=>{
                const result=await fetch(PATH,{method:'POST'})
                if(result.ok && CHANGE) show()
            }</script>""".replace("PATH", json.dumps("/api/save/" + variant)).replace(
                "CHANGE", json.dumps(change)
            ),
            content_type="text/html",
        )


def measure(out, strict, valid):
    variants = GOOD if valid else GAPS
    writes = Counter(variants)
    if "double-click" in variants:
        writes["double-click"] += 1
    data = run(
        out, variants, plan=reviewed(strict), test=TEST, handler=Screen, expected_writes=writes
    )
    reads = Counter(variants)
    if "setup-read" in variants:
        reads["setup-read"] += 1
    assert data["reads"] == reads
    assert data["pytest"] == 0 and set(data["results"].values()) == {"verified"}
    assert data["quality"] == (10 if strict and not valid else 0)
    if strict and not valid:
        errors = json.loads((out / "ci.json").read_text(encoding="utf-8"))["quality"]["errors"]
        assert len(errors) == len(variants)
        for v in variants:
            extra_step = "s4" if v in ("other-result", "double-click") else "s3"
            assert any(
                f"[{v}] / a.visible: transition from a.ready" in error
                and error.endswith(f"unexpected UI step {extra_step}")
                for error in errors
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--policy", choices=("ordered", "strict"), required=True)
    parser.add_argument("--group", choices=("gaps", "valid"), required=True)
    args = parser.parse_args()
    measure(args.out, args.policy == "strict", args.group == "valid")
