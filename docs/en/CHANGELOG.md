# Changelog

See [PyPI](https://pypi.org/project/testence/) for published versions and
[upgrading](upgrading.md) for migration notes.

## Unreleased

- Per-test and shutdown deadlines can stop a stuck driver on Playwright
  1.66.1 again. Testence checks that the driver belongs to the current
  session. An attached browser remains under its launcher's control.

## 0.2.0 — 2026-12-29

- Testence now requires Playwright 1.62 or later. Playwright 1.49.0 could
  exhaust the driver heap on grouped checks and dispatch a change for a
  disabled option. Refresh the bundled Chromium after upgrading.

- UI evidence now requires explicit actionability flags and a zero child
  count. Missing checks, mismatched attempts and test-client writes inside
  protected UI actions or result checks can leave a passing test unverified.
  [Review the migration steps](upgrading.md) before comparing old runs.
- Reviewed actions can include file selection and native dropdowns. Use
  `expect_table` for a single visible table snapshot. The deletion helpers
  bind a mutation to a prior observation and an independent fresh read.
- Outcome waits reject changes to the declared alternatives or page scope
  during observation. A conflict between journal run IDs marks the run
  incomplete. Missing required engine measurements block timing comparisons.
- Browser reuse avoids an idle page in the built-in worker. Field and table
  diagnostics can use the assertion's own sample. Each new observation
  still reads the page. A loopback HTTP prerequisite can set a separate
  `connect_timeout_ms` without shortening the response timeout.

- [`ex.expect_together`](agent-workflow.md#simultaneous-checks-in-one-row)
  checks two to eight properties of one row at once, with individual
  evidence for exact text and button states.

- Experimental `testence.signals.NetworkSignals` records HTTP errors, failed
  and unfinished requests by role and step across sibling Playwright sessions.
  [Usage and limitations](agent-workflow.md#network-diagnostics-for-multiple-roles).

- Python callers can opt into `ReadinessScope` to run common checks
  and the current plan's HTTP prerequisites on each preparation.
  The default continues to check the full project.

- Ordinary `expect_text` can confirm rendered text in one Playwright
  query. Duplicate matches retain native diagnostics, including hidden
  copies.

- [`ex.expect_text(..., unique=True)`](ui-quality.md) checks the rendered
  result and uniqueness of the target and its `within` scopes together.
  A reviewed text rule can require this with `"unique": true`.

- `testence plan prepare --http-workers 2` overlaps independent HTTP
  checks on request. The default stays serial. Invalid HTTP status
  lists and malformed URLs fail validation. Unexpected probe exceptions
  report their type without potentially sensitive request details.

- Set `emulation.device_scale_factor` before launch to preserve density
  and resolution-dependent styles across screenshots in owned contexts.

- On Playwright 1.62.0, fresh diagnostic fingerprints for simple top-level
  CSS selectors use one page evaluation. Actions and assertions keep their
  original locators. Masked targets and malformed cache entries force a
  new diagnostic read in `once` mode.

- `verify` and `diff_views` reject non-mapping inputs before recording a
  result, including an invalid actual value with zero expected fields.
  Compare ordered lists by passing `{"items": rows}` on both sides.

- Pytest and `testence timing` separate elapsed time and counts for successful,
  failed and unclassified engine calls. JSON adds `wait_outcomes`. Legacy
  totals remain unclassified. Incomplete or inconsistent timing data yields
  a null breakdown. This does not change assertion results or assurance.

- Failure previews now identify non-ASCII spaces such as U+00A0 in the
  browser's inner text. Exact assertions still distinguish them from U+0020.
  Oracle errors and the HTML report show the declared source, including
  custom checks, and the report gives a reason for inconclusive reads.
- `expect_outcome` reads multiple semantic targets in a single Playwright
  query, including mixed role and test ID locators, semantic `within` chains
  and targets in the same frame. A screen transition between reads could
  previously hide a conflict, combine successive results or allow a stale
  action. The same query now includes simple CSS targets directly in the
  current page or frame. More complex CSS, CSS in a `within` chain and
  explicit `nth` positions still require separate strict reads.

## 0.1.0 — 2026-12-18

### Stable pytest and Chromium core

This is the first stable release for isolated Chromium replay with pytest,
local evidence, reviewed UI checks and CI assurance. Allure and TestOps
integrations remain experimental. Performance on a particular workload and
external adoption are outside the [support commitment](../../SUPPORT.md).

- `expect_outcome` now reads multiple top-level test IDs in a single
  Playwright selector query. Changing pages could previously hide a conflict,
  combine two successive states or allow an action on a stale result.
  Ambiguous matches, including hidden duplicates, still fail.
  Mixed locators, nested targets and frames retain separate strict reads.
- Rendered text checks use Playwright's visibility filter where available.
  Both strict matching and confirmation of visible text remain mandatory.

### Changes since 0.1.0a4

- Diagnostic snapshots for simple test IDs can now locate the first
  match without enumerating every labelled element on a large page.
  IDs containing characters outside ASCII letters, digits, hyphens and
  underscores retain literal attribute comparison.

- For untraced `expect_outcome` waits, Playwright 1.62.0 checks for
  delayed responses more frequently between 300 and 545 ms. The same
  deadline covers the signal and the strict scan of all outcomes.

- On Playwright 1.62.0, a plain top-level `data-testid` diagnostic
  snapshot can read the first match in one browser evaluation. Scoped
  targets, frames, custom attributes and traced runs retain the locator
  path. Actions and assertions continue to use Playwright locators.

- Playwright now uses the same fixed JavaScript function for element
  fingerprints and repair suggestions without a second call to `eval`.
  Malformed results cannot replace a stored fingerprint. A malformed
  candidate invalidates the suggestion list for that scan.

- On Playwright 1.62.0, the first lookup in an untraced `expect_text`
  with a budget of at least 500 ms avoids returning an unused element
  handle. The separate rendered-text check remains in place. Other
  versions use the public lookup.

- `ex.expect_outcome` uses short Playwright waits for a visible match
  or a duplicate and strictly checks all declared outcomes before
  accepting one. Traced runs keep frequent full checks to catch brief
  conflicts. Hidden duplicates and conflicting names still fail.

- `ex.expect_outcome` rejects a result returned after the deadline
  when the browser was busy during the check. It stops polling once
  the observation window closes.

- When a visible container already holds the required text in a hidden
  child, `expect_text` now checks rendering more frequently within the
  original timeout. Traced waits still use a single native confirmation.

- `testence timing` ranks tests by time spent probing for a client
  router before document loads. JSON reports `router_probes` by outcome
  for tests and workers. Older probe totals remain unclassified.

- Playwright substring checks can confirm a match inside one rendered
  text node without measuring the layout of every other fragment. Exact
  checks and matches spanning multiple nodes still inspect the full text.

- `testence timing --aggregate` reports the first and later attempts
  separately on each worker, with setup, call and teardown distributions.

- Playwright `expect_text` rejects a hidden message inside a visible
  container. Rerun affected tests to check the rendered text.

- Playwright checks for an exact count or URL can detect changes earlier.
  A count inside a frame now rejects an ambiguous frame selector.
- `testence timing` withholds the wall time percentage when recorded
  step targets or engine check, click or fill counts differ for a variant,
  or a step start or end has no matching event.

- `testence timing` reports folded API calls and the time spent observing
  state, including waits between reads. Comparisons with different polling
  counts withhold the wall time percentage.

- Playwright checks for a value, attribute or checkbox state use shorter
  intervals between initial reads under the original timeout.

- `plan batch` flags actions that conflict with the reviewed UI plan.
  Use an explicit `within` container for repeated controls on the same screen.

- `testence timing BEFORE AFTER` checks the recorded workload before showing
  a wall time percentage. It also compares attempt and page creation latency.

- Form login tolerates a slow initial read during its final check for a
  missing password field. A visible field keeps the original 300 ms limit.

- Playwright assertions for hidden elements, values, counts, checkboxes,
  attributes and URLs reject matches received after the timeout.
  `expect_hidden` checks for disappearance more often early in the wait.

- `testence timing RUN --aggregate` reports browser close times and
  deadline overruns per worker to help investigate a slow final attempt.

- Reviewed UI rules can require a [visible change](ui-quality.md#require-a-visible-change)
  through `transition_from`. CI identifies the extra UI step in the interval.

- Playwright checks enabled and disabled states more often early in the
  wait. Bound checks also reject a control that disappears as its state
  changes. An answer arriving past the state deadline cannot pass.

- Long tests now write the assertion list at attempt boundaries. Consumers
  reading individual steps should join to `test.start` by `proof_id`.
- A [reviewed save rule](ui-quality.md#prove-a-save) can require both a
  browser write and the original fresh response for the same entity.

- On Windows a transient directory cleanup error after a process exits
  can mask a launch failure. Testence now gives the empty gate directory
  a short time to disappear. The command still runs at most once.

- With negative runs, [CI summaries](ci.md#negative-proof-by-variant) show how many variants catch the defect. `--require-variant-proof` makes gaps fail `ci evaluate`.

- The optional [balanced schedule](configuration.md#balancing-the-initial-queue)
  limits large initial batches of slow tests. The controller streams earlier
  run ledgers for duration estimates.

- Reviewed [UI rules](ui-quality.md) accept `actions_after` for repeated
  user actions. The CI gate indexes completed actions once per attempt.

- Playwright [text and visibility checks](reference.md#synchronization) sample short UI
  updates more frequently within one timeout. Trace recording and checks
  with timeouts under 500 ms keep a single native wait.

- Long runs reuse prepared redaction patterns within a writer, updating them
  when the session adds a credential. [Timing](reference.md#latency-profile)
  uses controller wall time under xdist and supports `--aggregate` for a
  numeric report without test or environment identifiers.

- [UI quality](ui-quality.md) adds shared discovery via `plan batch` and
  reviewed coverage via `ci evaluate --ui-plan`. Bound UI assertions now need
  evidence of the matching browser check. Replay older UI runs for fresh proof.

- The [latency profile](reference.md#latency-profile) separates worker and
  test setup, including page creation, emulation, observers, trace recording,
  authentication and the first navigation. Browser isolation is unchanged.

- [Stability across runs](reporting.md#stability-across-runs) in `testence metrics`
  compares first attempts under matching conditions and reports retries,
  control runs and missing evidence separately. `--series-manifest` labels
  saved experiments. New runs record the page reuse mode.

- [Parallel debug](authoring-loop.md#declare-isolated-parallel-replay) in CLI
  and MCP now refuses grouped tests without `--dist loadgroup`, checks each
  worker's collection and reports actual assignments. Recorded pytest runs
  warn when xdist ignores groups. Custom oracles using `request.node.nodeid`
  keep their assertion bindings under `loadgroup`.

## 0.1.0a4 — 2026-12-13

### Waiting for reactive pages

- `ex.wait_for_view` checks the counter, rows and loading indicators in one DOM
  sample. `ex.wait_for` waits for a single condition. [Examples](reference.md).
- `ex.expect_ws` matches incoming text frames after a mark, including JSON fields
  and Socket.IO events by namespace. `gate.wait_for_dropped` observes blocked
  requests while offline. Verify the resulting UI or backend state separately.
- [MCP](mcp.md) adds `testence_wait`, `testence_wait_view`, `testence_ws_mark`
  and `testence_wait_ws`. On polling pages, opt into `settle=false` for snapshots
  and clicks and wait for a specific effect. The default stays `true`.
- In 12 paired [React searches](../audits/2026-12-13/reactive/README.md)
  with 300 ms of added latency, median time fell from 835.8 to 584.1 ms.
  On a [synthetic polling page](../audits/2026-12-13/realtime/README.md),
  median MCP snapshot-to-result time fell from 3123.2 to 214.9 ms with an
  explicit text condition. Both modes passed 36/36 runs each.

### Finding slow steps and writing tests

- Recorded pytest runs highlight expensive steps, operations and possible fixed
  waits. Inspect [profiles](../audits/2026-12-13/profiler/README.md) with
  `testence timing RUN_DIR --top 5`, `--json` or `testence_inspect` in MCP.
- New [kits](kits.md) cover MUI Autocomplete, Ant Design Table, Vue Teleport
  dialogs and Angular Material MatSelect. MCP snapshots accept `components_only`
  for quick discovery. Verify locator uniqueness before using the result.
- Skill pack 0.1.29 includes the new waits and profiling guidance.

### Added

- Readers: `ex.text`, `ex.texts(minimum=)`, `ex.count`, `ex.is_visible`, `ex.attribute`,
  `ex.box(settled=)` and `ex.boxes`, `ex.url`, `ex.storage_item` and `ex.read_js` return
  what the page shows as one recorded step each ([engine capabilities](engine-capabilities.md#readers)).
  A reader is strict like a click, fails with what its target matched, records the size
  of what it read (`read` on `step.end`) and never the value, and leaves the page fit to
  hand on under `page_reuse: module`, which `ex.native` does not. `testence.engine.Box`
  is the box a reader returns.
- Actions: `ex.double_click`, `ex.right_click`, `ex.click(modifiers=[...])`, `ex.drag_by`
  (an offset with a real pointer), `ex.drag(html5=True, handle=)` (the HTML5 events one
  frame apart, for rows outside the viewport and grips), `ex.type` (key by key at the
  caret), `ex.set_viewport` and `ex.viewport`, `ex.reload`, `ex.set_storage` and
  `ex.new_page` (a second tab of the same login)
  ([engine capabilities](engine-capabilities.md#actions-beyond-click-and-fill)). A resized
  window or a tab from `ex.new_page` keeps the page from being handed on;
  `ex.switch_page` brings its tab to the front. The author skill
  reaches for readers and these actions before `ex.native`.
- A deadline per test: `--testence-test-timeout S`, `TESTENCE_TEST_TIMEOUT`,
  `test_timeout_s` or `@pytest.mark.testence(timeout_s=)`
  ([configuration](configuration.md#a-deadline-per-test)). A test past it fails with
  the phase and where it was, a `test.deadline` event records the stack, and the
  process goes on: Python code takes `DeadlineExceeded`, a browser call that never
  returns ends when the processes Testence started are killed, and the next test
  starts a browser again. Nothing is retried. A killed engine's `stop()` no longer
  calls into its client.
- The target's build: `target_info` in `testence.json` names a read-only endpoint, read
  without logging in when the run starts and when it ends
  ([configuration](configuration.md#the-targets-build)). `target.info` events carry the
  named JSON Pointer fields (or the clipped body) and `changed` when the build moved
  during the run; `inspect`, the HTML report, `ci summary`, Allure's environment and
  JUnit properties show it. An unreadable endpoint is recorded, never fatal.
- Manual cases: `cases` in `testence.json` names Markdown case files, a test names the
  cases it automates with `tms={"cases": [...]}`, and `testence cases [--run RUN_DIR]
  [--markdown|--json] [-- PYTEST_ARGS]` lists every case with its tests and outcome, the
  automated count per file, priorities and removed cases, from a run or from a
  collection that runs nothing ([reporting](reporting.md#manual-cases-in-markdown-files)).
  A marker naming a case no file has exits 3.
- Kits ([kits](kits.md)): `koobiq.dialog`, `side_panel` and `confirm` take `header="any"`
  for a title the product draws itself (a heading or a paragraph) and `exact=False` for a
  header holding the title and a caption; `koobiq.select` reads `required` from its label
  when it is not given; `react_select.single/multi(nearby=True)` find a field by the text
  next to it; `testence.kits.codemirror` reads, replaces and types into CodeMirror 6
  editors, and discovery recognizes them; `xyflow.node().open()` double-clicks without
  `ex.native`. `ex.read_js(..., target=)` calls the function on one element. The kit
  stand has each of them; the Koobiq 0.38.0 receipt was redone on the new stand.
- `testence timing RUN_DIR [OTHER] [--json]`: setup, call and teardown summed and per
  test, the test's API calls and the waits for the page, the slowest tests first; with a
  second run, the change test by test. A GitLab CI template next to the GitHub Actions
  one ([CI](ci.md#gitlab-ci)), and a [reference on one page](reference.md) of every step,
  fixture, marker option, pytest option, setting and command, checked against the code.

## 0.1.0a3 — 2026-11-05

Breaking first: `--attachments full` (the default) and the live Allure stream no longer ship
the trace, the video or binary attachments, which are stored unredacted; `--attachments raw`
ships them where that data may leave the machine ([upgrading](upgrading.md#after-010a2)).

The release for suites that run every day. A test that only calls the API runs without a
browser and the API client keeps its connections; a module's tests can share one tab;
navigation goes through the app's router; `testence prove` runs strict mode in one command.
Component kits address react-aria, Koobiq, react-select and React Flow, and discovery prints
the kit line for what it sees. Authoring generators turn a case file into a plan with test
stubs and an OpenAPI document into cleanup fixtures. Secrets are masked by variable name,
outside values and inside HTML, XML and CSV attachments.

### Added

- `testence prove`: strict mode in one command. Runs the project, then once per declared
  negative control, evaluates them as `ci evaluate --quality-mode proven` and writes one
  receipt. Same exit code as `ci evaluate`. A green run that is not green stops the command;
  control runs never repeat. A control whose failures are mostly on claims it does not target
  is flagged in `prove`, `ci summary` and the receipt (`quality.negative_proof.controls`); the
  gate is unchanged.
- API-only tests run without a browser ([ADR-0036](adr/0036-browserless-api-tests.md)). A test
  that asks for `testence_api` without `ex` or `testence_engine`, with a login over HTTP,
  starts no browser; its calls, waits and failure pack are recorded as before. A browser asked
  for later in the same test gets the session and owns the test's evidence.
- `ApiClient` keeps one connection per origin alive. A POST or PATCH is never repeated on a
  broken connection; a GET, PUT or DELETE is repeated once on a new connection when a
  kept-alive one closed while idle.
- The session cache works without a role: identity is `session_identity_field` (dot paths)
  plus an optional `session_id_field`, and the role is checked only when
  `session_expected_role` is set.
- Ledger durability per test ([ADR-0037](adr/0037-ledger-durability-per-test.md)): events are
  flushed one by one and synced to disk at the end of each test, on a failure and on close.
  `evidence.durability: "step"` keeps the fsync per event.
- `ex.expect_settled(target)` waits until an element stops moving and is inside the viewport,
  so a measurement does not catch an opening animation.
- `page_reuse: module` ([ADR-0038](adr/0038-page-reuse-within-a-module.md)): tests of one
  module with the same login share one tab. Between tests the network taps and the storage
  keys named by `ex.reset_storage(keys)` are reset; a failure, a lost login, a crashed page or
  anything a test cannot hand on ends the sharing. Opt-in.
- `ex.open(route)` pushes the route to the app's router when the app is mounted and loads the
  document when the router does not react within 500 ms.
- The render probe after `goto` waits for the next step: a step with a target skips it, while a
  step without a target and a check of absence (`expect_hidden`, a count of zero) run it first.
- `evidence.fingerprints`: `every-green` (default) takes an element fingerprint after every
  green step with a target; `once` skips that browser call when the store already holds it.
- `--testence-schedule longest-first` starts the slowest modules first under xdist, from the
  durations of earlier runs; the tests of a module stay together.
- Component kits, `testence.kits`: react-aria, Koobiq (`@koobiq/react-components`
  `>=0.37,<0.39`, checked on 0.37.0 and 0.38.0), react-select and React Flow, composed from
  `ex` steps and checked against a conformance stand built from the real packages.
  `testence explore` and the MCP snapshot list the components they recognize with a runnable
  kit line for each.
- Authoring generators. `testence plan skeleton` turns a Markdown case file into a PlanSpec and
  pytest stubs bound to it. `testence seed scaffold --openapi` writes temporary-object fixtures
  whose cleanup deletes dependents first and reads every page of a list.
  `testence inventory <run>` builds a per-screen Markdown reference from a run's ledger.
  `testence watch` prints each iteration's exit code and time. Skill pack 0.1.27.
- The first hour. A failed form login says what the page said: visible alerts, the
  message of each field marked `aria-invalid` and error text by the form, plus the
  form's ARIA tree, redacted like evidence; `LoginFailed` carries them as
  `page_errors` and `form_aria`, and `doctor --target` and `auth export` add the
  page's words to their one-line report. `testence doctor` says every 15 seconds that
  a browser start or a login is still running, where it used to fall silent for up
  to 90 seconds, and names a browser start that hangs instead of printing the probe's
  script; with `--json` it prints only the JSON. `TRIAGE.md` opens with the error,
  the page and which section to open, and the judge's instructions follow.
- MCP answers like the `ex` steps. A failed `testence_click` or `testence_fill`
  returns the step's message, with what the target matched, targets that address
  similar elements and Playwright's call log, instead of the first line of the
  engine's exception; `target` and `matches` come as fields. Arguments are checked
  against each tool's `inputSchema`, now with `additionalProperties: false`: an
  unknown key or a wrong type is named. `testence_doctor` with a failed check returns
  `isError: true`. A client that sent extra keys gets an error where they used to be
  ignored.
- Parallel safety on a shared target ([ADR-0034](adr/0034-parallel-safety-on-a-shared-target.md)).
  Skill pack 0.1.22 adds `references/parallel-safety.md` to the author skill: inventory
  the target's shared state, derive each case's footprint from the `net` and
  `api.request` events of a serial run, classify it as parallel, grouped, serial or
  excluded, and prove the class with repeated parallel runs, a neighbour process
  writing foreign data and a cleanup audit. A failure seen only in parallel
  reclassifies the case; it is never rerun.
- A failure traceback starts at the test. When Testence took part in a failure, the
  frames of Testence and Playwright below the test's deepest own frame are hidden, a
  failed step no longer prints its cause chain (its message already carries the cause
  and the call log), and a `testence` section says how many frames were hidden. A
  failed `ex.click` went from 191 lines with the test line 94th to 16 with it 6th; the
  ledger's `error_trace` is shortened the same way. `--testence-full-trace`,
  `TESTENCE_FULL_TRACE=1` or pytest's `--full-trace` keep every frame. A failure
  inside a Testence fixture, or in Playwright called directly, keeps its full trace.
- `ex.ws_gate(pattern, protocol="socket.io" | "raw", drop=None)` makes the test's tab miss
  server pushes while the socket stays open ([ADR-0035](adr/0035-websocket-gate.md)).
  `gate.go_offline()` and `gate.go_online()` are recorded steps; offline, Socket.IO
  event packets are held back while pings, pongs and acknowledgements flow. Each switch
  first decides frames already queued under the state they arrived in. Held frames never
  reach `wait_for_ws`. A new `websocket.gated` event records installation, each switch
  and a summary with counts; capability `browser.websocket_mock`. Skill pack 0.1.24
  points the author skill at it.
- `testence init` declares a `drop-save` control in `testence.json`, and the onboarding
  test applies it. `testence demo run` adds a fourth run, `negative_control`: the green
  test with its save broken on purpose, accepted only when it fails on
  `onboarding.proof.recorded`. The demo receipt schema now describes the receipt
  `demo run` writes: four runs, `pack`, `pack_files`, `artifacts` and `cleanup`.
- `testence ci summary RUN_DIR [--negative-run DIR]` prints what a run proved as
  Markdown: required claims backed by verified assertions, tests whose proof is not
  verified, flaky tests, claims with a negative proof when negative runs are given, and
  the pass count last, labelled as no argument. The CI template appends it to the job
  summary; [CI](ci.md) shows how to post it as a pull request comment instead.
- Negative proof ([ADR-0033](adr/0033-negative-proof.md)). A `controls` entry in
  `testence.json` names a way to break the target and the claims it falsifies.
  `testence run --control NAME` (pytest `--testence-control`) runs with it, records it
  in `run.start`, and exposes it to tests as the `testence_control` fixture.
  `testence inspect` and the HTML report mark such a run and list each targeted claim
  as `proven`, `stayed_green` or `wrong_reason`. `ci evaluate --quality-mode proven
  --negative-run DIR` requires a negative proof of every required claim and writes
  `quality.negative_proof` into the receipt. `ci evaluate` refuses a run made with a
  control in every mode. Skill pack 0.1.21 records the control in the proof sequence.
  The CI receipt schema now also lists `flaky`, which receipts already carried.
- Every call of `testence_api` and of an actor's `api` is recorded as an `api.request`
  event: method, URL, status or transport error, timing and request/response bodies,
  redacted and then clipped to 4 000 characters; headers are never recorded. The calls
  are in the failure pack's `events.json` and in Allure as steps (`POST /api/v1/widgets
  → 422`) with `request.json` and `response.json` attached, so a failed seed shows what
  it sent and what came back. A failed test that used only `testence_api`, without
  `ex`, now gets a failure pack too. An oracle's polling is recorded as its first and
  last read, the last with the number of attempts.
- Skill pack 0.1.20: authoring takes every expected value from the PlanSpec or the
  test's own seed, never from what discovery or a first run showed, and stops with an
  open question instead of guessing an ambiguous outcome. Planning requires a concrete
  `expected` per required assertion. AGENTS.md and CONTRIBUTING list what must never
  be done to turn a check green, and the pull request template has a review section
  that only a person ticks. Run `testence agent install` to update installed skills.

### Security

- Values of environment variables with secret-looking names (`*TOKEN*`, `*SECRET*`,
  `*PASSWORD*`, `*PASSWD*`, `*API_KEY*`, `*PRIVATE_KEY*`, `*CREDENTIAL*`) are masked in evidence
  without being listed in `evidence.redact.env`. Values shorter than 8 characters, booleans and
  numbers are skipped. `testence doctor` lists the names; `evidence.redact.auto_env: false`
  turns it off.
- A known secret is also masked in the spelling pytest gives a parameter id, in a traceback cut
  at its tail and in stored element fingerprints, including credentials learned at login.
  Fingerprint entries of tests whose id was masked are keyed with a digest.
- Attachments in HTML, XML and CSV/TSV are masked by structure: secret form fields and meta
  tokens in HTML, secret-named elements and attributes in XML, columns with secret headers in
  CSV. The file keeps its structure, and the text rules still run afterwards.
- The default export (`--attachments full`) and the live Allure stream shipped the
  Playwright trace and video, which hold the typed password, auth headers, cookies and
  bodies unredacted, and binary attachments. They now ship only with the new
  `--attachments raw` ([upgrading](upgrading.md#after-010a2)).
- An ARIA snapshot (`aria.txt`, the MCP snapshot, a failed step's hint) printed the value
  of a password or one-time-code field whose label was not English for "password":
  `Passwort`, `Пароль`, `Password confirmation`. Such values are now masked by the field's
  type and autocomplete hint, whatever its label.
- `base_url` with `user:password@` reached `run.start`, packs and the Allure environment.
  The password is now dropped from the settings description and redacted in any text.
- Login cookies and stored tokens were not registered as run secrets, so a session cookie
  in an assertion message reached the ledger and exports; they now are (values of 8
  characters or more), for `testence_actor` sessions too.
- Redaction now covers `Authorization` with any scheme (`Token`, `ApiKey`, `Digest`), the
  whole of a quoted value (`password = 'correct horse ...'` kept all but the first word),
  names after an escaped line break in repr()ed text (`\npin: ...`), known secrets in
  URL-encoded, JSON- and repr-escaped form, PEM private keys, and Stripe, Google, npm and
  Slack webhook tokens.
- `testence auth export` restricts the session file to the current user on Windows, where
  the 0600 mode bits restrict nothing, and refuses to write it when it cannot.
- `testence init` writes `runs/.gitignore`, so run evidence and the cached login session
  stay out of version control.

### Fixed

- `PlaywrightCdpEngine.stop()` no longer waits forever: closing the context, the browser and the
  driver each have a deadline (20 s, `TESTENCE_CLOSE_DEADLINE_S`). On a timeout the engine ends
  the browser and driver it started, never an attached browser, and records the step in the
  evidence as `close.deadline_exceeded`.
- `agent-workflow.md` lists what `testence agent install` writes: the skill root per
  client, every skill file, `.testence/agents.json` and the lock. It used to promise a
  repository instruction, a project config and a seed test, which the installer never
  wrote; those come from `testence init` or from you. A test compares the list with the
  installer for each client. Skill pack 0.1.25: the plan skill runs `testence plan
  prepare` and says that an `api`, `a11y`, `visual` or `custom` oracle needs a
  `readiness` block in `testence.json`, with an example; without it `prepare` blocks
  the plan.
- A raw `route_web_socket` inside `ex.native` that held back server frames left them in
  the WebSocket buffer: `wait_for_ws` returned frames the page never received, and the
  ledger did not say the socket was routed. The frames the handler sends are now the
  buffer, and `websocket.gated` records the route with `source: native`.
- A test marked `xdist_group` and run with `--dist loadgroup` kept pytest-xdist's
  `@<group>` node ID suffix in its identity: the ledger's `test`, the case and variant
  IDs, the Allure full name and history ID and the `testence_namespace` marker all
  differed from a serial run, and two variants of one test got two case IDs. Testence
  now removes the suffix, rebuilt from the test's own markers, so a parameter value
  containing `@` is kept. Skill pack 0.1.23 restores grouped cases in the parallel
  safety procedure ([ADR-0034](adr/0034-parallel-safety-on-a-shared-target.md)).
- `testence doctor` with video on could report a working browser as broken on Windows
  (`WinError 267`): the recorder still held the `.webm` when the probe removed its
  temporary folder. The folder now outlives the browser and its removal cannot fail
  the check.
- Windows launch gates wait within the existing deadline when their PID marker is
  temporarily unreadable; permanent denial times out before project code starts.

- The warning about sensitive parameter IDs no longer repeats the parameter value;
  escaped Unicode IDs are detected too. Use explicit safe IDs to protect other reporters.
- `oracle suggest` wrote a save snippet that could not prove the save: it read an id
  the test chose before the click (only a row that already existed can have it), named
  the recorded run's origin, imported nothing and, without fields, swallowed its own
  closing brackets in a comment. `save_and_verify_state` now accepts
  `read=lambda created: ...` and `expected=lambda created: ...`, bound to the response
  of the save it made, and the snippet uses them; it pastes and proves the created row.
- `ExpectedState.absent(..., entity_id=...)`, the snippet for a DELETE, never passed: the
  binding was checked on the empty answer that proves the absence.
- Request bodies were never captured, even with `network_bodies` on: Chromium lists no
  `content-length` on a request. `oracle suggest` now sees the keys the test sent.
- The author skill and the docs proved a save with `ex.verify_state` on a seeded row
  after the click, which is `verified` without any save; they now use
  `save_and_verify_state` bound to the created row and import what they use.
  Skill pack 0.1.19.
- `testence explore` refuses anything but a path on `base_url` or an http(s) URL. Git
  Bash rewrites `/` to `C:/Program Files/Git/`, and `explore /` mapped that folder as a
  file:// page and exited 0; the error now names `MSYS_NO_PATHCONV=1`.
- `testence agent verify` before any install said `drift` with every file missing; it
  now says the pack is not installed and prints the install command. `agent install`
  and `agent verify` print a short summary instead of the receipt (`--json` keeps it).
- A failed `testence run` prints `next: read what failed: testence inspect runs/<id>`;
  `inspect` of a bare run id points at `runs/<id>`.
- `doctor --target` names a `base_url` without `http://` and flags an HTTP 4xx/5xx
  answer from it.
- Loading the plugin no longer starts a host metadata query or background thread.
  Run and visual profile consumers collect the exact platform description lazily;
  concurrent consumers share the cache and provider errors propagate without a retry.
- Input fingerprints infer roles from the input type instead of always using
  `textbox`, so checkbox/radio and other named controls generate usable candidate
  addresses. Resolved datalists produce comboboxes; inputs without a supported role
  use the existing address fallback. Explicit roles keep precedence.
  Search inputs with unresolved `list` attributes use a stable test ID or CSS ID
  candidate across supported Playwright versions, or are omitted without one.
- Click/fill step evidence now identifies the DSL producer, engine type and whether
  the engine method was not called, raised or returned; generic intent steps remain distinct.
- Failure packs now include bounded, sanitized execution history from the same proof
  and attempt, with source references and explicit omissions in `events.json`.
- Nested pytest checks now own their process trees, with a 300-second default deadline
  and bounded stdout/stderr on timeout. Descendants holding inherited output handles
  cannot keep cleanup waiting indefinitely. The frozen lifecycle corpus is unchanged.
- The quality transaction crash test publishes its worker PID marker atomically, so
  the parent cannot observe an empty file before killing the worker.
- [MCP](mcp.md) listed seven tools; `testence_status` and `testence_debug` are now in the
  table, and a test keeps the table equal to what the server offers.
- Two README links to the authoring loop were relative and broke on the PyPI page; a test
  now keeps every README link absolute.
- `testence run --project . -- -q` (options without test paths) runs pytest's default
  discovery, which skips the hidden `.testence/examples`, and ended with an empty run and
  no word why. A run that collects no tests now says how to name them.

## 0.1.0a2 — 2026-10-12

The launch-hardening release. The API oracle now works on token single-page apps and
proves deletions. `ex` logs in by default. The release adds oracle discovery
(`testence oracle suggest`), several users per test, request mocking that cannot pass as
proof, a narrow MCP server, a JUnit exporter and live Allure TestOps streaming. Over a
hundred fixes are listed below; the security ones close credential leaks to third-party
origins and to evidence. Breaking changes and how to keep the old behaviour:
[upgrading from 0.1.0a1](upgrading.md).

### Added

- Authoring loop ([short iterations](authoring-loop.md)): `Target(..., within=...)` scopes
  a control to a dialog or row, nested scopes included, and a duplicate names every match
  with its index. `testence explore URL --json` maps a page once: ARIA, uniqueness counts
  and data rows, redacted. `ex.input_value(target)` reads a field strictly.
  `with ex.expect_outcome({...}, expected=...)` observes which declared result an action
  produced instead of guessing from a timeout.
- `testence debug <node>` replays exactly one case in a fresh process, with a guarded
  collection (pinned node ids and test-file hashes; more than one case is refused unless
  `--allow-multiple`). It returns bounded failure triage, evidence paths and phase
  timings. `testence status` reports the installation. MCP gains `testence_debug` and
  `testence_status` ([ADR-0031](adr/0031-guarded-debug-response-adapters.md)).
- `ex.rewrite_response(pattern, transform)` adapts JSON at the CDP response stage while
  the browser sends its original request, so a multipart upload keeps its exact bytes.
  Adapted traffic is marked mocked and cannot prove persistence.
- `--testence-browser-reuse` (or `extra.browser_reuse`): one owned browser per pytest
  worker and a fresh context per test, opt-in. Attached, persistent and warm
  configurations are refused ([ADR-0032](adr/0032-worker-browser-reuse.md)).
- Skill pack 0.1.18: `testence-author` maps a page with `testence explore`, scopes
  duplicate controls with `within=` and proves one case with `testence debug` before a
  full run.
- `testence mcp`: a narrow MCP server (stdio) with seven tools for the write-and-prove loop:
  doctor, snapshot (elements with ready-to-use, uniqueness-checked `Target`s), click, fill,
  run, inspect and oracle suggest. Page text is redacted, values are never echoed and
  nothing calls a model. See [MCP](mcp.md). Skill pack 0.1.17.
- `ex.expect_request(...)`: `with ex.expect_request("/api/widgets", method="POST") as sent:`
  scopes a request and its response to the block that causes them; a request that never
  went out fails the block. `testence auth export` logs in once and saves the session
  (owner-only) for `auth: "storage-state"`.
- `testence agent install --client opencode`: OpenCode reads `.agents/skills`, so it shares
  Codex's directory; asking for both writes each file once.
- `auth: "module:factory"` builds the login from the project's own code (`factory(settings)`
  returns an `AuthAdapter`), so an SSO or a signed request needs no fork; and
  `auth: "storage-state"` starts from a saved Playwright session, with
  `AuthContext.storage_state()` to export one. `doctor --target` does not demand
  `TESTENCE_USER` for either. The auth guide says what one account does under xdist.
- [Your first test](first-test.md) (ten minutes, no PlanSpec) and a [glossary](glossary.md)
  that says, among other words, that `unverified` is not a failure.
- `ex.attach(name, data)` and `allure.attach` keep a test's own file (payload, log, picture)
  with its evidence and ship it in the Allure, CTRF and JUnit exports. Text is redacted,
  a binary file is stored as given and only a `full` export ships it. Skill pack 0.1.15.
- `ex.route(pattern, status=, json=/body=, abort=)` answers requests from the test
  (`browser.network_mock`). Each mock is recorded (`network.mocked`) and its responses
  are marked `mocked`; `save_and_verify_state` and `save_and_verify` refuse a mocked
  response as the mutation instead of accepting it. Skill pack 0.1.16.
- `testence_actor(role)`: more than one user in a test. Roles declared under `users` in
  `testence.json` log in with their own credentials and get their own `auth`, `api` and,
  on demand, `ex` on a browser context of its own, isolated from the main session; every
  role's credentials are redacted. For permission checks and "another user sees my
  change". Skill pack 0.1.14.
- `ExpectedState.fields(description, {...})` says a stored entity holds these values and
  names each field that differs ("state expected 'saved', the API has 'draft'"); an
  `OracleFailed` from `verify_state` carries that reason. The `testence init` scaffold,
  the bundled example and the docs use `ex.verify_state` with a fresh read instead of
  `urlopen` and `request.node.nodeid`. Skill pack 0.1.13.
- `testence oracle suggest <run>` proposes the API check a finished run implies: per
  successful mutation, the read that proves it (the app's own traffic first), the fields
  to compare and a `save_and_verify_state` call; a delete gets `ExpectedState.absent`.
  The run records a `net` event per test (templated paths and body keys, never values).
  Skill pack 0.1.12: `testence-author` asks the run instead of guessing endpoints.
- A copy-paste GitHub Actions workflow ([CI](ci.md), `docs/examples/github-actions.yml`)
  that the repository's own CI runs as written against a `testence init` project; an
  [upgrade guide](upgrading.md) from `0.1.0a1`; the README shows a real report of the
  quick start's false-green demo.
- `api_auth_from_storage` sends the token a single-page app keeps in `localStorage` or
  `sessionStorage` with the same-session API oracle. The oracle read as nobody on such
  apps and every check was `inconclusive` on HTTP 401; that reason now names the setting.
- `ExpectedState.absent(...)` proves a deletion: a non-HTML 404 or an empty JSON value
  is the observation, while 401/403, HTML and non-JSON stay `inconclusive`.
- `testence doctor --target` reaches `base_url`, checks the credentials and tries the
  login once; `doctor` says what it is starting before the browser probe.
- Skill pack 0.1.11: `testence-author` configures `api_auth_from_storage` for a 401 on a
  SPA and proves deletions with `ExpectedState.absent`.
- Skill pack 0.1.10: `testence-author` knows that `ex` is logged in and marks tests
  of the login page or public pages `anonymous=True`.
- `ex.drag(source, destination)` drags an element onto another: HTML5
  drag-and-drop and mouse-driven controls alike. A failure names what both the source
  and the destination matched. Skill pack 0.1.9 lists it for `testence-author`.
- Skill pack 0.1.8: `testence-author` uses `ex.clock.run_for` for self-rescheduling
  timers and reads what a failed step's target matched before changing it.
- `ex.clock.run_for(ticks)` advances fake time and fires every timer on the way, so a
  countdown that schedules its own next tick finishes; `fast_forward` fires each due
  timer once.
- `--testence-reruns N` (`TESTENCE_RERUNS`) repeats a failed test up to N times with
  no extra dependency. Every attempt is its own recorded attempt with its own
  evidence, also under pytest-rerunfailures; a pass after a repeat is `flaky` in `inspect`, CTRF (`retries`, `flaky`,
  `retryAttempts`), Allure (retries under one `historyId`) and JUnit properties, and
  `testence ci evaluate --flaky fail` fails it ([reporting](reporting.md#reruns-and-flaky-tests)).
  Before, all attempts shared one attempt id and the first failure's pack was attached
  to the final pass.
- `testence export --to junit`: JUnit XML with Testence identity and case-id
  properties, `<failure>`/`<error>` split like Allure, step intents and redacted
  evidence files ([ADR-0028](adr/0028-junit-exporter.md)).
- `@pytest.mark.testence(tms={"testrail": "C123", "xray": "PROJ-12", ...})`
  declares test-management case ids; they reach JUnit (`test_id`, `test_key`,
  `testrail_result_step`, `tms.<system>`), Allure labels and CTRF labels.
- `evidence.trace` and `evidence.video` (`off`, `on`, `retain-on-failure`) keep a
  Playwright trace and a video per test, listed on `test.end` as `recordings`. They
  are raw, marked `redaction: none`, and only a full export ships them.
- `emulation` settings: device descriptors, locale, time zone, geolocation (granted with
  its position), permissions, colour scheme and user agent for every context Testence
  creates, recorded in the run fingerprint, behind a new `browser.emulation` capability.
- `with ex.soft("<intent>"):` runs every check in the block and fails once at the
  end with `SoftAssertionsFailed` listing the failed ones; each is still a failed step
  marked `soft`. Actions and browser errors are not softened.
- Tabs: `ex.switch_page(index)` or `ex.switch_page(url_contains=...)`, which waits
  for a tab the application is opening, and `ex.close_page()`.
- Fake time: `ex.clock.install`, `fast_forward`, `pause_at`, `resume` and
  `set_fixed_time` over Playwright's clock, behind the new `browser.clock`
  capability.
- DSL checks `expect_value`, `expect_count`, `expect_enabled`, `expect_disabled`,
  `expect_checked`, `expect_attribute` and `expect_url(contains= | equals=)`, and
  steps `press(key, target=None)`, `check`, `uncheck`, `hover` and
  `select(target, label=...)`. Each is an intent step with evidence; checks are
  exact. [Testing a feature](testing-a-feature.md) lists the whole vocabulary.
- Skill pack 0.1.7: `testence-author` prefers the DSL, lists its checks and actions,
  groups screen facts in `ex.soft`, drives timers with `ex.clock`, and says when to use
  `ex.native`.
- `with ex.native("<intent>") as page:` hands the Playwright page to code the DSL does
  not express, inside one recorded step with a `native.used` event
  ([ADR-0027](adr/0027-native-escape-hatch.md)).
- Evidence: `evidence.redact` in `testence.json` adds or exempts field names and URL
  parameters, names environment variables whose values are redacted, and opts into email
  and phone redaction. `evidence.mask` paints listed elements black in every screenshot,
  including visual baselines ([ADR-0024](adr/0024-evidence-redaction-policy.md)).
- `testence export --attachments full|minimal|none` limits which pack files an export
  ships.
- Allure TestOps: `--testence-allure-results DIR` streams each result as its test ends,
  byte-identical to the post-run export, so `allurectl watch` fills the launch live and a
  killed job keeps its finished results ([ADR-0026](adr/0026-streaming-allure-export.md)).
- Allure: identities follow allure-pytest (`export.allure.naming: allure-pytest`), so a
  migrated suite keeps its TestOps cases and history; `@allure.*` metadata is read without
  allure installed; `@pytest.mark.testence(allure_id=..., title=..., severity=...,
  labels=..., links=...)` works without a PlanSpec. Cards gain the suite tree, readable
  redacted parameters ([ADR-0025](adr/0025-parameter-display-values.md)), failed/broken
  status, the full trace, PlanSpec scenario titles and claims, `categories.json`, the
  failure screenshot on the failed step and `evidence.screenshots: always`.

### Security

- MCP responses and errors now pass the project's redaction as a whole: a URL, the
  description of a clicked target or an exception could carry a secret past the
  per-field masking. A broken privacy configuration hides the details.
- MCP accepted an absolute `project/../outside` path as inside the project. Paths are
  resolved before the containment check.
- Bearer and Basic auth headers were set on the whole browser context, so the token or
  the password went with every request the page made, to any origin: a CDN, analytics,
  a font host. They now go only to `base_url` and `api_allowed_origins`, as with
  `ApiClient`; header auth without either is refused.
- A settings profile replaced every table of the base file it restated, so a profile
  that added one `extra` key dropped the base's `evidence.redact` rules and the secrets
  they mask reached that profile's evidence in clear text. Profiles now merge table by
  table.
- A readiness `http` check accepted the answer of another host it was redirected to,
  while its report named only the configured URL. It now fails with "redirected to
  another origin".
- On Windows the optional session cache kept the folder's inherited ACL; the mode bits
  it set restrict nothing there. The file is now restricted to the current user before
  the session is written, and no cache is kept when that is not possible.
- `report.html` embedded the ledger in a `<script>` block without escaping `<`, so a
  console message, URL or page text containing `</script>` closed the block and ran as
  script when the report was opened. The embedded JSON now escapes `<`, `>`, `&`,
  U+2028 and U+2029.
- Evidence redaction matched only exact key names, so `authToken`, `sessionToken`,
  `X-Api-Key`, `csrfToken`, `pwd`, OAuth `code` and `session` URL parameters, JWTs and
  provider tokens in free text, card numbers, and secrets named in data such as an
  oracle diff `{"field": "authToken", ...}` could reach the ledger, the pack and an
  Allure upload in clear text. Names are now matched by their parts and values by their
  shape. Export and report apply the recorded policy again, so evidence written by an
  earlier release leaves redacted.

### Fixed

- `page.route` and `context.route` answers inside `ex.native` were invisible to the
  oracle, so a fulfilled save could pass as persistence. Native fulfil and abort are now
  recorded as mocked ([ADR-0030](adr/0030-native-network-provenance.md)); `continue_` and
  `fallback` are not substitution.
- Oracle identity: a boolean id, correlation id or revision matched a numeric one
  (`True == 1`) and could bind the proof to the wrong entity.
- `ExpectedState.fields`: a missing field matched the literal expectation `<missing>`,
  the diagnostic placeholder; changing the dict passed in, or the public document, after
  the fact could weaken the expectation. Presence is checked apart from the value, and
  expectations are deep copies.
- The MCP `testence_run` deadline killed only the CLI; pytest and the browser could
  outlive it, and the partial run reference was lost. The run now owns its process tree
  (a Windows job, a POSIX process group) and a timeout returns the incomplete run
  ([ADR-0029](adr/0029-owned-mcp-run-deadlines.md)).
- A JSON-RPC request whose `params` was a list, a string or a number stopped the MCP
  stdio server; it is now error `-32602` and the stream continues.
- Redaction read a `Target` named "Password" as a secret pair and lost its role, which
  made the target unusable.
- A missing FFmpeg for `evidence.video` advised installing a browser; it now says
  `python -m playwright install ffmpeg`, and `doctor` checks the video encoder when video
  is configured.
- A form login without a success signal could read a wrong password as a login: the
  password field is briefly absent while the submit replaces the page. The login now
  lets the navigation land and looks once more.
- A form login with a wrong password surfaced as a bare Playwright timeout; it is now
  `LoginFailed`, naming the login path, the success signal that never came and where
  the credentials came from.
- A test that asked only for `ex` ran anonymous although `auth.md` said the browser is
  logged in first; `ex` now logs in with the configured scheme, and a test of the login
  page or of public pages says `@pytest.mark.testence(anonymous=True)`.
- Heal proposals named a labelled field by its placeholder, cut names at 80 characters
  and looked at the first 400 elements, hidden ones included, so a proposal could find
  nothing. Candidates now carry the accessible name a role locator resolves, and a
  proposal must address exactly one element.
- The `auth.md` oracle example called `verify` with four arguments and raised
  `TypeError`; every Python snippet in the docs is now compiled by the test suite.
  `testence.adapters.AuthAdapter` is the `testence.auth` protocol (ADR-0010) instead of
  a second, contradicting one.

- `@allure.*` decorators work without allure-pytest. The `allure` package makes marks
  only through a listener allure-pytest registers, so a suite that dropped allure-pytest
  lost every label, link, id and title without a warning; Testence now registers the
  same listener (ADR-0013 amendment). `allure.dynamic.*` calls reach the attempt's
  Allure result, and an Enum severity exports as `critical`, not `Severity.CRITICAL`.
- `--testence-reruns` keeps the module, class and session fixtures around a repeated
  test: a failed last test of a module or run tore them down, and the repeat set them
  up again. A strict XPASS is no longer repeated. On pytest 8.0 a repeated test method
  gets a fresh instance.

- `.env` values kept a trailing `# comment`, so `PASSWORD=s3cret  # rotate` logged in
  with the comment as part of the password. A bare value now ends at whitespace followed
  by `#`; quoted values are taken verbatim.
- `expect_screenshot` without a recorded baseline failed with the operating system's
  `FileNotFoundError`; it is inconclusive and says how to record a baseline.
- A rerun got the same seed marker as the attempt it repeated.
- A second pytest session in one process (an embedder calling `pytest.main` twice)
  inherited the first session's run id and recorded a run although it used no
  Testence.
- An xdist run whose every worker crashed before writing its shard left no ledger at all.
- An invalid setting in `testence.json` or the environment stopped every pytest session
  with an `INTERNALERROR` traceback. It is now a one-line usage error in a Testence
  session and does not affect a session that does not use Testence.
- `testence inspect`, `report`, `metrics` and `export` on a path that is not a run
  exited with a traceback or, for `inspect` and `export`, reported an empty run as a
  result. They now exit with code 2 and say the path is not a run. Human `inspect`
  prints the pack path of every failed test.
- Switching back to a tab attached its network, console and websocket listeners again,
  so every later event of that tab was recorded once per visit.
- Client-side `navigate()` treated `http://localhost:30001` as the origin of
  `http://localhost:3000`, and `/apple` as under `/app`.
- `wait_for_count(target, minimum=0)` waited for one element and timed out.
- `run.end` counted no `not_run` cases, so the event written after `-x` or `--maxfail`
  did not add up to the collected total.
- Oracle diffs treated `True` and `1` as equal and compared nested text with its
  surrounding whitespace.
- A pytest started as a subprocess by a test inside an xdist worker inherited
  `PYTEST_XDIST_WORKER` and wrote a worker shard with no controller ledger, so its run
  never completed. The worker id now comes from xdist itself.
- `expect_hidden` timed out with Playwright's `TimeoutError`, so an element that
  never went away was reported `broken`. It now raises `AssertionError`.
- `expect_text` raised Playwright's `TimeoutError` when the text never appeared, so a
  product disagreement was reported like an environment failure (`broken`). It now
  raises `AssertionError`, as `expect_visible` already did.
- Quality packs: a pack listing paths that differ only by letter case or Unicode
  normalization, such as `quality/A.json` and `quality/a.json`, was accepted. Default
  macOS and Windows file systems store them as one file, so one file landed while the
  lock tracked two, or a Linux-built pack failed with a misleading digest mismatch. Such
  a pack is now refused with the colliding pair named.
- Evidence: a network capture holding more than one request was redacted by text rules
  only, so a credential field inside a request body could reach `network.jsonl` in clear
  text. JSON Lines are now redacted record by record.
- Lifecycle: a browser start that failed halfway left its Playwright driver process
  running, one per failed run. `start()` now releases what it created.
- Quality packs: when the file system refused the operation lock, as SMB and NFS mounts
  can, the command reported "another quality pack operation is in progress". Only real
  contention says that now; other lock failures name the lock file, the system error and
  the network file system as a likely cause.
- `switch_page()` did not re-attach the evidence taps, so a second tab produced an
  empty network and console section.
- `TESTENCE_DEBUG_PORT=0` advertised `127.0.0.1:0` in the triage manifest. The engine
  now resolves a real free port, so the failure browser stays attachable.
- `.env`, `testence.json` and `testence.toml` are read as UTF-8 with an optional
  byte-order mark, so a file saved by a Windows editor no longer loses its first key.
- An unparsable settings file reports the file and the position instead of a traceback,
  and a relative navigation without `base_url` names the missing setting.
- An empty `TESTENCE_BROWSER_CHANNEL` keeps the packaged default instead of launching
  with no channel.
- The default form-login submit target also matches `<button>` without an explicit
  `type`, which submits its form per the HTML specification.
- A `.DS_Store` or AppleDouble `._name` file that Finder leaves in an opened folder no
  longer blocks quality-pack recovery, changes the CI delivery identity of an Allure
  results folder, or enters the installed skill pack from an editable checkout.
  Explorer's `Thumbs.db` and `desktop.ini` are skipped the same way.
- Expected state: a read that the host scheduler delayed past the deadline could
  complete a positive `stability_ms` window, so a window longer than its deadline could
  pass without being sampled. A positive window must now be observed within the
  deadline; a point-in-time check with `stability_ms=0` is unchanged.
- The demo target server that `testence demo run` writes into a project, the test
  fixtures and the benchmark servers no longer resolve `127.0.0.1` back to a host name
  when they bind. On a hosted macOS runner the first such lookup in a process took
  35 s, so each demo scenario started 35 s late and the `bench/competitive` and
  `bench/i3_baseline` targets did not listen within their startup wait. New
  `testence.loopback` provides the server and `python -m testence.loopback PORT`.
- Expected state: two matching reads at the edges of a stability window, with the
  scheduler asleep in between, completed it. A positive window now also needs a matching
  read inside it. A window that is not shorter than its deadline, a negative deadline
  or a non-positive poll interval raise `ValueError`, and `save_and_verify_state` checks
  them before it clicks save instead of after the mutation was sent.

### Changed

- Human `testence inspect` leads with the execution outcome (`2 passed, 1 failed`)
  and then the assurance counts; it also lists flaky tests and the pack of every failed
  attempt.
- The browser's debug port is chosen by the operating system unless `debug_port` is
  set. A fixed 9222 was machine-wide: a second run on the same host got a browser whose
  devtools server could not start, and its launch could hang until the timeout.
- A pytest session writes a run directory only when it is a Testence session: started
  by the `testence` CLI, given a `--testence-*` option, or collecting a test that uses a
  Testence fixture or marker ([configuration](configuration.md#when-a-pytest-session-records-a-run)).
  Installing the package no longer makes an unrelated suite write `runs/`.
- A failed step with a target says what the target matched: the text of the one match,
  how many matched with their first texts, or, with no match, the accessibility-tree
  entries carrying the same name.
- CTRF: steps, attachments, the suite path, labels, parameters and the trace use CTRF's
  own fields; `extra.steps` (a list of indented intent strings) is replaced by `steps`.
  `summary.start`/`stop` are always present, as the schema requires.
- Allure test plans: an entry that matches no collected test is reported (warning,
  `testplan.unresolved` event, export, CI receipt) and the rest of the plan runs;
  `--testence-testplan-unresolved=fail` restores the strict behaviour. An `allure_id` on a
  parametrized test selects every variant, an allure-pytest `fullName` selects every
  variant, overlapping entries select a test once, unknown plan fields are ignored with a
  warning. A plan in which nothing resolves still fails.
- Allure export: `fullName`, `testCaseId` and `historyId` follow allure-pytest for tests
  without an explicit PlanSpec case (`export.allure.naming: nodeid` restores 0.1.0a1);
  only user markers without arguments become tags; parameters show redacted values
  (`export.allure.parameters: digest` restores digests); a non-assertion error in the
  test body is `broken`.

- CI runs the test matrix, the installed-wheel smoke and the visual client simulation
  on macOS (Apple Silicon). `0.1.0a1` was published without macOS receipts.

- `testence init` writes the readiness mapping its generated plan needs, so
  `plan prepare` reports `ready` for a freshly initialized project.
- `testence doctor` starts the configured browser channel instead of checking that a
  bundled executable path exists, and reports the command that fixes a failure. The
  check is named `browser`.
- `testence --version` prints the installed version.
- README links are absolute, so they resolve on PyPI, and the quick start follows the
  `pip install testence` path that needs no clone.
- CI runs and lints `examples/`, which the published quick start points at.

- `TESTENCE_BROWSER_CHANNEL` now also sets the default for `Settings` and engines
  constructed directly, so a host whose bundled Chromium cannot start can run the
  browser tests on `msedge` or `chromium-headless-shell`; explicit arguments and CI
  defaults are unchanged.

## 0.1.0a1

### September release audit

- Made frame contexts apply consistently to locator actions, JavaScript evaluation and
  predicate waits, closing a real authoring gap found in the NextDish site preview.
- Hardened the manual PyPI workflow against shell interpolation of dispatch inputs and
  made publication verify the embedded project name and version in both wheel and sdist.
- Added `testence plan prepare`, a browser-free per-scenario readiness gate for engine
  capabilities, required oracle adapters, credentials, files and HTTP/JSON fixtures.
  Explicit argv fix recipes can prepare dependencies, isolated targets or synthetic
  seeds and are always rechecked. Skill pack 0.1.4 requires this gate before discovery.
- Added optional digest-pinned viewport regression, explicit viewport profiles,
  manifested expected/actual/diff images, and inconclusive handling for unusable
  visual evidence. Installed-wheel client simulations run on Linux/Windows CI.
- Skill pack 0.1.2 documents autonomous visual proof and simulated-client boundaries;
  state-predicate selectors no longer get address-only healing proposals. See the
  [visual/client follow-up](../audits/2026-09-13/visual-client/README.md).

- Added plan-bound visibility assertions with verified/violated/inconclusive proof
  outcomes, plus regression coverage for unavailable browser evidence.
- Added pinned AdminLTE/Tabler UI cases, negative and harmless controls, timing
  receipts, root agent instructions and visual-discovery guidance in skill pack 0.1.1.
- Preserved explicit ephemeral CDP ports through settings and engine creation.
- Fixed transient Windows transaction cleanup and crash-test worker termination.
- Made corpus failures return nonzero, separated audit output directories and fixed
  the loading wait for multiple placeholders. See the
  [audit and remaining acceptance work](../audits/2026-09-13/README.md).

### Added

- Deterministic Playwright-over-CDP execution behind an engine protocol.
- Intent-bearing pytest DSL with exact-by-default assertions and element fingerprints.
- Append-only `testence/1` evidence ledger, bounded evidence packs and a single-file
  HTML report.
- Pluggable authentication strategies and an API client that shares the browser
  session for UI-to-API oracles.
- Reviewable locator-heal proposals; a failing step is never silently rebound.
- Process-sharded evidence for optional `pytest-xdist` execution.
- Allure and CTRF exporters rendered from the ledger.
- Synthetic mutation corpora for false-green, false-red and heal-quality checks.
- Reference compute kernels behind a versioned optional-native ABI.
- Versioned PlanSpec and verdict contracts with claim traceability through pytest,
  ledger, evidence packs and reports.
- A packaged, versioned Agent Skills set for `plan`, `author`, `triage` and `repair`,
  with Codex metadata and a safe cross-client update contract.
- A production-built React latency profile and broad multi-process performance budget
  gate for navigation, controlled inputs and mutation synchronization.
- A separate shared-browser CDP profile and budget for repeated agent-authoring runs.
- Opt-in warm `bench` and `watch` modes that reuse Python and pytest while reloading
  project modules between isolated sessions.

### Changed

- Text assertions use exact matching by default; containment is explicit.
- Evidence metrics count leaf-step latency to avoid double-counting nested actions.
- Interaction flake metrics are keyed by test identity and code digest.
- Network capture records aborted requests as first-class evidence.
- SPA readiness recognizes non-text controls inside asynchronously mounted roots instead
  of spending five seconds waiting only for `innerText`.
- Signalled save oracles synchronize on the scoped mutation response instead of global
  `networkidle`; fingerprint capture uses one non-waiting browser evaluation.
- Form fill has an opt-in `fast=True` path that preserves input events while skipping
  actionability checks already proved by a preceding readiness gate.
- Network capture waits yield in 10 ms event-loop quanta, reducing fast POST response
  observation p95 from 63 ms to 16 ms on the maintained real-React profile.
- CDP-attached runs no longer close the launcher's context. Five-process fresh-run p50
  fell from 3.21 s with launch-per-run to 2.02 s with a shared browser on the maintained
  profile.
- Warm pytest sessions reset run ids, fixtures, auth and evidence writers on every
  iteration while retaining one Playwright/CDP engine connection. On the maintained
  React profile, bootstrap p50 fell from 2.81 s to 0.45 s and whole-run p50 from
  3.45 s to 1.13 s.

### Security and release hygiene

- Removed local credentials, browser profiles, generated run data and
  application-specific scratch material before repository initialization.
- Public examples use reserved example domains and synthetic applications only.

## Benchmark notes

The checked-in E1, I3 and kernel result files are reproducible snapshots, not product
claims. Hardware, browser, runtime and target latency materially affect the numbers;
new releases should publish the exact command and environment alongside any result.
The React gate runs with `python bench/react_latency.py --repeats 5 --check`; its broad
ceilings detect timeout-shaped regressions and are not cross-host speed claims.
