# Testing a UI feature with Testence

This guide describes a product-neutral workflow for turning a behaviour claim into a
fast, maintainable UI test.

## 1. State the claim

Write one sentence with a subject, action and observable result:

> When an authenticated user submits a valid widget, the new widget appears in the
> collection and the API returns the same values.

Split independent claims into independent tests. A create/edit/delete journey is
useful as a smoke flow, but it is a poor regression unit: later assertions depend on
all earlier actions, parallelism is impossible and a single failure hides the rest.

For each claim record:

| field | question |
|---|---|
| precondition | what state must exist before the interaction? |
| UI address | which role, label or stable test id identifies the control? |
| oracle | what independent observation proves the result? |
| mutation | does the test create or change shared data? |
| cleanup | how is created data identified and removed? |

Capture this in a PlanSpec before opening the browser. The file contains human context
plus exactly one machine-readable `testence-planspec` block; see
`examples/specs/target-page.md` for a minimal working example. Validate the contract
immediately:

```bash
testence plan validate specs/widgets-create.md --json
```

## 2. Discover the surface

Use the browser and accessibility tree to verify routes, roles and accessible names
before writing selectors. Prefer, in order:

1. role plus accessible name;
2. label or placeholder;
3. a stable configured test-id attribute;
4. CSS only when the application exposes no semantic address.

Do not infer an API contract from the rendered page. Read the documented API or a
public schema, and keep application-specific selectors in a project `ActionMap`
rather than in the framework package.

### Find the API check the run already implies

Once a first version of the test has run, ask the run what the application sent:

```bash
testence oracle suggest runs/r-local
```

For eligible 2xx writes, review the suggested read, fields and draft
`save_and_verify_state(...)` call. Use `--json` to see the variant and attempt.
Mocked writes are excluded. In older logs a route event can rule out the entire
attempt. Confirm any remaining legacy hints on an unmocked run.

`read_source=traffic` requires an unmocked GET with status 200 on the same origin
and exact path, started after the write started and before the next write.
Query-dependent routes need manual review. Even a strong match only identifies
a possible endpoint. Bind the actual control and seeded values, verify the visible
result of that click and read the authoritative state afresh. For a create without
an id, match a unique seed in the collection. For a deletion by id, review
`ExpectedState.absent(...)`.

The run records paths with identifiers templated and the keys of each body, never values.
Request and response keys need `"capture_policy": {"network_bodies": true}` for an
application with synthetic data ([configuration](configuration.md#evidence-capture-policy));
without it the endpoints are still found and the output says what is missing.

## 3. Seed through the API

Create preconditions through a project `SeedAdapter` or the shared-session
`ApiClient`. Drive a precondition through the UI only when that UI flow is the claim
under test.

Every created record should carry a run- and worker-scoped marker. A safe fixture:

- removes only records carrying its own marker;
- verifies cleanup instead of swallowing errors;
- respects dependency order;
- reports leftovers as test infrastructure failures.

Read-only tests are preferred on shared environments. Mutating tests should use an
isolated tenant or ephemeral environment when possible.

## 4. Drive intent, not implementation

Keep the test small and readable:

```python
import pytest

from testence.oracle import ExpectedState, RequestExpectation, save_and_verify_state


@pytest.mark.testence(
    plan="specs/widgets-create.md",
    claims=["widgets.create.persisted"],
)
def test_created_widget_is_visible(ex, testence_api, widget_seed):
    widget = widget_seed.valid()

    ex.goto("/widgets", intent="open the widget collection")
    ex.click(CREATE_BUTTON, intent="start creating a widget")
    ex.fill(NAME_FIELD, widget.name, intent="name the widget")
    save_and_verify_state(
        ex,
        SAVE_BUTTON,
        name="created widget",
        request=RequestExpectation("/api/widgets", "POST"),
        read=lambda created: testence_api.get_fresh(f"/api/widgets/{created['id']}"),
        expected=lambda created: ExpectedState.fields(
            "the widget is persisted", {"name": widget.name}, entity_id=created["id"]
        ),
        assertion_id="assert.widget.persisted",
        claim_id="widgets.create.persisted",
    )
    ex.expect_text(ROW_NAME, widget.name, intent="show the created widget")
```

`save_and_verify_state` clicks Save once and reads the widget whose id came back in
that save's response. A read of an id the test chose before the click can only find
a row that already existed, and is `verified` even when Save never reached the server;
`ex.verify_state` proves a state, not which action caused it.

With `x-testence-persistence`, the reviewed click binds a single original
browser request at its position in the capture log. The Playwright response
wait includes page preparation, delivery and filtering. A late status or a
value-equal copy cannot confirm the write. A timeout or abort produces a
single failed wait with its elapsed time. Inspect the persistence error on
the assertion even when a separate `ex.verify_state` read passed. With
`save_and_verify_state` an unconfirmed response stops the helper before
it can choose an entity to read.

Avoid arbitrary sleeps. Wait for the state that matters: a request, response,
visible value, row count or application-specific readiness signal.

For React/SPAs, do not add a global `networkidle` wait after every action. Polling and
streams may make it consume the full timeout even when the outcome is ready. Declare the
mutation signal when using the oracle helper; Testence scopes the completed response to
the save click and then reads the independent oracle:

```python
save_and_verify(
    ex,
    SAVE_BUTTON,
    name="widget",
    ui_view=read_widget_from_ui,
    api_view=read_widget_from_api,
    expect_request="/api/widgets",
)
```

For a persisted business state, bind the mutation more narrowly and poll an
authoritative cache-bypassing read. The mutation is executed once; only GET reads are
repeated. `minimum_revision` rejects a stale value that happens to agree with the UI,
and `stability_ms` catches a commit that is rolled back shortly afterwards:

```python
from testence.oracle import ExpectedState, RequestExpectation, save_and_verify_state

save_and_verify_state(
    ex,
    SAVE_BUTTON,
    name="widget",
    request=RequestExpectation(
        "/api/widgets",
        "POST",
        origin=settings.base_url,
        correlation_id=widget.run_marker,
    ),
    read=lambda: testence_api.get_fresh(f"/api/widgets/{widget.id}"),
    expected=ExpectedState(
        "the created widget remains persisted",
        lambda body: body["name"] == widget.name and body["state"] == "saved",
        entity_id=widget.id,
        correlation_id=widget.run_marker,
        minimum_revision=widget.expected_revision,
        stability_ms=500,
    ),
    assertion_id="assert.widget.persisted",
    claim_id="widgets.create.persisted",
)
```

The request expectation can additionally name a GraphQL operation or a custom record
predicate. Empty/non-JSON/HTML and 401/403/404/500 oracle responses are
`inconclusive`; a valid stale, wrong-entity, wrong-role or rolled-back state is a failed
assertion. Negative claims use a negative predicate plus `stability_ms` as their
observation window. A window passes only when it is observed inside `deadline_ms` and
at least one matching read falls between its first and last, so `stability_ms` must be
shorter than `deadline_ms`; a window the deadline cannot hold raises `ValueError`
before the mutation is sent.

After two matches Testence can shorten the last `poll_ms` pause
to start a closing read at the end of the window. That read is
mandatory and must finish within `deadline_ms`. Allow time for the
response and scheduling delays. For a 180 ms window, a 40 ms poll
interval and instant responses, reads fall at 0, 40, 80, 120, 160 and
180 ms.

A deletion is proved with `ExpectedState.absent("the widget is deleted")`: a 404 that
is not an HTML page and an empty JSON value (`[]`, `{}`, `null`) are then the
observation, and a record that is still there is a failed assertion. A 401/403, an HTML
page and a non-JSON body stay `inconclusive`, so "not logged in" never passes for
"gone".

If the item endpoint returns 204 on DELETE and also supports GET,
check the transition for a seeded item. Bind the visible assertion to
the reviewed UI claim when using a plan.

```python
from testence.oracle import ExpectedState, RequestExpectation, delete_and_verify_absence

path = f"/api/shops/{shop_id}/widgets/{entity_id}"
delete_and_verify_absence(
    ex, DELETE_TARGET,
    name="widget",
    request=RequestExpectation(path, "DELETE"),
    api=testence_api,
    read_path=path,
    expected=ExpectedState.absent("widget is gone", entity_id=entity_id),
    assertion_id="a.deleted",
    claim_id="widget.deleted",
)
ex.expect_text(RESULT, "Deleted")
```

The helper reads the item before the click and checks its id and type.
If that fails, it reports an inconclusive result without clicking.
It then requires one matching, unmocked DELETE 204 and checks absence
via a new GET at the same origin and path. Only reads may repeat.
An empty 200 response is inconclusive. An explicit JSON `null` counts
as absence. Use `save_and_verify_state` for saves returning nonempty JSON.

When revocation retains a row, specify both states from the contract.
This service uses a `revoked` flag and returns a JSON array of records.

```python
from testence.oracle import ExpectedState, RequestExpectation, delete_and_verify_collection_update

path = f"/api/shops/{shop_id}/passes"
delete_and_verify_collection_update(
    ex, confirm_revoke, name="pass",
    request=RequestExpectation(f"{path}/{pass_id}", "DELETE"),
    api=testence_api, read_path=path,
    before=ExpectedState.fields("active", {"revoked": False}, entity_id=pass_id),
    expected=ExpectedState.fields("revoked", {"revoked": True}, entity_id=pass_id),
    claim_id="pass.revoke", assertion_id="pass.revoked",
)
ex.expect_text(pass_status, "Revoked", claim_id="pass.revoke", assertion_id="pass.status")
```

The preflight requires exactly one row with the seeded ID and type.
If the end state already holds, the helper stops before clicking.
Use pure predicates because both run on the initial row. Only reads
may repeat after the click. A missing row, duplicate ID or pagination
envelope cannot prove revocation. Check participant access separately.

In `oracle suggest --json`, review the `template` and `status` fields.
For `review_collection`, confirm the route and operation manually.
Even an exact GET match only identifies a potential read path.
For other 204/205 responses, `manual` leaves the snippet empty.
Choose an independent state read and check the transition before writing
the test. Fill `expected_fields` or `expected_item` from the seed or plan.

`ex.fill(...)` keeps Playwright's visibility/editability checks and is the default.
`ex.fill(..., fast=True)` skips those checks but preserves the normal `input` event; use
it only after a readiness assertion has already proved the control actionable. The wait
ledger in `test.waits` shows whether time is being spent in navigation, actionability,
response synchronization, assertions or evidence capture.

### Step vocabulary

Every call below is one step in the ledger, with its intent, target and a fingerprint
of the element. Checks match exactly unless the call says otherwise, and a state that
never appears within the timeout raises `AssertionError`, which reports file as
`failed`, not `broken`.

| Purpose | Steps |
|---|---|
| Navigate | `goto(url)`, `navigate(url, hard=False)` |
| Act | `click`, `fill`, `press(key, target=None)`, `check`, `uncheck`, `hover`, `drag(source, destination)`, `select(target, value)` or `select(target, label=...)`, `focus`, `scroll_into_view`, `upload`, `download`, `popup`, `dialog`, `with frame(...)` |
| Check the page | `expect_text(target, text, exact=True)`, `expect_value`, `expect_count`, `expect_visible`, `expect_hidden`, `expect_enabled`, `expect_disabled`, `expect_checked(checked=True)`, `expect_attribute(target, name, value)`, `expect_url(contains=... \| equals=...)`, `expect_screenshot` |
| Several checks at once | `with ex.soft("the order summary"):` collects assertion failures from check steps and raises them together. Actions and browser errors still stop the test. |
| Tabs | `switch_page(index)`, `switch_page(url_contains=...)` (waits for a tab the app is opening), `close_page()` |
| Time | `ex.clock.install(time=None)`, `run_for(ticks)`, `fast_forward(ticks)`, `pause_at(time)`, `resume()`, `set_fixed_time(time)` — instead of sleeping through a timer. `run_for` fires every timer on the way, including ones they schedule (a countdown); `fast_forward` jumps and fires each due timer once |
| Check the data | `verify`, `verify_state` (section 4 above) |
| Everything else | `with ex.native("intent") as page:` — the Playwright page, recorded as a native step (ADR-0027) |

`expect_url(equals="/cart")` resolves a relative URL against `base_url`, as `goto`
does. `press("Enter", target=SEARCH)` focuses the target first, so the key lands where
the test says.

For independent measurements use `collect=True` directly inside
`ex.soft`. Each completed comparison records its oracle and assertion,
including the source line. Any mismatch fails the group at the end.
Keep the default for prerequisites. A plain `ex.verify` stops at the
first mismatch even inside `ex.soft`.

```python
with ex.soft("Mobile layout"):
    for key, actual in measurements.items():
        ex.verify(key, expected[key], actual, oracle_kind="custom",
                  claim_id=claim, assertion_id=assertions[key], collect=True)
```

This mode requires both IDs and an `api` or `custom` source matching
the loaded plan. It creates no wrapper step per measurement. If a
separate timed step is useful, use `with ex.step(key, check=True):`
around a plain comparison instead. Keep reads and actions outside
that check step. A failed action, unavailable source or writer error
interrupts collection. Never continue a dependent edit if its prerequisite
failed, and keep visible results and independent reads separately bound.

`expect_visible` alone cannot prove that a notice was within the
viewport when it appeared. If that distinction matters, measure its
position before scrolling. Check readability after scrolling separately.

Steps whose shape is not the obvious one:

| Call | What it does |
|---|---|
| `ex.dialog(BUTTON, accept=True, prompt=None)` | clicks `BUTTON`, answers the `alert`/`confirm`/`prompt` it opens and returns the dialog's message; not a context manager |
| `ex.download(LINK, "out/report.csv")` | clicks `LINK`, saves the download to the given path and returns the file name the site suggested |
| `ex.upload(INPUT, ["fixtures/a.txt"])` | sets the files of a file input; paths are a list |
| `ex.popup(LINK)` | clicks `LINK` and continues in the tab it opens; `ex.close_page()` goes back |
| `with ex.frame(Target("css", "iframe#pay")):` | resolves targets inside the frame until the block ends |
| `ex.expect_screenshot(baseline, baseline_digest=..., assertion_id=..., claim_id=...)` | compares the viewport with a reviewed baseline recorded beforehand (`testence[visual]`, see the `visual-regression` reference of the `testence-author` skill); without one the check is inconclusive, never green |

Open shadow DOM needs no special target: `Target("css", "my-widget button")`, role and
text targets pierce open shadow roots. A `label=` target, like Playwright's
`get_by_label`, matches the label's whole text; for `<label>Show <select>…</select></label>`
use `Target("role", "combobox", name="Show")` — a failed step lists the matching entries of
the accessibility tree when nothing matched.

### The request a step causes

To read the response of the request an action causes without waiting for network quiet,
wrap the action:

```python
with ex.expect_request("/api/widgets", method="POST") as sent:
    ex.click(SAVE_BUTTON)
assert sent.response.status == 201
created_id = sent.response.json_body()["id"]     # needs capture_policy.network_bodies
```

The network log is marked before the block, so an earlier list or save cannot satisfy it.
If no matching request was captured, the block fails. An aborted request
may already have changed server state. Use an independent fresh read.
Pass a `RequestExpectation` for a method, origin, correlation id or
GraphQL operation. `sent.response.mocked` identifies an answer from `ex.route`.

When multiple operations share an endpoint, bind the exact request field
to a string from the test seed. For a synthetic target with
[`capture_policy.network_bodies` enabled](configuration.md#evidence-capture-policy),
the operation name and ID must both match the same captured request.

```python
from testence.oracle import RequestExpectation

save = RequestExpectation(
    "/graphql", "POST", origin=settings.base_url,
    graphql_operation="SaveWidget",
    correlation_id=widget.run_marker,
    correlation_path="variables.input.runMarker",
)
with ex.expect_request(save) as sent:
    ex.click(SAVE_BUTTON)
```

With the Playwright engine, `graphql_operation` and `correlation_path`
require request JSON. `save_and_verify_state` also needs response JSON,
even for a fixed expected state. If capture is off, the byte limit is zero
or the media type list is empty, Testence raises `ValueError` before the
action and names the blocking `capture_policy` setting. It never turns
capture on for you. A nonempty policy cannot guarantee a particular body
will be recorded. A method and path, a query parameter alone or the
dedicated DELETE 204 checks can still work without bodies.

`correlation_path` also accepts `/variables/input/runMarker`. A missing
field, a different field, an echoed response value or a URL parameter
cannot satisfy that path. Without a path, Testence looks for a string in
the request JSON, a single-valued query key or the response JSON. Numbers,
booleans and null no longer match their string representations. Do not rely
on the broader search when a marker can occur elsewhere.

Duplicate JSON keys, non-finite numbers and malformed JSON cannot supply
an ID. `Response.json` and `NetRecord.json_body()` return `None` for these
inputs. Bodies larger than the capture limit are omitted in full. Keep
the visible result and fresh independent read in the scenario.

Use a nonempty URL fragment and a positive integer timeout in milliseconds.
A bare HTTP verb, surrounding whitespace or conflicting methods fail before
the action. The engine requires an integer mark from the current log between
zero and its length. Take a new mark after a reset. Adapters exposing
`network_log()` must return the actual `NetRecord` from the marked window.
The block rejects incomplete capture and an unconfirmed structured filter.
Adapters without a log cannot independently establish record membership.

Playwright counts response capture and predicate work during the wait
against the same deadline. A late match cannot confirm a write. If a
reviewed click still has a pending write, the adapter must return the
original record. Its position, method and endpoint must still match, with
no second matching write through the final scan. A timeout followed by a
status update cannot establish persistence.

With a network log, `save_and_verify(expect_request=...)` requires a single
matching write. Background GET, HEAD, OPTIONS and TRACE requests cannot
confirm a save. Use `save_and_verify_state` for operations that share a
route and need a specific identity. Keep both the visible result and the
fresh read of persisted state.

If Playwright loses a whole request to capture limits, a missing match
raises `NetworkCaptureError` from `testence.engine` in the engine waits.
Keep this failure visible. Check the API prefix and the capture counters.
A lost record prevents proving absence or a unique mutation in that window.
Dropping only a body still allows counting requests. It can leave the
response unusable for an oracle that needs JSON.

### Answering requests from the test

The UI's behaviour on a server error, an empty list or a dropped connection is hard to
reach with the real backend. `ex.route(pattern, ...)` answers matching requests from
the test:

```python
ex.route("**/api/widgets", status=500, json={"detail": "boom"})
ex.click(SAVE_BUTTON)
ex.expect_text(ERROR_BANNER, "Could not save")       # the UI's own behaviour

ex.route("**/api/widgets*", json=[])                 # an empty list
ex.route("**/api/widgets", abort=True)               # a dropped connection
```

Every mock is recorded (`network.mocked`), and each response it produces is marked
`mocked` in the network log and the pack. A mocked response looks like the server's,
so it is refused as proof: `save_and_verify_state` and `save_and_verify` fail with
"answered by ex.route or native Playwright" rather than accept it as the mutation.
Prove persistence against the real backend, and keep mocked tests to what the UI does
with the answer. Public `page.route` and `page.context.route` registered after entering
`ex.native` are observed too: actual `fulfill`/`abort` emit `network.mocked` with
`source: native`; `continue_`/`fallback` alone remain passthrough. Registration may
happen inside the block and the request later. The same context's new pages are
observed, original handler identities work with `unroute`, and the separate
`ApiClient.get_fresh` read is unaffected. `route.fetch` followed by `fulfill` still
produces a substituted answer, even if the fetch reached the server. HAR replay,
service workers, external interception and routes installed before this seam are
outside this observation contract. Needs the `browser.network_mock`
capability ([engine capabilities](engine-capabilities.md)).

### A tab that misses live updates

A live-update application pushes other clients' changes over a WebSocket. To see what
the UI does with stale data (an edit of a row another client deleted, a move into a
folder that no longer exists), the test's own tab has to miss those pushes while the
server keeps changing. `ex.ws_gate` holds back server frames and keeps the socket open:

```python
gate = ex.ws_gate("**/socket.io/**")        # before the page connects
ex.goto("/widgets")
gate.go_offline()                             # the tab stops receiving events
other.api.delete(f"/api/folders/{folder_id}") # another client changes the data
ex.click(MOVE_TO_FOLDER)                      # the tab acts on what it still shows
ex.expect_text(TOAST, "The folder no longer exists")
held = gate.go_online()                     # how many events the tab missed
```

Install the gate before the page opens the socket: a gate applies only to sockets
opened after it, and one installed over an open socket fails. It covers every page
of the session. Client frames always pass. Offline, `protocol="socket.io"` (the
default) holds back event packets and lets pings, pongs, acknowledgements and connect
packets through, so the client never reconnects; `protocol="raw"` holds back every
server frame; `drop=` takes a predicate over one frame instead. Held frames are gone,
as for a real tab that missed them.

The gate runs only while the test is inside a browser call. A frame the server pushed
while the test waited on its own HTTP client is still queued, so `go_offline` and
`go_online` first make one round trip to the browser and decide queued frames under
the state they arrived in. For frames still on the network, pass `drain_ms` chosen
from the product's push latency.

A held frame never reaches `wait_for_ws`. Each change of state is a step and a
`websocket.gated` event, and the test's end records a summary with the counts. What the
UI shows while offline is its behaviour on stale data, never proof of the server's
state: read that with an independent oracle. A raw `route_web_socket` inside
`ex.native` is observed too and recorded with `source: native`. Socket.IO over long
polling, service workers and sockets opened before the gate are outside this contract.
Needs the `browser.websocket_mock` capability ([ADR-0035](adr/0035-websocket-gate.md)).

## 5. Prove the test can fail correctly

A green test is not evidence that the assertion is useful. Before accepting a case:

1. run it against the healthy target;
2. inject or temporarily simulate the behaviour it claims to detect;
3. verify the expected assertion fails for the expected reason;
4. restore the target and verify the test is green again.

Record step 2 as a [negative control](configuration.md#negative-controls) so the
failure is evidence rather than a sentence in a report. Declare it in
`testence.json`, apply it in the test, and run once with it:

```python
def test_created_widget_is_persisted(ex, testence_api, testence_control):
    if testence_control is not None and testence_control.name == "drop-save":
        ex.rewrite_response("*/api/widgets", lambda body: {**body, "id": None}, method="POST")
    ...
```

```bash
testence run --control drop-save -- tests_e2e/test_widgets.py -q
testence inspect runs/<run>
```

`inspect` lists each claim the control targets as `proven`, `stayed_green` or
`wrong_reason`. `ci evaluate --quality-mode proven` checks the same thing against the
green run ([CI](ci.md#requiring-proof-that-tests-can-fail)).

The marker is validated during pytest collection. At runtime its plan and claims reach
every test event, the failure pack and the HTML report. On the expected failure, complete
the pack's `verdict.template.json`, save it as `verdict.json`, and validate its binding to
the plan and evidence:

```bash
testence verdict validate runs/<run>/<test>/pack/verdict.json \
  --plan specs/widgets-create.md --json
```

The synthetic corpora in `corpus/` and `bench/corpus/` apply this discipline to the
framework itself.

## 6. Author narrowly, validate broadly

During authoring, run one test with a long-lived attached browser:

```bash
python -m testence.dev_browser --profile staging
pytest tests_e2e/test_widgets.py -k created_widget --testence-profile staging-attached
```

Attached runs borrow the launcher's logged-in context and do not close it when they
finish. On the maintained real-React profile this reduced fresh-process p50 from
3.21 s to 2.02 s; the one-time browser launch breaks even on the second repeated run.

For the tight authoring loop, keep Python and pytest warm as well:

```bash
testence watch --warm -w tests_e2e -w src -- \
  python -m pytest tests_e2e/test_widgets.py -k created_widget \
  --testence-profile staging-attached -q
```

Warm mode accepts only direct `pytest` or `python -m pytest` commands. It creates a
new pytest session, run id, engine attachment, writer and fixtures on every iteration,
and evicts imported project modules under the selected `-w` roots before rerunning.
Testence itself stays loaded so runner startup is not paid repeatedly.

The Playwright/CDP engine connection also survives between warm sessions. A settings
change replaces it; stopping watch closes it. On the maintained React profile this
reduced steady bootstrap p50 to 447 ms and whole-run p50 to 1.13 s.

Use normal subprocess mode for release and CI validation, and for suites whose
third-party plugins keep undocumented process-global state.

Before merging, run the full suite repeatedly on unchanged code. Compare:

- outcome stability;
- total and per-operation wait time;
- false-red controls;
- evidence-pack completeness;
- cleanup success;
- serial versus parallel results.

Enable `pytest-xdist` only after fixtures have per-worker namespaces and all
machine-wide resources have worker-specific offsets.

## Common failure modes

- A presence assertion passes on skeleton or placeholder rows.
- A stale panel satisfies a generic “dialog is open” condition.
- A request succeeds server-side but the page aborts its response.
- The UI and API query different sort, filter or pagination windows.
- Loose text matching selects a different element or accepts a transient value.
- Retrying an interaction hides a swallowed-first-click defect.
- Silent locator healing redirects the test to the wrong control.

Testence records evidence for these cases, but the test still has to state a precise
claim and a meaningful oracle.
