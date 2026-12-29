# Reviewing a UI test

Keep actions outside result checks. If Join fails to add a guest,
another click inside `expect_visible` could hide the defect. Testence
rejects this evidence with `nested step inside UI check`. You can group
the action and the observation as two separate steps under `ex.step(...)`.
The same rule applies to `expect_together` snapshots.

Start with `run_status` and `integrity_errors`. With `--dist each`,
every worker runs the same cases. If a worker ledger disappears,
the remaining workers may cover every variant even with `not_run = 0`.
On `run: incomplete xdist each worker evidence`, reconcile worker ledgers
with the manifest and check `ci evaluate --quality assurance`.
The code `each_count` means the worker inventory count could not
be verified. This is a run-level issue. Assign a missing variant to
a worker only if you have evidence of that worker's selection.

On `run: inconsistent pytest retry evidence`, check the attempt history
of each worker separately. A final success with `retries=1` requires a
matching failed or broken attempt marked for retry on the same worker.
Check the sequence even if every surviving result says `verified`.
If the worker moved on to another test before finishing a retry,
look for `incomplete_retry`. A started chain may lack a final outcome.
Only missing copies count towards `not_run`. A later success of the
same variant cannot complete that interrupted chain.

For a write after `test.end`, check the original attempt, including
earlier attempts folded into a rerun. On `test API write without a matching active worker attempt`,
check that background work finishes before the attempt closes.
If `test.start` is missing, check the collection, variant, plan ID and
digest. Never assign that write to the next test on the worker.

For `test API write does not match the active UI attempt`, locate
`test.start` and `test.end` for the same `worker`. Between those events,
each `api.request` other than GET, HEAD or OPTIONS must carry the active
attempt's `proof_id`. This includes setup inside that attempt. Fix the
client binding in the fixture and record a new run. Do not edit the
ledger or move the request to another test. Independent `--ui-plan`
review detects this error even when pytest reports `passed`.

With `--ui-plan` and an `actions` list, review also covers the interval
from the start of the first matching action to the result check. With
`actions_after` or `transition_from`, it starts as soon as the earlier
successful check ends. A recorded test client request in this interval
fails review unless it uses GET, HEAD or OPTIONS. This includes a POST
between a real click and a page reload, even if the screen and a fresh
read both show the expected values. Set up data before the interval.
The rule applies within one attempt, across browser contexts.
For `api.request #3 in attempt`, count all `api.request` events with
that attempt's `proof_id` from one, including setup and reads. The
number points to the first disallowed request in the interval.

Keep the plan under separate review. Comparing two runs cannot detect
the same substitution in both. Unrecorded clients and writes disguised
as reads remain outside this check. For a required server-side change
use a persistence rule and a fresh independent read as well.

Since S8-272 a test client request inside a bound UI check invalidates
the evidence unless its method is GET, HEAD or OPTIONS. An unknown
method invalidates the check too. For a simultaneous read, the whole
group loses its proof. The page's own network traffic is separate.
Prepare data before the reviewed sequence and keep the independent
read of the result. A skipped, aborted or not_run scenario fails plan
review even if all observations are present.

## Checking a stored change

For `unverified persistence` with `missing matching oracle`, follow the
write ID within the attempt. The `oracle` and `assertion` must both
identify an API check. The boolean `ok` must agree with the outcome.
Compare the links, expected state and actual result including nested
types. A missing result differs from an explicit JSON null. Fix the
recorder or binding and rerun. Keep the independent `--ui-plan` review.
A valid save and read can still follow a click on the wrong screen.

For `inconsistent stability window`, look at `oracle.observation`.
On a successful window, `stable_reads` counts consecutive matches in
the final sequence. `stable_ms` spans the first and last such samples.
There must be at least three matches spanning at least `stability_ms`.
A read error or mismatch breaks the sequence. Older ledgers have only
total attempts and elapsed time. Rerun to check the sequence itself.

## Correlating actions across devices

Call `ex.record_browser_context()` before the first observed action in a
multi-device test. It returns an opaque ID and enables `browser_context`
on subsequent typed operations in this `Actions` instance. Use the same
instance across engine switches. For example, collect the current ID on
both sides of a form submission with `ex.note("begin form",
browser_context=ex.record_browser_context())` and an equivalent end note.
Require both notes and both edges of the completed click to agree. Check
that independent devices use distinct IDs within the same attempt.

An ID follows an engine instance. Tabs on that engine share it. A new
`Actions` instance starts a separate mapping. Earlier operations cannot
be labeled retroactively. A note alone cannot prove a gesture, a network
response, an authenticated identity or a visible change. Keep those
checks separate and never copy form values into notes.

### Bind actions to earlier observations

For a multi-device flow, call `ex.record_browser_context()` before
the first observation. In the reviewed `x-testence-ui` rule, name an
earlier required UI assertion with its own rule using `context_from`.
The result and each action inherit that engine. Override an individual
action when another participant must perform it. For example, after a
cancelled offer, the operator sends a new offer and the guest rejects it.

```json
{
  "check": "expect_text",
  "target": "testid='guest-status'",
  "context_from": "guest.card",
  "actions_after": "operator.cancelled",
  "actions": [
    {"method": "click", "target": "testid='send'", "context_from": "operator.ready"},
    {"method": "click", "target": "testid='reject'"}
  ]
}
```

The example is one result rule. Define the three referenced assertions
and review the exact final text in the same scenario. Use one reference
per participant within a rule. Different references in `context_from`
require different engines. Each source must pass in the same attempt
before its assigned action. `actions_after` limits the whole sequence
to the current operation, even when a previous operation used the same
button. It does not identify a participant. Pin the window of the
cancellation separately if needed.

A rule with only a result can also use `context_from`. Grouped checks
and strict transitions retain their single-engine action constraint.
Use `ci evaluate --quality-mode assurance --ui-plan ...` to enforce the reviewed
rules. An execution result alone does not establish that the check ran
on the intended device.

## Check the contents of an HTML table

Use `expect_table` for a nonempty result where sorting may change. The
reviewed plan supplies the expected cells. Each occurrence counts. In this
example two rows for the same employee must survive a new assignment.
The required UI assertion `active` belongs to `launch`. Omit the separate
free-text `expected` field. The plan must also declare the earlier required
UI check `draft` in the same scenario.

```json
{
  "x-testence-ui": {
    "active": {
      "check": "expect_table",
      "target": "css='section.progress table'",
      "columns": [1, 2, 4],
      "rows": [
        ["Sam", "Done", "1 / 1"],
        ["Sam", "Learning", "1 / 3"],
        ["Sam", "New", "0 / 1"]
      ],
      "actions_after": "draft",
      "actions": [{"method": "click", "target": "css='button.launch'"}]
    }
  }
}
```

```python
ex.click(Target("css", "button.launch"))
ex.expect_table(Target("css", "section.progress table"), assertion_id="active", claim_id="launch")
```

Use a simple CSS path to a single table. Columns are distinct, one-based
cell positions. Each poll checks the entire body in one synchronous sample.
The header and footer are excluded. Selected cells must have visible text.
Comparison trims outer whitespace and preserves case and internal spacing.
A hidden row or table copy cannot satisfy the check. Body spans, nested
tables in selected cells, positional selectors and empty expectations are
unsupported. Use a separate approved empty-state check for zero results.

This checks the rendered body only. Check pagination totals, persistence
and any separate roles independently. The assertion records counts and a
digest. The selector receives the expected data. Use synthetic values.
Browser traces, screenshots and other artifacts can contain page content.

## Checking properties of a single card

For the `within` form of `expect_together`, use one unique outer row. A CSS row can be a
simple tag, ID or class combination such as `article.action`, optionally
with one icon selector such as `.action:has(svg.cloud)`. Child CSS
selectors must be simple. Position, lists and text filters can conceal
duplicates or couple row selection to the text being checked. Review
the identity separately from order. For example, check the exact title
and hint together in the unique card with a cloud icon, then verify the
icon in the first position and the names of the remaining cards.
Duplicate matching cards, including hidden copies, invalidate the group.
The plan validator rejects unsupported CSS before replay.

For a [single-entry list](agent-workflow.md#check-a-heading-and-a-single-list-entry-together),
require an unfiltered count of one and at least one exact text within that
entry. A heading outside the entry can share its deadline. Record the count
under its own required ID. Test an empty second entry, a hidden copy,
a field outside the list and fields that never agree in the same frame.
Keep the action that opens the list and any independent record read.

For [simultaneous headings](agent-workflow.md#check-headings-on-the-same-screen),
check the accessible name and visible text independently. Try a visible
duplicate, a label that conceals different text, and alternating screens
where the headings never coexist. Preserve the required IDs and the
initiating action for every check. Never group a subtotal and a total
separated by a quantity change.

## Following a change through the UI

Write down the actor, initial state, gesture, visible change and any durable
effect. Give each required check a separate assertion ID. For Save, review
the following evidence.

| Requirement | Check | Common false positive |
|---|---|---|
| A new record | Unique seed and initial fresh GET returning 404 | An existing row with the same name |
| A user saves | Fill the form and click Save in its region | Calling POST from the test, clicking another button |
| The result is visible | Pending changes to exactly Saved on that form | A static heading, HTTP 201, comparing two dictionaries |
| Data persists | Fresh independent read of that entity against the seed | POST body, cache or screenshot |
| Checks detect defects | Break display and storage separately, inspect failed IDs, restore | Counting an unrelated browser timeout |

A person approves the expected results. Ask about ambiguous outcomes. For a denial,
check both the message and any required absence of side effects. Keep seeds isolated,
clean up on failure and never repeat an interaction after an error.

For a text result, target the smallest stable region that displays the
message. In Playwright, `expect_text` also checks text layout and rejects
hidden text or text under a fully transparent ancestor. It still matches
the underlying text before CSS case transformations. It does not establish
viewport position, contrast, clipping or freedom from overlays. If those
matter, add an appropriate visual check. Replay older text checks to obtain
this evidence. Reopening an old report cannot inspect the original page.

For enabled and disabled controls, bind `expect_enabled` or `expect_disabled`
with both IDs. Testence waits for visibility before checking the state and
checks visibility again afterwards. An immediate extra `expect_visible`
on the same target can duplicate the wait, including a full timeout on a
missing control. Keep any separate required visibility assertion and any
check of a different moment, such as before a click. An unbound state
check alone does not establish visibility.

## Check the right row after an update

By default, `expect_text` searches a collection for a single text match.
Two copies of the report can show Pending and Ready. Only one matches
Ready. When the result belongs to one record, use `unique=True` and
put the row in `within`. Playwright checks the rendered text, target
and every declared scope in the same selector query. A later visibility
check alone can miss a conflicting copy that disappears between reads.

An internal space supplied only by a hidden child cannot join two
visible words. With `Order<i hidden> </i>saved`, a check for
`Order saved` must fail even when the container is visible. This applies
to exact and substring checks and to text fields in a grouped row.
Outer whitespace is still trimmed. The original content filter also
applies, so removing hidden text does not create a new candidate.

At a soft wrap, a single ordinary space between inline words can have
zero width. For horizontal text the selector can confirm it from the
two lines and the parent's rendered spelling in the same sample.
Keep an internal nonbreaking space (`\u00a0`) in exact expectations,
including `unique=True`. Substring checks still normalize whitespace.

Prefer a stable role, label or test ID. On a large flat list with one
unique heading per row, you can also start at the exact heading and
select its nearest enclosing list item. Use an isolated region, re-resolve
the targets after updates and check the heading itself. For example,
given a known report label and the corresponding IDs in the plan,

```python
heading = '.history li strong:text-is("#42 · XLSX")'
row = Target("css", f"{heading} >> xpath=ancestor::li[1]")
status = Target("css", ".status-pill", within=row)
ex.expect_text(status, "Ready", unique=True, assertion_id="ready", claim_id="state")
ex.expect_visible(row, assertion_id="one-row", claim_id="identity")
ex.expect_visible(status, assertion_id="one-state", claim_id="state")
ex.expect_text(Target("css", "strong", within=row), "#42 · XLSX",
               assertion_id="after", claim_id="identity")
```

To make this mandatory, add `"unique": true` to the corresponding
`expect_text` rule under `x-testence-ui` in the reviewed plan. The
bound call then requires uniqueness even with `unique=False`. A pinned
plan rejects an older ordinary text proof. Keep all separate visibility
requirements. Uniqueness alone says nothing about an ancestor's layout.

The check stops as inconclusive on a second match of any declared
target, even a hidden node matched by CSS. Depth 0 means the field,
1 its immediate scope, and so on. It cannot see elements excluded by
the selector itself. Avoid filtering by the desired status, combining
row and status into one selector, or selecting a row by position.
`Target.nth` is rejected. This is a point-in-time check.

`[1]` selects the nearest ancestor for each heading. It must never pick
the first of several matching reports. Check the DOM structure first.
Avoid this pattern for nested lists, portals and shadow boundaries.
Keep the initial state, user action and independent persistence checks.
The [synthetic comparison](../audits/2026-12-21/visibility-window/rows.md)
shows why the extra traversal may cost more on small lists.

## Bind the result

This fragment follows form entry. The test has reserved a unique `path` and
checked that the record and Saved message are absent. For server-assigned IDs
bind the read to the save response, for example via `save_and_verify_state`.

```python
ex.click(Target("role", "button", name="Save"))
ex.expect_text(Target("testid", "message"), "Saved",
               assertion_id="a.visible", claim_id="visible")
ex.verify_state("persisted note", lambda: testence_api.get_fresh(path),
                ExpectedState.fields("note", {"name": seed.name}),
                assertion_id="a.stored", claim_id="stored")
```

Declare required PlanSpec assertions with `oracle` set to `ui` and `api` respectively.
Set the first `expected` to `Saved`. The second value comes from the test seed.
Supply both `claim_id` and `assertion_id`.

Testence matches a UI observation to its DSL step in the same attempt. Supported
checks are `expect_text`, `expect_visible`, `expect_enabled`, `expect_disabled`, `expect_value` and
`expect_screenshot` with an accepted baseline. Bound button state checks also
require visibility. With `verify(..., oracle_kind="ui")`, pytest may pass while
assurance is `unverified` and quality exits 10. Replay old UI runs to produce
fresh evidence. Standalone API tests can still run without a browser.

## Compare generated IDs within an attempt

The server may assign different IDs to the baseline and the negative
control. In both attempts require that the fresh read returns the exact
record created by that attempt's UI action. For an endpoint with positive
integer IDs, capture `created_id` from the form's save response. The
following is an alternative implementation of the storage check above.
Keep the visible confirmation and the required plan binding.

```python
def same_id(created, observed):
    if type(created) is not int or created <= 0:
        raise ValueError("Invalid creation receipt")
    return type(observed) is int and observed == created


fresh = testence_api.get_fresh(f"/notes/{created_id}")
fresh.raise_for_status()
ex.verify(
    "saved note identity and content",
    {"same_note": True, "name": seed.name},
    {"same_note": same_id(created_id, fresh.json["id"]), "name": fresh.json["name"]},
    claim_id="stored",
    assertion_id="a.stored",
)
```

Keep the comparator strict. Never infer the expected ID from the read
being checked. Reject a missing or invalid receipt. For a list also check
the number of matches. For versioned data compare both parent and version
IDs. Include a control that returns a different row with identical content.

## Require coverage in CI

Protect the reviewed plan and CI command separately. The test binds a copy
in its project. Pass the file from a protected revision as `REVIEWED`.
Evaluate the entire UI plan in one run with the actual pytest exit code.

```bash
testence ci evaluate "$RUN" --run-id "$ID" --test-exit "$EXIT" --quality-mode assurance --ui-plan "$REVIEWED" -o receipt.json --json
```

With this flag, `assurance` and `proven` require a matching project and plan
digest, every scenario, a required UI check per scenario and every required
assertion per executed variant. UI proof requires a built-in engine. Omitting
a scenario or replacing UI with API fails quality. The receipt includes
`quality.ui_plan`. The `proven` mode still needs negative controls.

When plan review reports errors, read `quality.ui_plan.diagnostics`.
Its `counts` partition those messages. `recorded_failure` means a bound
assertion reported failure. `prerequisite` means an earlier success
required by `actions_after` or `transition_from` could not be established.
`missing_action` means a required gesture could not be confirmed in
order. Remaining messages count as `other`. One assertion can have both
a recorded failure and a missing action. These counts do not measure
the number of product defects.

If a gesture has no closing event, review can report both `unclosed UI step`
and the missing ordered action. Both messages count as `other`. The latter
helps locate the incomplete gesture. Checks in the broken sequence cannot
establish UI proof or qualify a negative control.

In `findings`, use `first_in_attempt` for the first failed assertion in
event order. It may be absent when that failure cannot be identified
reliably. For a dependent check, `requires` names its prerequisite.
`requires_error_number` links to an earlier recorded failure in the
same attempt when available. Both this number and `error_number` start
at 1 within the plan. Look up `quality.errors[error_offset + number - 1]`.
Plan order can differ from execution order. The original messages and
exit codes remain authoritative.

Each recorded attempt must have its own result. The reviewer compares the
report with the recorded variants, checks each required declaration against
the plan and binds UI observations and linked reads to the same attempt.
A repeated assertion ID or a second variant borrowing the first one's result
fails review. An earlier failed attempt may appear under its final result.

When multiple results have the same sanitized test name, a message in
`quality.errors` can include a reference such as `[gw3:37]`. In that run,
find the `test.end` event with `seq` 37 in `run-gw3.jsonl`. For
`[controller:37]`, use `run.jsonl`. Follow its `proof_id` to the steps
and assertions for that attempt. These references use the sequence within
one ledger. The merged report has a different order. Synthetic outcomes,
legacy records and ambiguous matches retain the original label.

If the run reports [`pytest_proof`](evidence-schema.md), the proof ID in
the recording cannot reliably identify the attempt. Compare the worker's
start and end with the run, case, variant and attempt IDs. Investigate the
writer before accepting evidence from that run. Replacing the ID in the
report cannot restore the original binding.

To detect a variant missing from every run, keep a separate [reviewed
inventory](ci.md) and use `--variant-inventory` with `--quality-mode proven`.
Derive the expected variants from the agreed cases before running tests.
`--require-variant-proof` alone only covers variants present in the evidence.

To catch a check on an unrelated element, add a rule for each important result
at the PlanSpec root. Here the click must precede the text check.

```json
{
  "x-testence-ui": {
    "a.visible": {
      "check": "expect_text",
      "target": "testid='message'",
      "actions": [{"method": "click", "target": "role='button' name='Save'"}]
    }
  }
}
```

A rule for `role='button'` leaves the accessible name unrestricted.
`Target("role", "button", name="")` produces `role='button' name=''`,
which selects an empty accessible name with exact matching. Playwright
filters by name before applying `nth`, including inside `within`.
Older logs could record both targets identically. For affected scenarios,
review the intended target against the approved plan and replay with fresh
fingerprints.

Use `Target.describe()` strings. Actions support ordered `fill`, `click`, `select` and `upload`
with intervening steps allowed. The five DOM checks above are supported.
Text must be exact and match the plan's `expected` when supplied. Without
a rule the gate checks coverage and provenance, leaving target choice to review.

For a file picker, put `{"method":"upload","target":"testid='picker'"}`
before the submit click in `actions`. Require `actions_after` or
`transition_from` pointing to an earlier UI check. For each new submission,
use the previous result as its boundary. The earlier check, file selection
and result must share a browser context. Require exactly one successful,
nonempty selection per reviewed picker in that window. Clearing a picker
with `ex.upload(picker, [])` or selecting twice invalidates it. The rule
identifies the picker by its declared target. Use the same locator consistently.
Keep the visible check and a fresh independent download against seeded content.
A successful selection alone cannot establish which bytes reached the server.

For a native dropdown, require the selection method explicitly. For example,
`{"method":"select","by":"label","target":"role='combobox' name='Time'"}`
requires `ex.select(time, label="Noon")` to dispatch by label. Use
`"by":"value"` for the value argument. A recorded choice by value cannot
replace a choice by label even when the displayed option is identical.
The operation records the mode and completion only. Pin the visible result
separately, for example with an exact `expect_value` for a public value.
Use `actions_after` for repeated forms and `context_from` for separate
windows. Older ledgers without these operation records require a fresh
replay. Keep private options out of custom intents, targets and expected
values. Page captures and original browser exceptions can contain page text.

For a native locator on Playwright Python 1.62.0, Testence sends a
value-only filter to the driver. This keeps another option's label from
matching the requested value. Other versions, wrapped locators and missing
channel support use the public binding, which may match a label first.
Testence always checks the list of returned values and fails a mismatch
without retrying. The page may already have received `input` and `change`
on the compatibility path. A value alone cannot distinguish options that
share it. Use isolated data and verify the stored result on autosaving forms.

For repeated edits, require another action after the previous result.
For example, add this entry beside `a.visible` in the reviewed rules when the
plan requires a second save and a second visible confirmation.

```json
{
  "a.second": {
    "check": "expect_text",
    "target": "testid='message'",
    "actions_after": "a.visible",
    "actions": [
      {"method": "fill", "target": "role='textbox' name='Order'"},
      {"method": "click", "target": "role='button' name='Save'"}
    ]
  }
}
```

`actions_after` names a required UI assertion in the same scenario.
Its successful check must finish before the first listed action starts.
Every action must finish before the next one and before the result check,
all within the same attempt. An empty action list, a cycle or an API
assertion as a boundary is invalid. Without a boundary one action can
support several results, such as a changed row and a changed total.
Changing a reviewed plan requires approval and fresh evidence.

Every bound UI check also excludes recorded test client writes between
its step start and end, even without an approved action list. Only GET,
HEAD and OPTIONS are allowed. A write invalidates every observation of
the same simultaneous snapshot. A skipped, aborted or unexecuted attempt
cannot cover a reviewed scenario even if observations were recorded.

A test client write inside `click`, `click_with`, `fill` or `upload`
invalidates assurance for a UI attempt even without an approved action
list. Observations remain recorded. Each required action needs an explicit
empty `weakenings` list, an integer zero for `children` and no intervening
step boundaries. The reviewed interval still determines how to treat
setup before a gesture and separate API checks afterwards.

For every reviewed list of actions, only GET, HEAD and OPTIONS are
accepted from the recorded test API client during the action interval.
With `actions_after` or `transition_from` the interval starts when the
earlier UI check finishes. Otherwise it starts with the first matched action.
It includes the result check through completion. Keep setup outside this
interval, including read-only POSTs. Use an explicit boundary to cover
the time before the first gesture. Browser traffic is separate.

A failed visible check keeps its original error. If the check belongs
to the approved browser step and the action window is known, the report
also identifies a missing ordered action. A missing observation, an
unconfirmed context or a failed prerequisite cannot establish that window.
A missing action in the evidence alone does not establish a product defect.

This catches omissions and substitutions in a trusted runner. It cannot prove
causality, seed provenance or absence of other requests. The check cannot
see unrecorded clients or detect side effects of GET. Code with write access
to the interpreter or ledger can forge events. Review fixtures and protect CI.

## Prove a save

Keep the `a.visible` rule above. Add this sibling at the plan root for a
required API assertion `a.stored` in the same scenario. Use a protected
`--ui-plan` so removing the declaration also fails CI.

```json
{
  "x-testence-persistence": {
    "a.stored": {
      "ui": "a.visible", "method": "POST",
      "write": "/api/save/{variant}", "read": "/api/state/{variant}"
    }
  }
}
```

```python
from testence.oracle import ExpectedState

ex.click(Target("role", "button", name="Save"))
ex.expect_text(Target("testid", "message"), "Saved",
               assertion_id="a.visible", claim_id="visible")
ex.verify_state(
    "stored", lambda: testence_api.get_fresh(f"/api/state/{variant}"),
    ExpectedState.fields("persisted", {"stored": True}),
    assertion_id="a.stored", claim_id="stored",
)
```

Set `api_prefix` to cover the browser request. Exactly one successful,
unmocked POST, PUT, PATCH or DELETE on the reviewed path must start during
the final click. Each poll must return its own original, unmodified
`get_fresh` response without redirects. A copied or cached response leaves
the assertion unverified even if the test passes.

From the start of the reviewed click until both the visible check and
the last fresh read have finished, limit recorded test client calls to
`GET`, `HEAD` and `OPTIONS`. A write to any path during this interval
leaves persistence unverified, even after the page shows success.
Prepare fixtures before the reviewed actions and clean up after both checks.

Use fixed paths or the same named pytest parameters in both paths.
Use plain integer or string segments on the configured base URL. Query
strings, generated IDs and deferred writes outside the click are unsupported.
This checks provenance. Keep negative controls for wrong values and UI
messages that were already visible before the click.

### Prove a revocation in a list

For a DELETE 204 that retains a record, use a reviewed `row_id` rule.
Bind `a.visible` to the actual confirmation click and visible result.
Use the [collection helper](testing-a-feature.md) with the matching
claim and assertion IDs from this plan.

```json
{
  "x-testence-persistence": {
    "a.stored": {
      "ui": "a.visible",
      "method": "DELETE",
      "write": "/api/shops/{shop}/passes/{pass_id}",
      "read": "/api/shops/{shop}/passes",
      "row_id": "pass_id"
    }
  }
}
```

`row_id` names a separate pytest parameter for the last path segment.
The GET path must equal the parent template exactly. Supply the same
typed `pass_id` as `entity_id` in both states. Each fresh GET must
return a JSON array with a unique matching top-level `id`. An initial
read without a recorder blocks the click. Clipped lists or a transition
hidden by masking cannot verify the result. Keep redaction enabled.
Review the expected fields separately. An unrelated field can also change.

### ID assigned during the same test

For an isolated, initially empty collection, use `row_from` in place of
`row_id`. The reference names the required API assertion after Issue.
Give Issue and Revoke distinct visible results with their own reviewed
clicks in `x-testence-ui`. Keep both pairs of checks in the same scenario.

```json
{
  "x-testence-persistence": {
    "a.issued": {
      "ui": "a.active", "method": "POST",
      "write": "/api/grants/{shop}", "read": "/api/grants/{shop}"
    },
    "a.stored": {
      "ui": "a.visible", "method": "DELETE", "row_from": "a.issued",
      "write": "/api/grants/{shop}/{row.id}", "read": "/api/grants/{shop}"
    }
  }
}
```

After the Issue click and visible result, use `issued = ex.verify_state(...)`
with the original `testence_api.get_fresh` response. Check that the only
row is active. Pass `issued.actual[0]["id"]` unchanged into both states
of `delete_and_verify_collection_update`. Keep the fresh pre-click GET.
Check the visible result of Revoke separately. The source must be a
recorded 200 JSON array with one public string or integer ID. Keep the
same origin and collection path without query parameters throughout.
This proves continuity of the ID. Establish an empty seed separately
to exclude an existing pass. See [the complete example](../../bench/issued_row_proof.py).

## Verify a field after saving

After reloading, check the exact value and the visibility of one control
in a single observation. Keep a fresh independent read for persistence.

```python
ex.expect_value(Target("testid", "days"), "14",
                assertion_id="a.days", claim_id="retention")
```

For a reviewed rule set `a.days` to
`{"check":"expect_value","target":"testid='days'"}` in `x-testence-ui`
and set the assertion's `expected` to the nonempty string `"14"`. Use
only public examples since expectations appear in the plan and run declaration.
Playwright checks the native value of an input, textarea or single select
(the option value can differ from its label). A hidden or ambiguous match
cannot pass. Supply both IDs together.
Omit both for the original unbound value check without visibility proof.

The bound check omits field values from the assertion and wait log, suppresses
failure previews and clears fingerprint text. Keep secrets out of selectors,
labels and intents. Screenshots, traces and other steps have separate policies.

## Require a visible change

To rule out a pre-existing success message, require both UI claims
`ready` and `visible` on the same scenario. Set the exact plan expectations
for `a.ready` and `a.visible` to `Pending` and `Saved`. Use this sequence
for the UI part of the save above. Keep the independent read after it.

```json
{
  "x-testence-ui": {
    "a.ready": {"check": "expect_text", "target": "testid='message'"},
    "a.visible": {
      "check": "expect_text", "target": "testid='message'",
      "transition_from": "a.ready",
      "actions": [{"method": "click", "target": "role='button' name='Save'"}]
    }
  }
}
```

```python
message = Target("testid", "message")
ex.expect_text(message, "Pending", assertion_id="a.ready", claim_id="ready")
ex.click(Target("role", "button", name="Save"))
ex.expect_text(message, "Saved", assertion_id="a.visible", claim_id="visible")
```

With a protected `--ui-plan`, CI requires the listed steps in order with
no additional UI step in the interval. A second click, navigation, a
nested custom step or native interaction breaks the transition. API reads
and notes can occur between steps. Errors name the variant, final assertion
and unexpected step ID when available. Check the CI quality exit code even
when the attempt is verified.

Both checks must target the same locator. Use distinct exact texts, two
distinct nonempty values with `expect_value` and reviewed rules, or
opposite `expect_enabled` and `expect_disabled` states. For the latter the
optional plan expectations are `enabled` and `disabled`. The initial check
needs no action of its own. Use a fresh initial assertion per transition.
Choose one of `actions_after` and `transition_from` per rule. The former
allows intervening steps. Neither proves causality or continuous DOM identity.

## Prepare cases on the same screen

Use `batch_case` rows from `plan skeleton` for `group.json`. Configure scenario
checks in `extra.readiness` and the needed `oracle_adapters` first. Use
`seed_assertions` only for assertion IDs whose values come from the test seed
and have no `expected` in the plan.

```json
{
  "screen": "/login", "role": "guest", "state": "empty", "build": "demo-1",
  "marker": "login-form",
  "cases": [
    {"case_id": "allow", "node": "tests/test_login.py::test_allow",
     "precondition": "active account", "cleanup": "remove account",
     "actions": [{"role": "button", "name": "Enter"}]},
    {"case_id": "deny", "node": "tests/test_login.py::test_deny",
     "precondition": "locked account", "cleanup": "remove account",
     "actions": [{"role": "button", "name": "Enter"}]}
  ]
}
```

```bash
testence plan batch login.json --group group.json --project . --json > first.json
testence plan batch login.json --group group.json --project . --previous first.json --json
```

Role, state and build are author declarations. Select login with `--profile`.
The command checks the final URL, optional unique visible test ID `marker`
and exact accessible names of buttons and textboxes on the initial screen.
Resolve duplicates by explicitly scoping the action. Never guess by position.

For example, declare `{"role":"button","name":"Open","within":{"role":"main"}}`.
Use one container by `testid` or role with an optional exact name. Supported
roles are `main`, `region`, `dialog`, `form`, `group`, `row`, `listitem`,
`navigation` and `complementary`. Both the container (`scope_probe`) and the
control inside it must be unique and visible. A group can probe up to 200
distinct addresses including containers.

List gestures in order, including repeated ones. Buttons default to `click`
and textboxes to `fill`. Set `"method":"click"` to click a textbox. The
command compares these with the methods and exact targets in `x-testence-ui`.
An address can be usable while the case is blocked, for example when it
points to Cancel instead of Save. For later screens, follow up on the
outstanding addresses in `questions` with live discovery. Keep the approved
plan intact. Only replay can confirm the action boundaries and the result.

Exit 0 means ready to author, 3 indicates blocked rows, 2 indicates invalid
input or preparation error. Read `questions`, `missing_oracles`, `blockers`
and `debug_argv`. The map lists up to 200 elements. The command never imports
or rewrites tests. Resume compares file hashes and probes addresses afresh.
Start without `--previous` after changing group, profile, base URL or plan.
Run and prove each case independently.
