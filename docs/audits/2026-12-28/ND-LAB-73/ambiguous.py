"""Check what reaches a bound test when the plan repeats JSON members."""

import json
import sys
from pathlib import Path

from testence.contracts import load_plan
from testence.contracts._validation import ContractError
from testence.pytest_plugin import _TestContract


def cases():
    seed = {
        "schema": "testence/planspec/2",
        "id": "order",
        "project_id": "audit",
        "title": "Order",
        "scenarios": [{"id": "save", "title": "Save", "claims": ["result"]}],
        "claims": [{"id": "result", "statement": "Saved and visible", "oracles": ["ui", "api"]}],
        "assertions": [
            {
                "id": "visible",
                "claim_id": "result",
                "oracle": "ui",
                "expected": "Saved",
                "required": True,
            },
            {"id": "stored", "claim_id": "result", "oracle": "api"},
        ],
        "x-testence-ui": {
            "visible": {
                "check": "expect_text",
                "target": "testid='message'",
                "actions": [{"method": "click", "target": "testid='save'"}],
            }
        },
    }
    text = json.dumps(seed, separators=(",", ":"))
    yield "clean", text
    yield "optional", text.replace('"required":true', '"required":true,"required":false')
    yield (
        "expected",
        text.replace('"expected":"Saved"', r'"expected":"Saved","expe\u0063ted":"Rejected"'),
    )
    yield "gesture", text.replace("}]}}}", '}],"actions":[]}}}')
    yield (
        "source",
        text.replace('"oracle":"ui"', '"oracle":"ui","oracle":"api"').split(',"x-testence-ui":')[0]
        + "}",
    )
    yield (
        "drop",
        text[:-1] + ',"assertions":[' + json.dumps(seed["assertions"][1]) + '],"x-testence-ui":{}}',
    )


def main(root):
    root.mkdir(exist_ok=False)
    for suffix in ("json", "md"):
        for name, body in cases():
            data = (
                body if suffix == "json" else "# Order\n\n```testence-planspec\n" + body + "\n```\n"
            )
            path = root / (name + "." + suffix)
            path.write_bytes(data.encode())
            try:
                plan = load_plan(path)
            except ContractError as error:
                print(path.name, "rejected", str(error).split(": ")[-1])
                continue
            ctx = _TestContract(plan, path.name, ("result",), "save", {})
            print(
                path.name,
                "accepted",
                [
                    (x["id"], x["required"], x["oracle"], x.get("expected"))
                    for x in ctx.ledger_context()["assertions"]
                ],
                plan.extensions,
            )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
