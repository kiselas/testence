"""Local UI evidence for a reviewed DELETE whose item remains in a JSON array."""

import argparse
import json
from copy import deepcopy
from pathlib import Path

from persistence_proof import PLAN as SAVE_PLAN
from persistence_proof import Handler, run

EXPECTED = {
    "reference": "verified",
    "stable": "verified",
    "manual": "unverified",
    "stateful": "unverified",
    "clipped": "unverified",
    "lost": "violated",
    "offline": "inconclusive",
}

PLAN = deepcopy(SAVE_PLAN)
PLAN["title"] = "Revoke a pass"
PLAN["scenarios"] = [{"id": "revoke", "title": "Revoke a pass", "claims": ["visible", "stored"]}]
PLAN["claims"][0]["statement"] = "Revoking changes Active to Revoked"
PLAN["claims"][1]["statement"] = "The selected pass remains listed with revoked true"
PLAN["assertions"][0]["expected"] = "Revoked"
PLAN["x-testence-ui"]["a.visible"]["actions"][0]["target"] = "role='button' name='Revoke'"
PLAN["x-testence-persistence"]["a.stored"] = {
    "ui": "a.visible",
    "method": "DELETE",
    "write": "/api/grants/{variant}/{grant}",
    "read": "/api/grants/{variant}",
    "row_id": "grant",
}

TEST = """import pytest
from testence.engine import Target
from testence.oracle import ExpectedState, RequestExpectation, delete_and_verify_collection_update

CASES = VARIANTS

@pytest.mark.parametrize("variant,grant", [(v,7) for v in CASES], ids=CASES)
@pytest.mark.testence(plan="plan.json",case_id="revoke",claims=["visible","stored"])
def test_revoke(ex,testence_api,variant,grant):
    path="/api/grants/"+variant
    ex.goto("/form/"+variant)
    button=Target("role","button",name="Revoke")
    status=Target("testid","message")
    ex.expect_text(status,"Active")
    binding=dict(assertion_id="a.stored",claim_id="stored")
    if variant=="manual":
        # A fresh list GET, but it checks only an already revoked neighbour.
        ex.click(button)
        ex.expect_text(status,"Revoked",assertion_id="a.visible",claim_id="visible")
        ex.verify_state("grant",lambda: testence_api.get_fresh(path),
            ExpectedState("any",lambda rows:any(r["revoked"] for r in rows)),**binding)
        return
    expected=ExpectedState.fields("revoked",{"revoked":True},entity_id=grant,
                                  stability_ms=120 if variant=="stable" else 0)
    if variant=="stateful":
        # Untrustworthy predicate that succeeds on its second call even on a lost write.
        flags=iter((False,True))
        expected=ExpectedState("fake",lambda row:next(flags),entity_id=grant)
    try:
        delete_and_verify_collection_update(
            ex,button,name="grant",request=RequestExpectation(f"{path}/{grant}","DELETE"),
            api=testence_api,read_path=path,
            before=ExpectedState.fields("active",{"revoked":False},entity_id=grant),
            expected=expected,deadline_ms=2000 if variant=="stable" else 0,poll_ms=40,**binding)
    finally:
        ex.expect_text(status,"Revoked",assertion_id="a.visible",claim_id="visible")
"""


class Grants(Handler):
    def do_GET(self):
        variant = self.path.rsplit("/", 1)[-1]
        if variant not in EXPECTED:
            self.send("", 404)
        elif self.path.startswith("/form/"):
            path = "/api/grants/" + variant + "/7"
            self.send(
                '<button>Revoke</button><output data-testid="message">Active</output>'
                '<script>document.querySelector("button").onclick=async()=>{'
                f'await fetch("{path}",{{method:"DELETE"}});'
                'document.querySelector("output").textContent="Revoked"}</script>',
                content_type="text/html",
            )
        elif self.path.startswith("/api/grants/"):
            with self.server.lock:
                changed = self.server.writes[variant] > 0
                self.server.reads[variant] += 1
            if changed and variant == "offline":
                self.send("{}", 503)
                return
            revoked = changed and variant not in ("manual", "lost", "stateful")
            rows = [
                dict(id=8, revoked=variant == "manual" or changed),
                dict(id=7, revoked=revoked, scopes=[{"can_edit": not revoked}]),
            ]
            if changed and variant == "clipped":
                rows.extend(dict(id=i, revoked=False) for i in range(10, 260))
            self.send(json.dumps(rows))
        else:
            self.send("", 404)

    def do_DELETE(self):
        parts = self.path.split("/")
        if (
            len(parts) != 5
            or parts[:3] != ["", "api", "grants"]
            or parts[3] not in EXPECTED
            or parts[4] != "7"
        ):
            self.send("", 404)
            return
        with self.server.lock:
            self.server.writes[parts[3]] += 1
        self.send("", 204)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable validation")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--valid", action="store_true")
    args = parser.parse_args()
    outcomes = {k: v for k, v in EXPECTED.items() if not args.valid or v == "verified"}
    result = run(args.out, list(outcomes), plan=PLAN, test=TEST, handler=Grants)
    assert result["results"] == outcomes
    assert result["quality"] == (0 if args.valid else 10)
    for name in outcomes:
        n = result["reads"][name]
        assert n >= 4 if name == "stable" else n == (1 if name == "manual" else 2)
