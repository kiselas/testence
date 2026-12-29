"""Issue then revoke in one browser. Only the list GET returns the ID to the test."""

import argparse
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

from collection_proof import PLAN as REVOKE_PLAN
from persistence_proof import Handler, run

EXPECTED = {"reference": "verified", "text": "verified"}
IDS = {"reference": 7, "text": "007"}
PLAN = deepcopy(REVOKE_PLAN)
PLAN["claims"][0]["statement"] = "Issue displays Active and Revoke changes it to Revoked"
PLAN["claims"][1]["statement"] = "The single issued pass remains listed with revoked true"
PLAN["assertions"][1]["expected"] = "revoked"
PLAN["assertions"].extend(
    [
        dict(id="a.active", claim_id="visible", oracle="ui", expected="Active"),
        dict(id="a.issued", claim_id="stored", oracle="api", expected="one active pass"),
    ]
)
PLAN["x-testence-ui"]["a.active"] = {
    "check": "expect_text",
    "target": "testid='message'",
    "actions": [{"method": "click", "target": "role='button' name='Issue'"}],
}
PLAN["x-testence-ui"]["a.visible"]["actions_after"] = "a.active"
PARENT = "/api/grants/{variant}"
PLAN["x-testence-persistence"] = {
    "a.stored": dict(
        ui="a.visible",
        method="DELETE",
        write=PARENT + "/{row.id}",
        read=PARENT,
        row_from="a.issued",
    ),
    "a.issued": dict(ui="a.active", method="POST", write=PARENT, read=PARENT),
}

TEST = """import pytest
from testence.engine import Target
from testence.oracle import ExpectedState, RequestExpectation, delete_and_verify_collection_update

@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.testence(plan="plan.json",case_id="revoke",claims=["visible","stored"])
def test_issue_and_revoke(ex,testence_api,variant):
    path="/api/grants/"+variant
    status=Target("testid","message")
    ex.goto("/form/"+variant)
    ex.expect_text(status,"Empty")
    ex.click(Target("role","button",name="Issue"))
    ex.expect_text(status,"Active",assertion_id="a.active",claim_id="visible")
    issued=ex.verify_state("issue",lambda:testence_api.get_fresh(path),
        ExpectedState("one active pass",lambda rows:len(rows)==1 and rows[0]["revoked"] is False),
        assertion_id="a.issued",claim_id="stored")
    grant=issued.actual[0]["id"]
    delete_and_verify_collection_update(
        ex,Target("role","button",name="Revoke"),name="grant",
        request=RequestExpectation(f"{path}/{grant}","DELETE"),api=testence_api,read_path=path,
        before=ExpectedState.fields("active",{"revoked":False},entity_id=grant),
        expected=ExpectedState.fields("revoked",{"revoked":True},entity_id=grant),
        assertion_id="a.stored",claim_id="stored")
    ex.expect_text(status,"Revoked",assertion_id="a.visible",claim_id="visible")
"""


class Issued(Handler):
    def do_GET(self):
        variant = self.path.rsplit("/", 1)[-1]
        if variant not in IDS:
            self.send("", 404)
            return
        path = "/api/grants/" + variant
        if self.path == "/form/" + variant:
            self.send(
                "<button>Issue</button><button disabled>Revoke</button>"
                '<output data-testid="message">Empty</output><script>'
                'const [issue,revoke]=document.querySelectorAll("button"), msg=document.querySelector("output");'
                "issue.onclick=async()=>{"
                f'const r=await fetch("{path}",{{method:"POST"}});'
                'if(r.status===201){msg.textContent="Active";revoke.disabled=false}};'
                "revoke.onclick=async()=>{"
                f'const r=await fetch("{path}/{IDS[variant]}",{{method:"DELETE"}});'
                'if(r.status===204)msg.textContent="Revoked"}</script>',
                content_type="text/html",
            )
        elif self.path == path:
            with self.server.lock:
                issued = self.server.writes["issue-" + variant] > 0
                revoked = self.server.writes[variant] > 0
                self.server.reads[variant] += 1
            self.send(json.dumps([dict(id=IDS[variant], revoked=revoked)] if issued else []))
        else:
            self.send("", 404)

    def do_POST(self):
        variant = self.path.rsplit("/", 1)[-1]
        if variant not in IDS or self.path != "/api/grants/" + variant:
            self.send("", 404)
            return
        with self.server.lock:
            self.server.writes["issue-" + variant] += 1
        self.send("{}", 201)

    def do_DELETE(self):
        variant = self.path.rsplit("/", 2)[-2]
        if variant not in IDS or self.path != f"/api/grants/{variant}/{IDS[variant]}":
            self.send("", 404)
            return
        with self.server.lock:
            self.server.writes[variant] += 1
        self.send("", 204)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable validation")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    writes = Counter(key for name in EXPECTED for key in ("issue-" + name, name))
    result = run(
        args.out, list(EXPECTED), plan=PLAN, test=TEST, handler=Issued, expected_writes=writes
    )
    assert result["results"] == EXPECTED and result["quality"] == 0
    assert result["reads"] == dict.fromkeys(EXPECTED, 3)
