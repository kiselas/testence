# Authoring and proof gates

## UI checklist

1. List each case, precondition, user gesture, visible change and any durable
   effect. Assign separate required assertion IDs to UI and backend observations.
2. Set up isolated data. Confirm the result is distinguishable from the initial
   state. Use the actual control in the correct region. Avoid `nth` to guess
   between duplicates. Stop if the address or expectation is ambiguous.
3. Perform the action through `ex`. Never replace it with an HTTP call, JS
   mutation, preloaded success state or a click on an unrelated element.
4. Bind the precise result with `assertion_id` and `claim_id` on
   `ex.expect_text`, `ex.expect_visible`, `ex.expect_enabled` or
   `ex.expect_disabled`. Check the changed entity. A heading visible before
   Save cannot prove Save. `verify(..., oracle_kind="ui")` cannot prove UI.
5. For persistence, read the specific entity afresh using an independent
   client. Acknowledgements alone are insufficient. Clean up even on failure.
6. Break the visible outcome while keeping the API successful. Check the
   failed assertion ID. For storage claims, also break storage with the UI
   intact. Restore and run cleanly. Report any untested direction explicitly.
7. Respect the CI owner's `ci evaluate --ui-plan` and `x-testence-ui` rules.
   Never edit these to accept your implementation. Report missing scenarios,
   missing controls and weak or uncertain coverage separately from pytest status.

## Contract binding

Start from a validated `testence/planspec/2` and bind only declared claim IDs:

```python
import pytest

from testence.engine import Target
from testence.oracle import ExpectedState, RequestExpectation, save_and_verify_state

NAME = Target("role", "textbox", name="Name")
SAVE = Target("role", "button", name="Save")


@pytest.mark.testence(
    plan="specs/widgets-create.md",
    claims=["widgets.create.persisted"],
)
def test_created_widget_is_persisted(ex, testence_api, widget_seed):
    widget = widget_seed.valid()
    ex.goto("/widgets/new", intent="open the widget form")
    ex.fill(NAME, widget.name, intent="name the widget")
    save_and_verify_state(
        ex,
        SAVE,
        name="persisted widget",
        request=RequestExpectation("/api/widgets", "POST"),
        read=lambda created: testence_api.get_fresh(f"/api/widgets/{created['id']}"),
        expected=lambda created: ExpectedState.fields(
            "the widget is persisted", {"name": widget.name}, entity_id=created["id"]
        ),
        assertion_id="assert.widget.persisted",
        claim_id="widgets.create.persisted",
    )
```

The read takes its id from the response of the save the test made. A read of a row the
seed created, after a click, is `verified` even when Save never reached the server.

Collection must reject an external plan path or unknown claim. Use repository-relative plan paths so bindings survive across machines.

For a UI-only claim, bind the observed state to a declared assertion too:

```python
ex.expect_visible(
    Target("css", "#notifications:checked"),
    intent="Notifications are enabled",
    assertion_id="assert.notifications.checked",
    claim_id="notifications.enabled",
)
```

Declare that assertion with `oracle: "ui"` in the PlanSpec. A normal unbound
`expect_visible` still checks execution but does not satisfy the required proof
inventory. Missing visibility produces a failed assertion; an unavailable browser
produces an inconclusive one. Do not relabel browser errors as product violations.

## Claim-to-proof review

Before discovery, run the project's readiness contract:

```bash
testence plan prepare specs/widgets-create.md --project . --json
```

Add `--profile <name>` only when `testence.json` declares that profile; a project from
`testence init` has none, and an unknown profile exits 2.

Exit 3 is an actionable blocked result: use its scenario blockers to prepare the target
or narrow the authorized scope. Exit 2 means the PlanSpec or readiness configuration is
invalid. Do not open a browser for blocked scenarios.

When a failed check has a project-owned `fix.argv` recipe and the authorized scope permits
that preparation, rerun with `--apply-fixes`. Testence invokes the arguments without a
shell and rechecks the prerequisite. An applied command is not proof by itself; only the
second check result can move a scenario to `ready`.

For every bound claim, record:

| Question | Required answer |
|---|---|
| What action triggers the outcome? | Intent-bearing Testence step |
| What does the user observe? | Precise semantic UI assertion |
| What independently proves truth? | API, database adapter, network contract, accessibility, visual, or custom oracle |
| Where does the expected value come from? | The PlanSpec assertion's `expected` or the test's own seed, never what discovery or a first run observed |
| How is state isolated? | Run/worker-scoped seed and verified cleanup |
| How does the test fail? | Expected assertion and evidence signal on the negative control |

## Proof sequence

For a reviewed `x-testence-persistence` rule, perform the named click,
bind the visible result and use `ex.verify_state` with a callback returning
the original `testence_api.get_fresh(path)` response on every poll.
Use the reviewed entity parameter in both paths. Keep setup and cleanup
outside the observation. Report a missing write, read or UI result as a gap.
Never replace the read with a dictionary, a prior answer or the write response.

For a reviewed `row_id` rule, use `delete_and_verify_collection_update`
with the exact parent GET and the same typed pytest parameter in both
states. Confirm the top-level `id` and the required field transition.
Keep the visible check separate. Report clipped or ambiguous arrays
as evidence gaps and preserve redaction.

When the server assigns the ID during this attempt, use `row_from`
pointing to the reviewed POST assertion and end DELETE in `/{row.id}`.
Isolate the empty collection. Bind two UI clicks and both visible results.
Check one active row via the original fresh GET after issue. Use that
row's public typed ID in both states of the collection helper. Keep its
pre-click and final GETs. Require one exact collection URL throughout.
Record a gap for a different origin, query, ambiguous list or unrecorded read.

With `transition_from`, bind the initial and final states on the same
target. Perform exactly the reviewed UI steps in between. Keep a separate
fresh read for persistence. Check the CI quality receipt against the
protected UI plan even if each individual assertion passed.

1. Validate the PlanSpec.
2. Run the exact test against the healthy target.
3. Activate a declared defect or safe negative control: a `controls` entry in
   `testence.json` naming the claims it falsifies, applied by the test when the
   `testence_control` fixture names it.
4. Run the same code with `testence run --control <name>` and confirm the expected
   claim fails for the expected reason: `testence inspect <run-dir>` lists each
   targeted claim as `proven`, `stayed_green` or `wrong_reason`. `stayed_green` means
   the test cannot detect the defect; fix the test, never the control.
5. Inspect `run.jsonl` and the bounded pack for plan and claim bindings. Run
   `testence inspect <run-dir> --json`: healthy/restored cases must have verified
   assurance, and intended defect cases violated assurance, with no integrity errors.
   A pytest pass with unverified assurance is incomplete proof.
6. Restore the target and clean seed data.
7. Run the same code green again.

Do not call a test accepted or launch-ready when steps 3–7 were skipped. Report the skipped gate and why.
