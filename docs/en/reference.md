# Reference on one page

Everything a test author reaches for, in one place, with links to the page that
explains it. A test checks that every `ex` step and every command is listed here.

## Target

`Target(kind, value, name=None, nth=None, exact=None, within=None)` from
`testence.engine`. `kind` is `role`, `label`, `text`, `testid`, `placeholder` or `css`
(an `xpath=` value is a CSS target). Identity matches (`label`, `placeholder`, a role's
`name`) are exact; `text` matches a substring unless `exact=True`. `within` scopes to
another Target; `nth` picks one of legitimate repeats. Two matches fail a step and are
named in its message. [Engine capabilities](engine-capabilities.md)

When the scenario names a particular form, scope the button to that form.
On a long page this can reduce the cost of resolving its accessible name.

```python
checkout = Target("css", "#checkout")
save = Target("role", "button", name="Save", within=checkout)
ex.click(save)
```

Use `save.describe()` for the action in the reviewed UI plan. Adding a
scope changes which buttons count as duplicates. Keep page-wide checks
when the requirement applies to the whole page. A duplicate inside the
form still fails the click. Check the visible result separately.

## Steps of `ex`

Every step takes an `intent` (what the user does or sees) and records it.

| Group | Steps |
|---|---|
| Navigation | `ex.goto(url)`, `ex.navigate(url, hard=False)`, `ex.open(route)`, `ex.reload()`, `ex.url()` |
| Actions | `ex.click(target, fast=False, modifiers=None)`, `ex.double_click`, `ex.right_click`, `ex.fill(target, value, fast=False)`, `ex.type(target, text)`, `ex.select(target, value, label=)`, `ex.press(key, target=None)`, `ex.check`, `ex.uncheck`, `ex.hover`, `ex.focus`, `ex.scroll_into_view`, `ex.drag(source, destination, html5=False, handle=None)`, `ex.drag_by(target, dx, dy=0, steps=8)`, `ex.upload(target, paths)`, `ex.download(target, path)` |
| Checks | `ex.expect_text(target, text, exact=True)`, `ex.expect_visible`, `ex.expect_hidden`, `ex.expect_value`, `ex.expect_count`, `ex.expect_enabled`, `ex.expect_disabled`, `ex.expect_checked(checked=True)`, `ex.expect_attribute`, `ex.expect_url(contains=, equals=)`, `ex.expect_settled`, `ex.expect_screenshot`, `with ex.soft(intent):` |
| [Simultaneous checks in one row](agent-workflow.md#simultaneous-checks-in-one-row) | `ex.expect_together(group, targets, intent=None, timeout_ms=3000)` |
| [Exact table contents](ui-quality.md#check-the-contents-of-an-html-table) | `ex.expect_table(target, intent=None, *, assertion_id, claim_id, timeout_ms=3000)` |
| Readers | `ex.text`, `ex.texts(minimum=1)`, `ex.count`, `ex.is_visible`, `ex.attribute`, `ex.input_value`, `ex.box(settled=False)`, `ex.boxes`, `ex.storage_item`, `ex.viewport()`, `ex.read_js(intent, function, arg=None, target=None)` |
| Network | `with ex.expect_request(path, method=) as sent:`, `with ex.expect_outcome(outcomes):`, `ex.route(pattern, status=, json=)`, `ex.rewrite_response`, `ex.ws_gate(pattern)`, `ex.settle()` |
| Synchronization | `ex.wait_for(target, state="text", text="Saved")`, `with ex.expect_ws(path="/events", fields={"id": 4}):` |
| Pages and windows | `ex.popup(target)`, `ex.switch_page(index, url_contains=)`, `ex.new_page(url)`, `ex.close_page()`, `with ex.frame(target):`, `ex.dialog(target, accept=True)`, `ex.set_viewport(width, height)` |
| State | `ex.set_storage({...}, session=False)`, `ex.reset_storage(keys)`, `ex.clock` (`install`, `fast_forward`, `run_for`, `pause_at`, `resume`, `set_fixed_time`) |
| Oracles | `ex.verify(name, expected, actual)`, `ex.verify_state(name, read, expected)`, `save_and_verify_state(...)`, `delete_and_verify_absence(...)` and `delete_and_verify_collection_update(...)` from `testence.oracle` |
| Evidence | `ex.attach(name, data)`, `ex.note(text)` |
| [Device correlation](ui-quality.md#correlating-actions-across-devices) | `ex.record_browser_context()` returns the current engine ID and enables IDs on subsequent typed operations in this Actions instance. Tabs on one engine share an ID. |
| Raw access | `with ex.native(intent) as page:` (keeps the page from being handed on) |
| Plumbing | `with ex.step(intent, target):` for a kit or an adapter, `ex.finish()` (the plugin calls it) |

## Synchronization

Playwright `ex.expect_visible`, `ex.expect_hidden` and `ex.expect_text` check
visibility on the same locator more often early in the wait. Hidden accepts
a hidden or absent target. To prove disappearance, check that the target
is visible before the action. All reads share the original timeout. One
assertion produces one timing entry. The check never repeats the click or
input. With tracing or a budget below 500 ms the initial visibility wait
uses a single native call.

Playwright `ex.expect_text` retains the text filter and checks the visible
target again for laid-out text. A hidden message inside a visible container
can no longer supply the expected words. This also applies with
`exact=False`. See [UI review](ui-quality.md) for limits. For a multi-part
update, bind the required final state separately.

For an open shadow root the rendered check follows slot order and
ignores unused fallback content. The initial Playwright filter can
still include that fallback or read a different order. This can prevent
an exact match on the host. Where possible, target the element that
shows the result and keep the required text and scope.

Playwright checks for hidden, value, count, enabled, disabled, checked,
unchecked, attribute and URL require confirmation within the state timeout.
A blocked page may delay the return of a native call. A late match fails
the assertion even if the expected state is present when the page responds.

Unbound `ex.expect_value`, `ex.expect_attribute` and `ex.expect_checked` use shorter
intervals between strict reads early in the wait. The native expectation
gets the remaining time. Tracing or a timeout below 500 ms keeps a single
native expectation. A missing attribute cannot match an empty string, and
a missing checkbox cannot satisfy `checked=False`. For an ARIA control with
three states, assert `aria-checked` explicitly to distinguish `false` from
`mixed`. Verify the visible outcome separately.

A bound `ex.expect_value` checks the native value of one visible control.
The check uses the window's DOM interfaces for the field and the visibility
of its enclosing frames. An element's own methods for reporting visibility
or size cannot supply this proof. The check assumes the page has left the
window's constructors and their prototypes intact.
On the main page with Playwright 1.62.0, Testence resolves matches and checks
the value in one browser evaluation for a direct, unescaped standard
`data-testid` or simple CSS such as `input.qty`. CSS can have one simple
`within` scope, as in `Target("css", "input.qty", within=Target("css", "section.panel"))`.
These selectors use only a tag, ID or classes with simple ASCII identifiers.
A second match in scope, even hidden or inside an open shadow root, makes
the target ambiguous. Other versions, frames, custom attributes, `nth` and
other locators retain Playwright selection followed by a separate callback.
A DOM update between the two can invalidate the selection. No single read
proves stability.

`ex.expect_enabled` and `ex.expect_disabled` use strict native state
reads with shorter intervals at the start of the state wait. The native
expectation gets only the remaining time. Tracing and timeouts below
500 ms keep one native expectation. Late replies cannot prove success.
For a bound assertion the existing visibility wait comes first. Testence
also checks visibility immediately after the state matches. A button
hidden by the update cannot supply a visible result. These are separate
observations and do not prove that the state remained stable.

`ex.wait_for` takes `visible` by default, `hidden`, `enabled`, `disabled`,
`text` with exact text or `count` with a match count. For a dynamic list wait for
the data to arrive before checking absence.

```python
ex.wait_for(save, state="enabled")
with ex.expect_ws(path="/socket.io/", event="saved", namespace="/orders", fields={"id": seed_id}):
    ex.click(save)
ex.wait_for(status, state="text", text="Saved")
```

The mark precedes the action. For raw JSON supply `fields` without `event`.
Objects match by supplied keys, lists by exact order and length, values by type.
Use a seeded ID or revision. `payload_contains` checks only a fragment.
Both literal and structured waits ignore binary and truncated frames.
Testence uses the capture timestamp on the host. A frame captured after
the mark and by the deadline counts even when the driver returns later.
A timeout records one failed wait. If the capture limit is reached without
a match, the engine raises an error because delivery is unknown.
To simulate missed updates, after
`gate.go_offline()` use `gate.wait_for_dropped(minimum=1)` before `gate.go_online()`.
The count covers frames in this offline window only. All three waits take
`timeout_ms` from 1 to 30000, default 3000. Keep bound assertions and independent
server reads. [MCP examples](mcp.md).

### Conditions in the same render

The counter can change before the rows and the list can return to placeholders.
`ex.wait_for_view` tests all conditions in one synchronous DOM sample in the active
frame. It resolves every selector again on each animation frame.

```python
ex.wait_for_view(
    [
        {"testid": "total", "text": "2"},
        {"css": "tbody tr.skeleton", "count": 0},
        {"css": "tbody td:first-child", "texts": ["Alpha", "Beta"]},
    ]
)
```

Supply 1–16 checks, each with a standard `css` selector or `testid`
(`extra.test_id_attribute`, default `data-testid`)
and one condition. `text` compares trimmed text, `value` reads the current form value,
and `attributes` matches the supplied attributes. Each needs one visible element.
`texts` requires visible matches in DOM order. `texts_any_order` ignores order and
preserves duplicates. `count` includes hidden nodes. Include a positive condition
alongside zero counts. One shared timeout defaults to 3000 ms, range 1–30000 ms.

If the app exposes handler readiness, wait for a marker such as
`{"testid":"editor","attributes":{"data-ready":"true"}}` before typing.
One successful sample cannot rule out later updates. Use a unique result signal,
keep bound checks and retain independent oracles. Selectors stay in the current
document's light DOM.

## Kits

`from testence.kits import koobiq, react_aria, react_select, xyflow, codemirror`.
[Component kits](kits.md)

## Fixtures

| Fixture | What it is |
|---|---|
| `ex` | the steps above, on a browser signed in with the project's `auth` |
| `testence_engine` | the engine behind `ex` |
| `testence_api` | `ApiClient` with the session of `ex`: `get`, `get_fresh`, `post`, `patch`, `delete`, `assert_absent` |
| `testence_actor(name)` | a second user from `users`: `.api`, `.ex` |
| `testence_settings` | the resolved `testence.json` and profile |
| `testence_auth` | the login itself |
| `testence_writer` | the run's evidence writer |
| `testence_namespace`, `testence_seed_marker` | a per-worker name space for seeded data |
| `testence_control` | the negative control of this run, or `None` |
| `testence_fingerprints` | the element fingerprint store |

### A local HTTP server for one test

Use a fresh server and let the OS choose a free port. This fixture serves
a temporary page at `site_url` and closes the listener even if the test fails.

```python
from functools import partial
from http.server import SimpleHTTPRequestHandler

import pytest
from testence.loopback import LoopbackHTTPServer


@pytest.fixture
def site_url(tmp_path):
    (tmp_path / "index.html").write_text("<h1>Ready</h1>", encoding="utf-8")
    handler = partial(SimpleHTTPRequestHandler, directory=str(tmp_path))
    with LoopbackHTTPServer(("127.0.0.1", 0), handler).serving_fixture() as server:
        yield f"http://127.0.0.1:{server.server_port}/"
```

`serving_fixture()` checks for shutdown every 25 ms by default. Use
`serving_fixture(poll_interval=0.1)` for a 100 ms interval. Release any
waiting handlers before leaving the block. The helper requires the standard
`serve_forever` and `shutdown` methods. For long-lived servers, keep the
usual `serve_forever()` loop to reduce idle wakeups.

For a short fixture that only needs a port, use `serving_port`. It binds
an available port on `127.0.0.1` and wakes the listener on exit through a
separate socket pair when supported. Shutdown sends no HTTP request.

```python
from functools import partial
from http.server import SimpleHTTPRequestHandler

import pytest
from testence.loopback import serving_port


@pytest.fixture
def menu_url(tmp_path):
    (tmp_path / "menu.html").write_text("<h1>Menu</h1>", encoding="utf-8")
    with serving_port(partial(SimpleHTTPRequestHandler, directory=str(tmp_path))) as port:
        yield f"http://127.0.0.1:{port}/menu.html"
```

Close clients and release blocked handlers before exiting. The context
waits for accepted handlers and propagates the first recorded server
error on a clean exit. Keep `serving_fixture()` for a custom server or
periodic `service_actions()`.

### Starting a local reader while preparing a case

Measure setup, the first independent read and subsequent reads separately.
If the reader launches a new interpreter for every case, it may be able to
load its libraries while a separate process seeds the fixture. The example
uses a project fixture `order_case` that owns a unique case and its cleanup.
Its `reader_process()` returns as soon as the process starts. The process
waits for a request before opening a database connection.

```python
import pytest


@pytest.fixture
def read_order(order_case):
    with order_case.reader_process() as reader:
        order_case.seed_and_commit()
        yield reader.read_order
```

Invoke `read_order()` after the UI action and the required visible check.
Each call must open a fresh read-only transaction for the same case.
Reject responses for a different request, and close the reader on setup
failure or timeout. Test the fixture by changing a value in another process
between reads. Compare **setup plus the first read**, including process
startup, then check total suite time. See the [local experiment](../audits/2026-12-23/playwright-diagnostics/reader-clock.md).

### Two independent services

If two independent services dominate setup and cleanup, try
`testence.services.paired_services` inside the fixture. The example uses
a project helper `backend(port)` that starts a local process on entry,
waits for readiness, yields its PID and stops it on exit.

```python
import pytest
from testence.services import paired_services


@pytest.fixture(scope="module")
def servers():
    with paired_services(backend(18066), backend(18067)) as (first, second):
        assert first != second
        yield first, second
```

Each manager enters and exits on its own thread. Both must implement
bounded startup, cleanup after partial startup and bounded shutdown.
The caller waits for both workers to finish, including on failure.
Use distinct ports per worker. Pass back thread-safe values. Keep browser
actions, pytest requests and edits to process-wide settings outside the
service managers. The body runs on the caller's thread. Its exceptions
do not enter either manager, so avoid transactional contexts. Concurrent
failures are grouped. Compare whole runs as well as fixture timings.

## Marker

`@pytest.mark.testence(...)`: `plan`, `claims`, `case_id` (a PlanSpec case);
`allure_id`, `title`, `description`, `severity`, `labels`, `links`, `tms` (a report;
`tms={"cases": [...]}` for manual cases); `anonymous=True` (no login), `fresh_page=True`
(not under `page_reuse: module`), `timeout_s` (the test's deadline).
[Reporting](reporting.md)

## pytest options

| Option | What it does |
|---|---|
| `--testence-profile NAME`, `--testence-base-url URL`, `--testence-auth`, `--testence-api-prefix` | the target |
| `--testence-headless`, `--testence-browser-channel`, `--testence-browser-reuse`, `--testence-cdp URL` | the browser |
| `--testence-test-timeout S` | a deadline per test ([configuration](configuration.md#a-deadline-per-test)) |
| `--testence-reruns N` | repeat a failed test, recorded as attempts |
| `--testence-schedule longest-first` | slowest modules first under xdist |
| `--testence-schedule balanced` | [balance the initial queue](configuration.md#balancing-the-initial-queue) using duration history, use `--dist loadgroup` for marked groups |
| `--testence-control NAME` | a negative control |
| `--testence-variant-inventory FILE` | [check selected bindings before setup](ci.md#checking-selection-before-setup), including local xdist |
| `--testence-runs-root DIR` | where runs are written |
| `--testence-allure-results DIR`, `--testence-empty-testplan`, `--testence-testplan-unresolved` | Allure and TestOps |
| `--testence-full-trace` | keep every traceback frame |

### Worker startup with browser reuse

With `--testence-browser-reuse` or `extra.browser_reuse: true`, the built-in
Playwright engine starts a browser without a service context or page. This also
applies when a test deadline forces a worker browser restart. The worker still
owns the driver and browser. Test contexts retain their own setup, tracing,
video policy and cleanup. Page reuse remains a separate setting.

In the timing report, a worker launch has no context or page samples.
Compare `browser.worker_start` plus the first `context.fresh` when measuring
startup. The first page may take longer to create. Custom engines keep their
own startup contract.

## `testence.json`

Fields: `base_url`, `project_id`, `api_prefix`, `auth`, `login_path`, `api_login_path`,
`cdp_url`, `execution_mode`, `browser_channel`, `debug_port`, `headed`, `timeout_ms`,
`verify_tls`, `ca_bundle`, `runs_root`, `user_var`, `password_var`, `profiles`. Objects
and keys read by features: `capture_policy`, `evidence`, `export`, `readiness`,
`controls`, `users`, `emulation`, `viewport`, `page_reuse`, `browser_reuse`,
`test_timeout_s`, `target_info`, `cases`, `test_id_attribute`, `session_cookie`,
`session_probe_path`, `storage_state`, `api_allowed_origins`, `api_auth_from_storage`.
[Configuration](configuration.md)

## Latency profile

Recorded pytest runs print a `testence profile` automatically. When pytest
reconstructs the wait breakdown from ledgers, a missing or duplicate worker
boundary, a worker count mismatch, an integrity error or inconsistent wait
counts can produce `Wait totals withheld`. Recorded slow steps remain visible
for diagnosis. A failed assertion alone does not suppress the breakdown.

Inspect an existing
run or compare two runs with

```bash
testence timing runs/r-1 --top 5
testence timing runs/r-1 runs/r-2 --json
testence timing runs/r-1 --aggregate > timing.json
```

For two runs, look at `workload` before interpreting a change in wall time.
The comparison reports p95 per attempt and p50/p95 for `page.create` inside
tests. With browser reuse, the Playwright worker starts the driver and
browser. Only test sessions open pages. The comparison excludes worker
startup pages recorded by earlier versions.
`wall_change_pct` is negative for a faster second run. It is null if the
recorded workloads differ or cannot be checked. Phase and test deltas remain
available. Check `differences` and the two `issues` lists.

For `invalid_collection_counts`, check that each `collection.end` records
integer `selected` and `errors`, with one selected item per entry in
`nodeids` and zero errors. Booleans and floating-point numbers are invalid.
For `invalid_collection_nodeids`, supply a list of nonblank strings.
If `cases` is present, its node IDs must match that list in order, including
duplicates. A mismatch raises `invalid_collection_cases`. Collection errors
and skips withhold the percentage even if the counters claim success.
Rebuild comparisons from the original ledgers to apply these checks.

For `invalid_operations`, check that each worker closes steps in reverse
order of opening and finishes them before the attempt ends. Verify that
step events and test API calls belong to that worker's active attempt.
Independent workers may use the same step ID. Session API calls without
a test belong outside the worker's active attempts.

The comparison checks the active worker, test and node ID, project, case,
variant, attempt and proof for each wait summary, assertion, recorded oracle
poll, network summary, mock and WebSocket gate. Supplied run IDs and plan,
test and policy digests must match the attempt start. A direct writer may
omit the proof ID on both records. An explicit null cannot replace it.
See `invalid_wait_owner`, `invalid_assertion_owner`, `invalid_oracle_owner`
and `invalid_network_owner` for the event family to inspect.

The pytest fixture combines secondary engine and browserless API waits into
one `test.waits` record. An attempt without timed work can have none. A second summary for
the same attempt raises `duplicate_wait_summary` even for disjoint groups.
Any ownership issue or duplicate withholds the wall percentage. Recompute
both comparisons from the original journals to apply these checks.

For `unconfirmed_engine_timings`, inspect `engine_timing_gaps` on each side.
It counts the minimum number of successful Playwright calls that the
attempt's summary could not confirm. For example, a value selection needs
`select`, a label selection needs `select_label`, and a bound enabled
check needs `expect_visible`, `expect_enabled` and `is_visible`.
Both selecting files and clearing the picker need an `upload` timer.
The `has_paths` flag must be boolean and agree on both edges. A selection
and a clear are different workloads.
Grouped reads need a recorded match. A failed, unclassified or missing
measurement cannot confirm success. The percentage is withheld even when
both runs have the same omissions. Only strict, paired, successful steps
with known Testence and Playwright metadata contribute requirements.
Extra calls from helpers in the same attempt may mask an omission.
The counters cannot establish UI correctness or change any verdict.

The `nesting` digest compares recorded step and API call depths within
each variant, reconstructed from step boundaries. Moving a call into
a wrapper can change the workload even when completion order stays the
same. Rebuild older reports from their ledgers before comparing times.

The comparison checks collection against starts, worker count and completion,
variant identities, plan, test and policy digests, assertion declarations,
recorded checks and the sequence of recorded DSL and API methods per variant.
The `bindings` digest matches project, case, variant, parameters, claims,
full assertion declarations (including recorded expectations), plan and
policy digests by node ID. Each worker's collection must agree with the
attempt starts and ends. Workers can execute in different orders. JSON
object key order is immaterial, list order and value types matter.
Direct writers may supply just the node IDs. The report distinguishes
that coverage from a full inventory and withholds the percentage when
current pytest attempts have lost their inventory. Rebuild older timing
reports from the ledgers to obtain this digest.

For each completed DSL step, `operations` includes the target recorded at
step start in its digest. A switch to a different recorded locator can
therefore withhold the percentage even if method counts match. An unpaired
start or end also prevents comparison. The report omits the locator text.
For a recorded `select`, both boundaries must specify the same mode,
`value` or `label`. The mode participates in `operations` and step matching.
Rebuild prior reports involving dropdowns before comparing them. This
check does not compare the selected contents or prove the visible result.
For `test.waits`, `operations` compares the total and failed calls per
variant for each recorded operation outside the three network waits below.
It also checks the recorded condition counts on `observe_together` and
`expect_table`. Durations can change. Counts and durations must reconcile
within each summary. Malformed partitions raise `invalid_operations` and
explicit unknown outcomes raise `unknown_wait_outcome`. Both withhold
the wall percentage. Old count-only groups and summaries without totals
remain separate from groups with known outcomes. Rebuild both reports
from their ledgers after upgrading. The operation digest includes custom
labels without displaying them. Counts do not establish which method ran at each
unbound step. Missing or identically masked targets, changes to runtime
expectations outside the recorded contract and different elements behind
the same locator can escape detection.
These comparisons give no credit toward required assertions.

The `network` digest compares recorded browser writes in order per variant
(method, templated path, status or failure, mock flag), mock and WebSocket gate
events, and the counts and recorded outcomes of `wait_for_request`,
`wait_for_response` and `wait_for_ws`. The report shows only aggregate counts
and a digest. A missing mock flag on older writes, a capture gap or a saturated
write digest withholds the percentage. Background GET counts can vary with
latency and are reported separately. The digest cannot establish request
identity, payload equality or the order of individual calls inside a wait summary.

The `polling` comparison also checks call counts inside folded API polls and
the number of read attempts in each state observation. Two attempts and
twenty attempts can both produce just two API events.
It requires passing, verified attempts with required checks and no reruns.
A match does not establish an identical build, test data, visual output or
environment. Run the reviewed CI and negative controls for each configuration.
The command is diagnostic and does not change the CI verdict.

Single-run JSON exposes `polling` for the timed tests together and in each
`by_test` row. For compatibility `api.calls` and `by_test[].api_calls`
still count recorded events. Use `polling.api_calls` for the count
including intermediate calls. Comparison JSON includes the two totals in
`before.polling` and `after.polling`.

`browser_reads` summarizes browser GETs in existing `net` events separately
from the test's API client. Check the run, individual `by_test` rows, the
two comparison totals or the anonymous aggregate and its workers.
`additional_gets` counts GETs after the first in each recorded path group
within one digest. Query strings, origins and templated IDs can differ.
Check the browser trace before treating requests as duplicates. No latency
or individual response status can be inferred. `at_limit` counts digests
at the 30-group limit across GET, HEAD and OPTIONS. Some traffic may be
missing. No digest gives null. An invalid digest or an incomplete run
withholds the affected GET totals.

Use `testence timing RUN --top 5` to find tests spending the most time
waiting for a router before loading a document. Review `ex.goto` only for
setup that needs a fresh document. Keep actions and checks on the UI.
In JSON, `router_probes` splits the existing `open(navigate)` operation
by outcome, with a count (`n`) and summed time (`ms`) in each group.

- `fallback` measures the probe before a document load, excluding the load.
  Initial and direct loads have no probe.
- `mutation` means the DOM changed. A clock can trigger it. Check a
  destination-specific value on screen.
- `error` counts failed probes. `unknown` includes probes from older
  ledgers that only recorded operation totals.

Single-run JSON includes the split for the run and each `by_test` row.
Comparison JSON includes both run totals. Aggregate JSON includes the
split for the run and each worker. Incomplete runs or inconsistent
breakdowns give null. These times overlap the existing waits and can
span concurrent workers. Do not subtract them from wall time.

Successful Playwright checks that consume at least 90% of their timeout
appear in the wait summary. In a single run, `--top` also lists the tests
with the smallest fraction of time left. Inspect these checks for slow
application updates or a tight deadline. A warning does not change the
verdict, the timeout or the number of attempts.

In JSON, `wait_outcomes.deadlines` groups measurements by operation in
the run and in each `by_test` row. It covers visibility, hidden state,
text (including unique text), count, value, enabled, disabled, checked,
unchecked, attribute and URL checks with a positive integer timeout.
It also covers `box`, `wait_for_value`, `wait_for_view` and `wait_for_content`.
The engine samples the reply before post-check work. A slow step alone
cannot trigger a warning.

- `near` counts checks with at most 10% remaining among `measured`
  successes. `unmeasured` counts other known successes of that operation.
- `confirmation_ms`, `timeout_ms` and `remaining_ms` describe one
  confirmation with the smallest remaining fraction. Ties use the smaller
  absolute margin. The margin is rounded to microseconds before grouping.

No values are inferred from the five slowest samples, failed calls,
grouped reads or old runs without measurements. Inconsistent deadline
data suppresses this breakdown. An incomplete run has no wait summary.

The Playwright engine uses a single timeout for each of these waits.
`engine.wait_for_value(target)` returns a non-empty control value, including
whitespace. Multiple matches require an explicit `Target(..., nth=N)`.
If the field starts empty, the engine waits for a change and checks the value
it returns. A reset to empty fails. `engine.wait_for_content(target, minimum)`
waits for the requested row with non-whitespace text to be visible, then
counts matching rows with text. The count must still reach the minimum
(at least one). Visibility and count use separate DOM samples. For simultaneous
conditions use `ex.wait_for_view`. Its reply must arrive before cleanup begins
and within the timeout. A blocked driver call can still take longer to return.

`wait_outcomes.visibility_probes` describes successful `expect_visible`
checks. `repeated` counts checks that needed more than one native wait.
`calls` includes the final call of each measured check. `timeouts`
counts only earlier calls that exhausted their windows. `requested_ms`
is the sum of those windows. `elapsed_ms` is measured on the host from
the start of polling through the last intermediate timeout, including
application work. It is already part of the successful wait duration.
Use `measured` and `unmeasured` to check coverage before comparing runs.
The difference between elapsed and requested time cannot establish
how much earlier the element was visible.

`wait_outcomes.hidden_probes` uses these fields for successful Playwright
`expect_hidden` calls, including secondary browsers. It counts calls across
the Python driver boundary. Playwright may poll several times inside a
single call. Tracing and short waits use one native expectation. Intermediate
timeouts stay inside the original budget. A failed check contributes no
successful sample. An invalid hidden breakdown leaves other metrics intact.

`ex.expect_hidden` now records the DSL operation on both step boundaries,
also for a legacy adapter using `wait_while_visible`. The latter supplies
no Playwright probe counts. A comparison against an older untyped step can
withhold the wall percentage. For save flows, keep the visible result and
any required independent read. A closed dialog alone cannot prove a save.

`wait_outcomes.text_probes` uses the same fields for successful
`expect_text` checks, including `unique=True`. A single selector can
evaluate the address, text and layout together. On this path, three
native waits for one match count as one measured success and two
intermediate timeouts. The fallback that checks layout separately
stays unmeasured. If no checks have measurements, the section is absent.
The number of calls does not tell you how often the driver polled the DOM.

`wait_outcomes.state_probes` groups successful `expect_enabled`,
`expect_disabled`, `expect_checked`, `expect_unchecked`, `expect_attribute`
and `expect_value` operations by name. Compare `measured` and `unmeasured`
first. A check with one or more intermediate mismatches or probe timeouts
counts once in `repeated`. The counters `mismatches` and `timeouts` count
each such observation. A timeout alone cannot establish the target state.
`native` counts checks confirmed by a Playwright expectation, including
traced and short calls. Its internal polls are opaque. The host time
for `pauses` between probes appears as `pause_ms` and is already included
in the operation duration. This includes scheduling and transport.
An earlier read could still have found the wrong state.
The section is absent without measurements or after an inconsistent
summary. The text view shows only operations with repeated reads.

In `state_probes.expect_value`, `visible_fields` counts the subset of
measured checks that sampled visibility and exact value together.
It appears only when such a sample exists. Each intermediate observation
of a missing, hidden or different field counts as a mismatch. A long
read can consume the whole interval between poll starts, leaving no
explicit pause. Multiple mismatches can occur without a timer.

`wait_outcomes.row_samples` describes returned `observe_together` calls.
Compare `measured` and `unmeasured` first. Of the timely `samples` after
the first in each call, `changes` counts changes to selector flags and
`unchanged` counts identical repeats. An unchanged flag can hide changes
to the underlying text. If `split` is positive, inspect the timing of the
fields. In that many mismatches every field matched in some eligible
sample, but no sample matched the entire group. This never satisfies
a claim. An unobserved state between reads remains possible.

Use `--aggregate` on a single existing run to share a numeric breakdown without
test names, target URLs, worker names, paths, IDs or error text. It writes JSON
with durations in milliseconds. Review the numbers before sharing.

- `wall_ms` comes from the controller. `workers` lists observed processes by
  local index, including repeated attempts in their costs. Each row gives phase
  counts and times, median and p95, and first and last decile medians for at
  least ten measurements. A different test mix can also explain drift.
- Each worker's `attempt_order` separates its `first` attempt from all
  `later` attempts, including retries in execution order. Each group reports
  sample count, sum, median and p95 for whole attempts and separately for
  each recorded phase. Missing phases contribute no samples. Check `n`
  before comparing. Empty groups have null times. The split is null for
  incomplete runs or ambiguous event boundaries. A slow first attempt can
  include browser startup, fixtures and the test's own work.
- `finished_before_last_ms` compares the last test ends using shard clocks.
  Use synchronized clocks. `longest_minus_mean_ms` compares the largest sum
  of attempt durations on one worker with the mean across workers. Neither
  quantity guarantees savings from reordering.
- `outside_attempt_ms` is wall time times worker count less the sum of attempt
  durations. It includes startup, collection, scheduling and shutdown.
  `attempt_overhead_ms` measures time inside attempts outside the three pytest
  phases. Each attempt needs one sample per phase with matching identity.
  Their sum may exceed that attempt's duration by at most 0.2 ms for rounding.
  A duplicate cannot cover another attempt's missing sample. If the pairing
  fails, check the worker's `attempt_order` and `attempt_timing` before using
  the recorded totals. A null estimate or a nonempty `issues`
  needs investigation. A crash or incomplete shard suppresses capacity estimates.
- `api`, `operations` and `lifecycle` rank recorded totals. They overlap with
  phases and each other. Unknown operation labels are grouped as `other`.
  An empty group means no samples were recorded.
- To separate shared resource costs, run
  `testence run --project . --run-id fixture-trial -- tests --testence-fixture-timing`
  and then `testence timing runs/fixture-trial`. Use a fresh run ID. The
  pytest option is off by default. It records exclusive setup and finalizer
  times by scope and fixture name. A module fixture can charge setup to the
  first test and cleanup to the last. Check its row before attributing
  the cost to either test. These measurements overlap the existing totals.
  The normal JSON report includes `fixture_timing.by_fixture`. The aggregate
  exposes only counts and times by scope, including each worker. Pytest
  also processes direct parameters as fixtures. A parameter can have
  several setups and no cleanup. See [coverage and limitations](evidence-schema.md#fixture-timing).
- Both timing modes report `attempt_timing` for the run, plus each test
  in the regular report or each worker in the aggregate. Its `ms` sums
  enclosing attempts, including retries. The existing per-test `ms` still
  sums pytest phases. Attempts can overlap across workers.
  `attempt_timing.failure_capture.ms` measures failure pack work inside
  attempts. Do not add it to operation or attempt totals. The wait ledger
  can include diagnostic browser work between phases. A missing capture
  measurement in an older run yields null, even if a pack exists. Inspect
  the status counts. An interrupted or unpaired attempt can suppress the
  whole timing block. See [attempt boundaries](evidence-schema.md#failure-capture-time).
  The optional `attempt_timing.failure_capture.settle` reports the sum of
  measured pack settle calls in `ms`, with counts for `settled`,
  `unconfirmed` and `unmeasured` among saved and failed captures. The
  block is omitted if none are measured, a sample is inconsistent or the
  enclosing capture total is unavailable. Never add this to capture time.
- `polling` appears for the run and each worker. Compare `api_events`
  (including untimed requests) with `api_calls` to see how many calls
  the API client made. During a poll only the first and last calls are
  logged. `folded_calls` counts the intervening calls. Their individual
  durations are unavailable. The existing `api` table sums only timed
  events. `invalid_polls` counts malformed or unpaired final markers.
- Within `polling`, `observations` counts independent state checks that
  reported an observation. `attempts` counts executions of their read
  callbacks. A callback can make several requests. `elapsed_ms` includes
  requests and time between reads. `repeated` counts checks requiring
  multiple attempts and `repeated_ms` includes their entire observation
  windows. These times overlap the API and test phase totals. Do not
  add them together. Check `missing_duration` and `invalid_attempts`
  for unusable samples. Missing measurements, invalid counts and incomplete
  runs leave the affected totals null. These diagnostics do not evaluate
  whether a read proves the claim.
- `browser_close` summarizes recorded `browser.process_close` calls across
  the run and on each worker with observations. Compare `min_ms`, `p50_ms`
  and `max_ms` to spot a slow exit. `n` counts timed calls. `worker_exit_n`
  and `worker_exit_ms` cover only calls nested in worker shutdown. A null
  duration means no measurement. `failed` counts explicit failures,
  `missing_duration` counts unusable samples and `deadline_exceeded`
  counts watchdog notices for this operation. These counters may overlap.
  The parent shutdown and the watchdog add no time to this group. Close
  time can be part of the final attempt, so do not add it to the run total.

`profile.slow_steps` ranks steps by `self_ms`, the elapsed time less the durations
of direct children. `total_ms` includes the full subtree. `line` locates the call
in the test module where available. Failed steps retain status `fail`. Check
`unpaired_or_invalid` and `run_end_seen` before interpreting incomplete evidence.
Pairing uses the full step ID. If distinct IDs on a start and end have
the same 240-character display label after whitespace normalization,
`profile.id_collisions` counts them separately. These pairs do not enter
the rankings. A collision makes fingerprint timing partial and withholds
the between-run step ranking. The field is absent when there are no collisions.

For saved runs, `testence timing RUN --top 5` ranks fresh element fingerprint
reads by total time spent in the engine after successful steps. Check
`fingerprint_reads.by_method.click` to see how much of a click step went
into reading the new state. The action and the diagnostic are separate
calls. Both are already included in step time. Summed worker times can
exceed wall time. Keep click actionability and visible result checks.

The JSON retains every measured group, including those outside the text
cutoff. `empty_ms` and `error_ms` are subsets of `ms`. An empty result can
be expected after a button disappears. Inspect errors separately before
optimizing. `stored` counts skipped reads under the once policy and `inline`
counts table snapshots and explicitly marked visible field diagnostics.
Neither adds a separate read. When present, `inline_fields` breaks out
field attempts (`n`), empty replies and errors within `inline`. Their
duration is already part of the assertion. A value check without a timer
or source marker remains unmeasured unless its stored baseline was reused.
When no reads were measured, `ms` is null. Check `unmeasured`, `invalid`
and `complete` before comparing runs. The comparison keeps both summaries.
This section is specific to saved-run timing, outside the live profile
and anonymous aggregate.

Use `testence timing RUN --top 5` or `testence inspect RUN --timing` to
find the slowest individual engine calls in `slowest_waits`. Compare
both sides with `testence timing BEFORE AFTER --top 5`. Each event
saves up to five calls, so the global list also stops at five. Locate
the `test.waits` event by `worker` and `seq`, then use the one-based
`rank` in its `top` list. Times already count toward `waited_ms`.
The engine can return `ok` while a grouped UI `condition` reports
`mismatch`. Check assertions for the verdict. The list omits targets
and maps custom operations to `other`. Missing samples throughout omit
the field. Mixed coverage or inconsistent data yield `null`.

When an `expect_together` step fails, `testence timing RUN --top 5` and
`testence inspect RUN --timing` show `failed_groups`. Locate each
`step.end` by worker and sequence number. Compare both runs with
`testence timing BEFORE AFTER --top 5`. Each leaf contributes its own
duration once, including all fields and wait time. This overlaps
phase totals. The limit affects examples only.

`by_reason` distinguishes a mismatch, an ambiguous target and an
unavailable observation. Ambiguity takes precedence over mismatch.
`omitted` counts failed grouped steps lacking a usable binding or
reference. A null report means timing could not be attributed reliably.
There is no section when no failed group was recorded.

In saved runs `testence timing RUN --top 5` also shows `repeated_steps`.
It counts successful occurrences with the same sanitized intent, target and
operation method across attempts and workers, even within a single test.
Either boundary with weakened checks or invalid weakening metadata excludes
the step from repeat counts. Declared methods must be valid and agree.
Legacy end-only methods form separate groups. A wrapper with no operation
on either boundary can still repeat. Exclusions increment `omitted_steps`
and leave the individual step times visible in the profile.
For `select`, the mode (`value` or `label`) also belongs to the key.
Missing or inconsistent modes count as omitted. The chosen option stays private.
Rows are ranked by summed exclusive time minus the largest sample. Locate
the first example by `sample_worker` and `sample_seq` of `step.end` in the
local ledger. Masking can merge distinct labels. Review the actual steps
before drawing conclusions about potential savings. The JSON comparison
keeps both summaries, while text shows the second run. Each summary tracks
the first 4,096 distinct keys of up to 1,024 characters combined.
`omitted_steps` counts excluded successful observations including malformed
labels, mismatched bindings and new keys after the cap.

`testence timing BEFORE AFTER --top 5` also ranks `step_changes` by absolute
change in exclusive milliseconds. A positive delta means a slower step in
AFTER. Direct child time is subtracted before ranking, even when neither
step made its run's top list. Use the source line and both worker/sequence
pairs to locate the corresponding `step.end` records. The Python entry
point is `timing.compare_runs(before, after, profile_limit=5)`.

`matched` includes ties. Compare it to `before_ok` and `after_ok` for
coverage. Only unique successful positions with the same project, test,
case, variant, step, revisions, source line, nesting depth, child count,
sanitized labels and operation identity qualify. Labels longer than 1,024
characters combined and missing details can exclude positions. If either
`step.start` or `step.end` records `weakenings`, only an empty list is
accepted for that position. A nonempty or malformed field also blocks the
wall-time percentage for the run (`non_strict_step`), even if the recorded
verdict still says `verified`. Other strict positions remain available for diagnosis.
Ambiguous attempts, broken pairing or more than 250,000
positions per run withhold the section. These are local diagnostics.
Matching positions in a failed run do not establish equal work or a
speedup. Check the separate workload verdict.

If an operation records `browser_context`, both step boundaries must carry
the same nonblank string. A broken pair raises `invalid_operations`. Timing
numbers contexts within each attempt in step completion order. This lets
fresh IDs compare across runs while a change from A → B → A to A → B → B
withholds the wall percentage (`operations`). The report omits the IDs.
Contexts distinguish recorded engines. They cannot establish user identity
or distinguish tabs. Two missing fields leave the context unknown.

For a typed step the opening operation must match the closing one except
for dispatch. An OK step must progress from `not_called` to `returned`.
Invalid metadata on either boundary raises `invalid_operations`. The
comparison includes the recorded producer and engine, selection mode,
assertion group, clock ticks or preset flag, and step outcome. A change
withholds the wall percentage. Old direct writers that recorded only a
method and dispatch at the end remain a separate workload. Rebuild both
summaries from the original ledgers when upgrading. Matching dispatch
describes the recorded call and cannot establish the visible UI result.

`step_changes.adjacent` counts matched pairs of consecutive steps without
children. In each run the next step must start at the very next event on
the same worker, within the same attempt, proof and depth. Other workers
can interleave. Distinct recorded contexts exclude the pair. Repeated click
groups keep unknown contexts separate from recorded ones at each position.
`opposing` counts pairs whose deltas have opposite signs.
The separate `offsets` list ranks them by the smaller absolute change
(`offset_ms`) before applying `--top`. Each entry includes `first`, `second`
and their signed sum `delta_ms`. For example, −46.5 ms then +41.7 ms
gives −4.8 ms combined. Pairs can overlap. Do not sum rows or infer a
cause or wall time from them. Missing start sequences exclude pairs only.

The optional `step_changes.click_pairs` section shows recurring costs even
when the two runs have identical timings. It takes adjacent clicks followed
by a non-click step, both with explicit targets. Within a project, positions
with matching sanitized labels and operation metadata on both steps form a
group. A group needs two matched occurrences. `--top` ranks groups by the
larger of their two combined exclusive totals. Each row splits the totals
into click and next step and gives one pair of event numbers per run.
An untyped next step stays untyped. Labels can coincide after redaction.
Check the sample before inferring which action to investigate. The first
4,096 distinct keys are retained. `omitted_pairs` counts observations of
other keys. These sums omit gaps and can include work on parallel workers.

`profile.preparation` groups browser timings by `scope` (`test` or `worker`),
`phase` and `nested_in`. For example, `page.create`, `page.emulation`,
`motion.script`, `page.observers` and `trace.start` are already included in
`context.configure`. Saving or discarding a trace (`trace.stop`) is part of
`recording`. Compare each row separately. `ms` covers the `n` measured calls,
including `failed` calls. Skipped and reused logins have separate counts.
`navigation.first` measures the first engine `goto` on the main session
through DOMContentLoaded, including a failed attempt. It can occur during
`auth` before the test starts. Later navigations still appear in the wait
ledger. An attached tab can have no creation event. Older logs can lack
these details.

`operations` lists measured engine operations by test with suggested checks.
For a slow `settle` on a polling page, consider waiting for an explicit result
with `ex.wait_for_view`. `browser_launches` measures process launches. Operations
overlap steps and workers can run concurrently. Adding these numbers would
overstate both elapsed time and potential savings.

`wait_sites` records static candidates in the test source at execution time.
`literal_ms` is a requested interval or timeout budget. A dynamic or default
duration is `null`. A branch may never execute. Other fixtures and wrappers are
outside the test-body scan. From a checkout run `python bench/wait_inventory.py tests`
for a wider scan. Older runs can lack source lines. Reading a profile never opens
source files referenced by the ledger.

JSON comparisons include `profiles.before` and `profiles.after`. Text comparisons
show the second profile. The CLI defaults to 15 entries per group, pytest and MCP
to three. [Access from MCP](mcp.md).

## Commands

| Command | What it does |
|---|---|
| `testence doctor [--target]` | check Python, the browser, the target and the login |
| `testence init` | a conflict-safe onboarding scaffold |
| `testence status` | the active package, project and settings |
| `testence run [-- PYTEST_ARGS]` | run tests under one run id |
| `testence prove` | the green run plus one per control, evaluated in strict mode |
| `testence debug NODE` | one test in a guarded process, with failure ARIA |
| `testence explore PATH` | the page's ARIA, unique Targets and kit lines |
| `testence watch -- CMD` | rerun a command on save |
| `testence inspect RUN` | what a run did, its packs and the target's build |
| `testence inspect RUN --timing [--json]` | [inspect and time a single run](reporting.md#inspection-with-timing) with one ledger read |
| `testence inspect RUN --compare BASELINE [--json]` | [changes in bound assertions](reporting.md#comparing-assertions) from BASELINE to RUN |
| `testence report RUN` | a self-contained HTML report |
| `testence timing RUN [OTHER]` | setup, call, teardown, API calls and waits; a comparison |
| `testence cases [--run RUN]` | manual cases against tests and outcomes |
| `testence export RUN --to allure\|ctrf\|junit` | an integration format |
| `testence export RUN --to allure --to junit --html -o DIR` | [several formats from one read](reporting.md#exporting-a-run) |
| `testence metrics RUN... [--series-manifest FILE]` | aggregate metrics and [compare first attempts](reporting.md#stability-across-runs) |
| `testence inventory RUN` | screen references from a run |
| `testence oracle suggest RUN` | the API checks a run implies |
| `testence plan validate\|prepare\|skeleton` | PlanSpec checks and test stubs from a case file |
| `testence plan validate PLAN --check-bindings . --draft-readiness --json` | Draft required check IDs and definition digests offline for review |
| `testence plan batch PLAN --group FILE [--previous REPORT] --json` | [Prepare cases on one screen](ui-quality.md) |
| `testence ci evaluate RUN --ui-plan PLAN` | [Require reviewed UI coverage](ui-quality.md) |
| `testence seed scaffold --openapi DOC` | cleanup fixtures from OpenAPI |
| `testence verdict validate\|submit`, `testence repair validate` | agent verdicts and repairs |
| `testence ci evaluate\|summary`, `testence delivery run` | CI receipts and uploads |
| `testence quality apply\|rollback\|summary` | multi-project quality packs |
| `testence agent install\|verify` | the portable agent skills |
| `testence mcp` | the MCP server |
| `testence auth export` | the login as a storage state |
| `testence capabilities` | what the engine declares |
| `testence bench -- CMD`, `testence demo run` | repeated timing, the proof demo |
| `testence corpus validate`, `testence release validate` | Testence maintainers only |
