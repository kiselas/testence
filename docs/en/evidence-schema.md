# Evidence schema `testence/2` (normative)

One JSON object per line in `runs/<run-id>/run.jsonl`. Append-only; UTF-8; `\n` line
endings on all platforms. Every event is flushed to the operating system when it is
written, so a crashed or killed process loses nothing. `fsync`, which keeps the line
through a machine crash, follows `evidence.durability`: `test` (default) syncs at each
`test.end`, on every event recording a failure or an error (a `fail`/`failed`/`broken`
status, `ok: false`, `outcome: failed`, an `error` field), at the run manifest
checkpoints, when a failure pack binds the ledger, and at close, so a failed test's
evidence is on disk before its pack; `step` syncs every event (milliseconds each on
Windows, about two per step). Fields are append-only within a major version; breaking changes
bump the version and parsers must refuse foreign versions loudly.

The writer encodes each redacted line once as UTF-8 before committing its
sequence number. Deferred events stay in memory until activation. The writer
flushes those lines in order, syncs the batch, then builds controller checkpoints
from the same serialized records. Changing a returned event cannot change a
queued line or its manifest. A nonempty ledger must end in LF before appending.
After a short write or a ledger write, flush or sync error, further events and
checkpoints on that writer fail. Keep the affected ledger for diagnosis.

The fsync guarantee is the operating system's. On macOS `fsync` hands the data to the
drive but does not flush the drive's own write cache, which needs `F_FULLFSYNC` and
costs orders of magnitude more. A crashed or killed process loses nothing there either;
a power loss can drop the last events. Testence keeps plain `fsync` on every platform
rather than trade the budget for that case.

**One file per process, never per run.** Under `pytest -n` each worker writes
`run-<worker>.jsonl` beside the controller's `run.jsonl`, all inside one run
directory named by `TESTENCE_RUN_ID`. Not a preference: four processes appending to
one file lost 27 % of their events and produced torn lines, because the writer's
lock is a `threading.Lock` and means nothing between processes (ADR-0012).

**Readers must merge, and must not trust `seq` across files.** `seq` restarts per
process, so it orders events within one ledger and nothing more. Raw files can contain
one `run.start`/`run.end` per surviving process. Read through
`testence.metrics.load_run`: it merges by timestamp, normalizes legacy statuses,
reconciles collection inventory with terminal events and exposes one logical
`run.end`. A started case without a terminal becomes `aborted`; a selected case that
was never started becomes `not_run`.

For an `api.request` inside a test, Testence checks ownership against the
open attempt on that worker. The request keeps its position even if its IDs
point to a different test. A mismatch with `test.start` leaves UI proof
unverified. The report shows the call in the active attempt and the ledger
retains its original fields. Unbound service calls outside attempts do not
participate in proof evaluation.

If a request names another active worker, Testence checks the writer and
sequence in `event_id` against `seq` and the open attempt identified by both
`proof_id` and `attempt_id`. When they agree, the call stays with its original
attempt and the conflicting `worker` prevents verification. This grouping
rule complements the manifest check.

When a run start or collection declares xdist, validate the original
files before merging by time. Each file has one initial `run.start`,
one final `run.end`, the worker named by the file, and consecutive
`seq` and `worker:seq` event IDs starting at 1. Only a controller
`worker.crash` naming that worker can explain an absent worker end.
Missing or misplaced boundaries, a wrong owner or a gap make the run
`incomplete` even with matching file digests. The diagnostics are
`xdist_start`, `xdist_end`, `xdist_owner` and `xdist_sequence`.
The logical projection stores one consolidated end and cannot repeat
these file checks.

In xdist `load`, `loadscope`, `loadfile`, `loadgroup` and `worksteal`,
compare the ordered project, case, variant and node IDs in every worker's
collection. Each occurrence requires one final outcome across the shared
queue. The worker executing an item can change. A repeated attempt cannot
pay for a second item. Different collections keep the union of obligations
for diagnosis and mark the run incomplete. Check the declared worker count
against the collectors. A controller crash record for an existing collector
can account for an extra full collection from a replacement. Unmarked
historical ledgers retain the shared counts without the xdist protocol.

In xdist `each` mode, check the selected copies by worker and variant.
A matching total can hide a missing copy on one worker and an extra copy
on another. An interrupted retry keeps its own evidence. A later success
after a different test started cannot inherit that retry. Synthetic
`aborted` and `not_run` results count toward outcomes and are excluded
from `case_duration_s`. Only a unique controller end can supply the total
duration of a parallel run. A worker failure still affects the final status.

For pytest-xdist 3.8.0 with the built-in `each` scheduler, a replacement
may carry `each_replacement: true` on its full `collection.end`.
The controller records `worker.crash`, then `worker.handoff` with
`crashed_worker`, `replacement_worker`, zero-based `first_index` and
`selected` (the full collection size). Only the suffix from `first_index`
through `selected - 1` moves. The interrupted attempt, its retries and all
their evidence remain on the original worker. The reader requires matching
ordered collections and a valid open attempt just before the suffix.
If either record is missing or they disagree, the reader retains the full
inventories and reports `each_handoff`. Older ledgers without these fields
retain their original per-worker checks.

Each complete line must be a JSON object. Readers reject an array of
key-value pairs even when the file matches the manifest.
In physical `/2` records the reader checks for nonempty string project, run
and event IDs and an integer `seq` before merging shards. Missing or invalid
values fail at the source record. A complete prefix containing only whitespace
counts as an empty ledger. A torn tail cannot establish the schema on its own.

The controller also maintains `runs/<run>/manifest.json` with schema
`testence/run-manifest/2`. It is replaced atomically after `run.start`,
`collection.end`, and `run.end`; the complete checkpoint binds project/run identity,
selected scope, exit status, and every ledger shard by relative name, byte size, and
SHA-256. Readers retain complete JSONL records before an unterminated tail, but mark
the logical run `incomplete`. Empty or missing ledgers, a running or mismatched
manifest, mixed identities, duplicate event IDs, and duplicate terminal events also
produce an explicit `ledger.damage` projection and cannot become a successful run.
Corruption inside a newline-terminated record and unknown schema majors are rejected
because no safe prefix interpretation exists. Legacy `/1` runs without a manifest
remain readable with unverified assurance.

A complete manifest must include a nonempty `run_status`, an integer or
null `exit_code` and a dated `completed_at` with a time zone. The reader
checks the last physical `run.end` in the controller ledger before merging
workers. Direct writers that omit status or exit code produce `unknown`
or null respectively. A dated controller clock must match the saved text.
Older ordering keys without a date still support sorting, but cannot
corroborate the manifest timestamp.

When the controller records a structured collection, the reader compares
the ordered project, case, variant and node IDs, including duplicates.
Later masking can change titles and expectations. An identity that changed
during masking can no longer be confirmed and raises an integrity issue.
Worker-only inventories in xdist remain subject to ledger reconciliation.
The controller manifest does not replace coverage checks against the plan.

For each ledger the reader checks the length and SHA-256 of the bytes it
parsed against the manifest. The digest includes an unterminated tail, even
though that tail produces no records. A detected change in the set of ledgers
or their file metadata during reading adds `ledger.damage` with code
`ledger_changed` and makes the run incomplete. This check can detect
concurrent writes. It cannot provide an atomic snapshot of the directory.

Use `testence.evidence.read_serial_ledger(run_dir)` when a review must
inspect file order before any timestamp merge or reconciliation. It requires
one complete `testence/2` controller ledger, a matching manifest, exactly
one event per line and integer sequence numbers from 1 without gaps between
`run.start` and `run.end`. A failed test is valid input. Damage or a
parallel run raises `LedgerIntegrityError`. The caller must still check
attempt boundaries and planned outcomes. For multiple workers, legacy
evidence or recovery use `read_run_ledgers` as before.

## Envelope (every event)

| field | type | meaning |
|---|---|---|
| `v` | string | schema version, `"testence/2"` |
| `project_id` | string | repo-owned namespace, independent of checkout path |
| `run_id` | string | run id (`r-YYYYMMDD-HHMMSS-xxxxxx`), shared by all workers |
| `run` | string | Deprecated alias. Readers fill it from `run_id` when absent. A conflicting value makes the run incomplete. |
| `worker` | string | process/shard identity, or `controller` |
| `event_id` | string | unique `<worker>:<seq>` identity within the run |
| `seq` | int | monotonic **per process**, starts at 1 |
| `ts` | string | UTC ISO-8601, ms precision, `Z` suffix — the only cross-file order |
| `kind` | string | event kind, see below |
| `test` | string? | test id; absent on run-level events |

Every test event also carries `case_id`, `variant_id`, `attempt_id`, `proof_id` and
digest-only `parameters`. The full pytest `nodeid`, without the `@<group>` suffix that
pytest-xdist adds under `--dist loadgroup`, remains the source locator. A
PlanSpec scenario ID is the explicit logical case ID; without a PlanSpec, Testence uses
a deterministic source-derived fallback that does not promise stability across rename.

For bound assertions the reader checks that parameter names and digests are
strings and that the map matches the attempt start. A malformed start map
earns no assertion credit. Legacy standalone events can omit the map
consistently. An explicit JSON null differs from omission. UI proof also
requires the same nonempty string step ID on the start, observations and end.
Independent API observations do not need a UI step ID.
Attempt identifiers and digests, when present, must be strings. The legacy
extra field `attempt` can hold a string or integer. Its type must agree
across the attempt, including the terminal event.

For ordinary bound UI checks, a successful dispatch needs a consistent
`actual` observation on the same target. Text requires `matched: true`,
visibility requires `visible: true`, and a value requires both. Button state
requires the boolean `enabled` specified by the method. Numbers cannot stand
in for booleans. A failed or inconclusive check records a string `error`
instead. A conflicting observation loses credit and cannot establish a
product violation. The raw execution status remains available. Grouped
assertions and screenshot comparisons have separate result formats.

For pytest attempts in a `testence/2` run, the reader checks the start against
`testence.identity.proof_id(run_id, case_id, variant_id, attempt_id)` using the
run's own ID. It recognizes collected pytest attempts by their worker-specific
attempt names and also checks full pytest starts with `file`, `code` and
`nodeid` in partial recordings. Imported legacy events and standalone writers
with their own attempt protocol retain their previous rules.

A mismatch yields the integrity code `pytest_proof` and makes the run
`incomplete`. The execution status and raw observations remain available.
The attempt receives no credit for required assertions. Assurance becomes
`unverified` except for skipped, aborted or unstarted executions, which remain
`inconclusive`. The ID check tests consistency within the recording.
It cannot establish who produced the evidence.

## Kinds and payloads

| kind | payload fields |
|---|---|
| `run.start` | `testence` (version), `fingerprint` {os, python, base_url, attach, worker}, optional `redaction` (`testence/redaction-policy/1`: `keys`, `allow_keys`, `url_params`, `pii` — names only), `allure_naming` (`allure-pytest`/`nodeid`), `allure_parameters` (`values`/`digest`) |
| `run.end` | `duration_ms`, `exit_code`, `run_status`, counts for `passed`/`failed`/`broken`/`skipped`/`aborted`/`not_run` |
| `test.start` | `display_name`, `file`, `code` (12-hex digest of the test file), `nodeid`, `markers`, optional PlanSpec `owner`, scenario `risk`, `requirements` and `issues`; `allure` {`full_name`, `test_case_id`, `history_id` (allure-pytest formulas), `title_path`, `package`, `suite`, `test_class`, `test_method`, `labels`, `links`, `tags`, `parameters` (redacted name/value display), optional `title`, `description`, `description_html`, `docstring`, `plan_scenario` {title, claims, plan}} |
| `test.phase` | `nodeid`, `display_name`, `phase`, pytest phase status, duration, optional error/xfail/xpass metadata |
| `test.end` | `nodeid`, `display_name`, canonical `status` (`passed`/`failed`/`broken`/`skipped`/`aborted`/`not_run`), `phase`, `duration_ms`, optional `pack`/error/xfail/xpass metadata, `error_kind` (`assertion`/`oracle`/`infrastructure`/`test_code`), `error_trace` (bounded, redacted), `screenshot` (run-relative, `evidence.screenshots: always`), `recordings` (`[{kind: trace\|video, path, redaction: none}]`, `evidence.trace`/`video`), `rerun: true` on an attempt that was repeated, `retries` and `flaky` on the final one, `allure_dynamic` {`title`, `description`, `description_html`, `labels`, `links`} from `allure.dynamic.*` calls of the attempt |
| `target.info` | `phase` (`start`/`end`), `path`, `status`?, `fields`? (name → value, 200 characters) or `body`? (4 000 characters), `error`?, `changed` (on `end`) |
| `test.deadline` | `phase` (`setup`/`call`/`teardown`), `deadline_s`, `in_driver` (the test was inside a browser call), `killed` (process trees killed), `stack` (where the test was) |
| `test.waits` | `waited_ms`, `ops` (count), `by_op` {op: {ms, n, outcomes?}}, `top` (5 slowest). Browserless API tests use `api.request`. Each present outcome (`ok`, `failed`, `unknown`) has its own `ms` and `n` for top-level engine calls. The Boolean recorded by the engine describes the call only. Test verdicts and HTTP status are separate. |
| `step.start` | `step` (id), `intent` (human sentence), `target`? (described), `depth` |
| `step.end` | `step`, `status`, `duration_ms`, `depth`, `children`, `fingerprint`?, `fingerprint_kept`?, `fingerprint_status`?, `fingerprint_issue`?, `error`?, `navigation`? (`navigate`/`goto`, `ex.open`), `read`? (size only, never the value) |
| `net` | one per test with a browser, at the end of its call phase: `mutations` [{`method`, `origin`, `path` (identifiers templated as `{id}`), `status`, `failure`?, `mocked` ([S8-382](../audits/2026-12-23/playwright-diagnostics/oracle-hints.md)+), `read_match`?, `request_keys`, `response_keys`, `id_path`?, `reads_after`}], `reads` [{`method`, `path`, `n`, `status`}], `capture_incomplete`? (at least one entire request lost during capture), `bodies` (whether body capture was on). Names and shapes only; `testence oracle suggest` reads it |
| `console` | reserved (same) |
| `oracle` | `name`, `ok`, `oracle_kind`? (declared source), `diff`? or typed `expected`/`actual` plus `observation` and bound `operation`. The wire keys `diff[].ui` and `diff[].api` hold expected and actual values even for custom checks. Without `oracle_kind` the source is unknown. |
| `persistence.write` | `step`, `assertion_ref`, `method`, `status`, `rule_digest` for the reviewed browser mutation. The associated `api.request` carries `write_id`. The oracle and assertion share a `persistence` object with that ID, final `read_id`, digest of masked fields `read_digest` and `calls`, or an `error`. New multi-call observations also link the first recorded GET through `first_read_id` and `first_read_digest`. In older runs replay checks the first method, URL, response or transport error and absence of an aggregate count. Its original body cannot be checked against a digest |
| `assertion` | `assertion_id`, `claim_id`, `oracle_kind`, `outcome`, typed/redacted `expected` and `actual`, `source` |
| `pack` | `dir` (rel.), `sections_est_tokens` {aria, network, console, oracle}, `error` |
| `network.mocked` | `pattern`, `outcome` (status or `abort`), `content_type`, `size` — `ex.route` answers matching requests from the test; their `NetRecord`s are `mocked` |
| `native.used` | `intent` — an `ex.native` block ran; its interactions were not recorded one by one |
| `websocket.gated` | `action`: `installed` (`pattern`, `protocol`, `custom_drop`, `offline`), `offline` (`pattern`, `drain_ms`), `online` (`pattern`, `dropped` in the window, `drain_ms`), `summary` at the end of the test (`pattern`, `protocol`, `custom_drop`, `offline`, `sockets`, `dropped`, `delivered`); with `source: native`, `installed` (`pattern`) and `routed` (`url`) for a raw `route_web_socket` inside `ex.native`. Held server frames never reached the page and are absent from the WebSocket buffer |
| `api.request` | one call of `testence_api` or an actor's `api`: `method`, `url`, `duration_ms`, `request` {`body`}, then either `status` and `response` {`content_type`, `bytes`, `body`, `omitted`? (`binary`)} or `error` (no answer: refused, timed out); `role` for an actor; `attempts` on the last call of an oracle's polling, whose first call is recorded too and the ones between are not. Headers are never recorded; a body is redacted, then clipped to 4 000 characters, and stays a JSON value when it fits |
| `testplan.unresolved` | `count`, `policy` (`warn`/`fail`), `entries` [{`id`?, `selector`?}] — Allure test plan entries that matched no collected test |
| `note` | `text` + free fields |
| `attachment` | a file of the test's own (`ex.attach`, `allure.attach`): `name`, `path` (run-relative, under the test directory's `attachments/`), `media_type`, `size`, `redaction` (`redacted` for text, `none` for binary) |
| `ledger.damage` | reader-created `integrity_code`, `error`, optional shard `path`; raw ledgers remain unchanged |

## Element fingerprints

On a successful step, `step.end.fingerprint_read_us` records whole
microseconds in a separate `engine.element_fingerprint` call, including an
empty or failed diagnostic returned by the adapter. The clock stops before
the store update. It excludes the action itself. The field is absent for
a stored baseline, a table or field snapshot supplied by the assertion, steps
without a target, failed actions and older events. A measured zero is valid.
This diagnostic never changes the verdict.

For `fill`, either form of `select`, `expect_value` and `expect_table`,
the built-in Playwright fingerprint skips reading the element's
`textContent` and returns empty `text`. This omits initial textarea text,
edited content and option labels from that field. The DSL also clears
it for adapters. Value comparisons and rendered cell checks still read
the data they require. Use a bound value check for the form result.

With `every-green`, a bound Playwright `expect_value` can collect a private
fingerprint in the same browser evaluation that confirms a single visible
field with the exact expected value. This diagnostic describes that field
even if the UI replaces it while the assertion event is written. A failed
diagnostic does not trigger a second lookup. The comparison and delivery
of the result share the existing deadline. Tracing, a custom fingerprint
hook and `once` retain the separate read policy.

The combined field path records `fingerprint_source: "visible_value"`
on the successful `step.end`, including when the diagnostic has an empty
or error status. It has neither `fingerprint_read_us` nor `fingerprint_kept`.
An absent timer alone cannot identify a combined field read.

An unbound `expect_value` now omits the expected value from the generated
intent and wait detail. Its own failure event omits the driver preview.
The changed intent can cause a new baseline read in `once` mode. Existing
baselines, old ledgers, custom intents, locators, element attributes and
original exceptions can still contain private data.

In `test.waits.by_op`, `select` counts selection by value and `select_label`
counts selection by label. A wrong value reply counts as one failed call.
The action is never repeated to correct the reply.

The isolated Playwright fingerprint and match summary readers now
transfer the result without copying its payload into a DOM attribute
shown by `DEBUG=pw:api`. Playwright logs can still include selectors,
action arguments and page content. Treat them as private.

After a successful step with a target, `step.end` can include the element's
`fingerprint`. With `evidence.fingerprints: once`, a stored fingerprint for
the same step and target skips the read and sets `fingerprint_kept` to `stored`.

If a read yields no usable fingerprint, `fingerprint_status` gives the reason.

* `empty` means the read returned nothing. This is normal after a button
  removes itself or a check confirms that an element is hidden.
* `invalid` means the result failed validation, for example when a direct
  test ID lookup returned an element with a different ID.
* `error` means Playwright's diagnostic read raised an exception.

These values leave the step status and the stored fingerprint unchanged.
The field carries no exception details or selectors. Older logs can omit it.
An adapter that returns an empty dictionary for every failed read can only
report `empty`.

An optional `fingerprint_issue` on a successful `step.end` describes a failed
diagnostic read. Playwright reports `timeout` when its deadline expires,
`read-error` for another exception and `invalid` for a rejected snapshot.
The step keeps its outcome and any previous baseline. There is no retry,
exception text or rejected page data in this field. A missing fingerprint
alone does not establish that the element was absent. Older runs and
engines may omit the field.

## Fixture timing

With `--testence-fixture-timing`, each raw `run.end` can contain a
`fixture_timing` array. Before shard reconciliation the reader sums
rows by `scope` and `name` within the run. Identically named definitions
in the same scope share a row. A label must be an ASCII identifier of
at most 128 characters or it becomes `<other>`. The profiler records
no arguments, parameter values, fixture results or exception text.
Use non-sensitive fixture names. The aggregate omits all fixture names.

Each setup hook execution adds one to `setups`. Reusing a cached
fixture adds nothing. An activation with at least one executed cleanup
adds one to `teardowns`, with individual calls counted in `callbacks`.
The plugin times callbacks registered through the fixture request's
`addfinalizer`, including pytest's yield cleanup. It temporarily wraps
that method on the individual request. Direct plugin registrations on
nodes or fixture definitions bypass this measurement. `setup_failed`,
`setup_skipped`, `teardown_failed` and `teardown_skipped` count affected
activations. A failure takes precedence over a skip in the same cleanup.

Monotonic `setup_ns` and `teardown_ns` exclude time inside other timed
fixture intervals. Reports convert sums to milliseconds. Workers can
overlap. A missing shard measurement, incomplete lifecycle or invalid
row suppresses the combined estimate. Metrics do not establish assurance.

## Failure capture time

The pytest runner adds `failure_capture` to `test.end`. A `saved` or
`failed` capture has monotonic `duration_ms` from the start of failure
diagnostics through the pack result, including proposal generation and
settling. `no_engine` means a requested capture had no browser.
`not_requested` means no capture was requested for that attempt. These
two states contribute zero. A missing field in older ledgers represents
unknown cost. Never infer this value from phase differences or the name
of an operation. The field has no effect on execution or assurance.

When the pack's own `engine.settle()` returns a boolean, the runner adds
`failure_capture.settle` with that boolean in `settled` and the duration in
`duration_ms` rounded to tenths. False means the engine did not confirm
stability. It cannot identify a timeout on its own. A later error saving
the pack can leave this measurement on a `failed` capture. An exception
in the call itself leaves it unmeasured. The duration is already included
in capture time and may also occur in the attempt's wait ledger.

## Execution and assurance

Bound assertions must carry all seven fields in the assertion row above,
including when a report is built directly from events in memory. Assertion
and claim IDs and the source must be nonblank strings. A JSON null oracle
value is distinct from an absent field. The declared oracle can impose
additional checks on the value. A malformed observation cannot establish
a verified result or a product violation.

Bound UI checks must be leaf steps. A click inside the check, even after
the observation, disqualifies it. A surrounding scenario step is allowed.
The check must end with integer `children=0`, even when the plan has no
schema. A missing count leaves the result unverified. For `expect_together`
every member must come from the same leaf step.

The last complete, timely sample supplies all field outcomes. If each
field matched separately but no complete sample matched the group,
the failed step names this in its error. This diagnostic never supplies
proof. A timed-out read or a late reply adds no matches.

Ambiguity applies to every property of the same target. In a counted
list, a field inside the row can pass only if the count confirms one
visible row. An independent heading can still pass. An inconsistent
engine reply makes the whole group inconclusive. Replay rejects
contradictory field evidence for the entire group.

Within an attempt, close the most recently opened step first. An extra
end, a mismatched end, an unclosed step or two open steps with the same
ID invalidate UI proof in that attempt, including checks that have already
returned. Independent API results retain their own validation.

For `observe_together` and `expect_table` in `test.waits.by_op`, optional `conditions` partitions
only the calls that returned successfully. The engine can read a document
without finding all expected fields. Each call contributes its count and
duration once, to `matched`, `mismatch`, `ambiguous` (a duplicate takes
precedence) or `unknown`. `wait_outcomes.together_conditions` in timing
reports includes these figures within the existing successful time.
Do not add them to total wait time. Earlier successful calls without this
field are unknown. Failed calls cannot supply a condition result.
An inconsistent count or duration suppresses the outcome breakdown.

The optional `test.waits.by_op.expect_visible.visibility_probes` stores
integer totals for successful observations. It includes `measured`,
`repeated`, `timeouts`, `requested_ms` and `elapsed_us`. A timeout here
belongs to an intermediate read within a successful check. The timing
report converts microseconds to milliseconds. Invalid probe data suppresses
only this breakdown. Missing samples remain unmeasured.

The optional `test.waits.by_op.expect_text.text_probes` uses the same
integer totals for successful single-selector text checks. Read it
independently of visibility probes. The standard schedule starts with
15 and 85 ms windows. No selector, expected text or result is stored in
this group. An unsuccessful assertion contributes no probe sample.

Optional `test.waits.by_op.observe_together.row_samples` stores integer
totals for measured calls, timely samples, changes since the preceding
sample within a call and split mismatches (`measured`, `samples`,
`changes`, `split`). Only unambiguous samples with the required count
can contribute field matches to `split`. Changes cannot exceed samples
minus measured calls. Split cannot exceed changes, measured calls or
mismatches. Invalid totals suppress only this breakdown. Reports derive
`unchanged` from the remaining comparisons and `unmeasured` from returned
calls. Tables and raised errors are excluded. No field values are recorded.

An `expect_table` mismatch raises an assertion and counts once under
`failed`. Only successful table reads contribute to `matched`.

For a failed test, `test.end.error_kind` classifies the live exception.
A Python exception group contributes its members, including nested groups
and causes wrapped by `StepFailed`. A group of comparison mismatches is
`oracle`. For mixed failures the first applicable category wins in this
order, independent of member order of priority, `test_code`, `infrastructure`,
`assertion`, `oracle`. A cycle in step causes is a test code error.
JUnit and Allure use this classification to distinguish errors from
failed checks. The recorded pytest outcome and individual assertion results
remain unchanged. Existing ledgers retain their original category.

Built-in `Actions.click`, `Actions.fill` and `Actions.upload` add an `operation` object to their
`step.start` and `step.end`: `producer` names the DSL primitive, `engine_type` is
the runtime class's qualified name, `method` is `click`, `fill` or `upload`, and `dispatch`
is `not_called`, `raised` or `returned`. The start records a request with
`not_called`; only a matching end establishes the subsequent call state. A capability
or method-lookup failure stays `not_called`; an invoked method that throws is `raised`.
Fast operations keep their existing `weakenings`. Fill values/arguments are not copied.

For a reviewed gesture the opening `weakenings` must be an empty array.
The closing step may omit this field or repeat the empty array. A gesture
must end with integer `children: 0` and contain no other step boundary.
Notes and network events may occur inside the gesture. These rules also
apply to the click that links a browser write to a fresh read. If that
click is incomplete, the visible result remains in the ledger and the
persistence claim is unverified even when the GET returns the expected value.

Only `upload` requires the boolean `has_paths` on both edges. It is true
for a nonempty list of nonempty paths. The operation omits paths and file
contents. Testence suppresses the fingerprint text and reports the exception
type on a failed picker call. Keep sensitive names out of explicit intents,
locators, assertions, browser traces and other artifacts. Reviewed upload
rules enable browser context IDs from the start of the test.

Clock calls use the same dispatch states. Their producer is
`testence.dsl.steps.Clock.<name>`. Methods are `clock_install` (with the
boolean `preset`), `clock_run_for` and `clock_fast_forward` (with `ticks`
in milliseconds or a short duration string), `clock_resume`,
`clock_pause_at` and `clock_set_fixed_time`. Absolute dates are omitted from
the operation object. Use a custom intent to keep dates out of step titles.
`testence.assurance.clock_steps(events)` checks both ends of each call in
one attempt and returns its starts in order. All clock boundaries must share
the same attempt identity. An attempt number is an integer or a string.
Booleans and floats are invalid. Parameter keys and values must be strings.
Consistently omitted legacy fields are allowed. Explicit nulls are invalid.
A failed, partial or mismatched call raises `ValueError`. An empty result
cannot establish that the app used real time.

The opaque `browser_context` identifies an engine instance within one
`Actions` object. It is recorded for clock calls, WebSocket gate events and
subsequent annotated operations. Plans with grouped row checks enable it
from the beginning. A gate retains the installing context across switches,
including the final summary. Separate tabs in one context share its clock.
Compare roles within an attempt and check visible outcomes independently.

Generic/composite wrappers have no operation annotation. Native
escape hatches keep `native.used`. Missing annotations or missing ends cannot prove an
interaction never ran. Producer/class names are metadata under a trusted source/version
contract, not implementation attestation: custom or monkeypatched engines need their
own contract. Returning from an engine method does not itself establish native/trusted
DOM dispatch, product success, initial state or backend effects. Assurance is unchanged.

Pytest execution status and proof assurance are separate axes. Reconciliation adds
`assurance` to each logical `test.end`: `verified`, `violated`, `inconclusive`, or
`unverified`. A passing test is `verified` only when its bound PlanSpec has a required
assertion inventory, every required assertion ran exactly once and passed, assertion
claim/oracle bindings match, and plan/test/policy SHA-256 digests are current. A plain
`pass`, a missing branch, duplicate or unknown assertion, or stale digest remains
`unverified`. An unavailable oracle is `inconclusive`; a failed assertion is
`violated`. This projection never rewrites immutable pytest status. Optional assertions
do not increase the required denominator.

Each ID in `test.start.assertions` must be unique. A repeated optional ID
cannot suppress a required entry. The `required` flag, when present, must
be boolean. A protected UI plan also checks that every required declaration
retains its claim and oracle. For a passing `expect_enabled` or
`expect_disabled` the expected and actual objects must both contain exactly
the target and the corresponding boolean `enabled`. A number, a response
status or a missing value cannot confirm the control state.

For a completed `expect_screenshot`, the assertion needs a
`testence/visual-comparison/1` result for the baseline digest in
`expected`. The recorded outcome must agree with the changed pixel count
and allowance. The reader checks the profile dimensions, bounds on the
difference rectangle and references to expected, actual, stability and
diff PNGs from one comparison. Inconsistent results are `unverified`.
A raised capture error with an inconclusive observation remains
`inconclusive`. This check never opens ledger paths. Verifying file bytes
against the pack manifest and reviewing the baseline are separate steps.

Expected-state observations record their classification, reason, read count and elapsed
time. A bound operation records method/path, correlation or GraphQL identity, response
status and matching request count. Reconciliation consumes the emitted assertion
outcome; polling never rewrites or repeats the mutation.

When a pytest test is bound to a PlanSpec through the `testence` marker, the writer
additively attaches `plan` (`schema`, `id`, repository-relative `path`, SHA-256 digest),
`claims` and digests. Read the `assertions` inventory from `test.start` or
`test.end` for the same proof ID. Older ledgers may repeat this array between
them. Each actual `assertion` still has its own complete event.
`test.start` also binds the full test source and
assurance-policy digests. Older
readers may ignore them. This identity change belongs to `testence/2`; it is not added
retroactively to `/1`.

The writer reuses a masked test label and a flat, string-only copy of
the bound plan within an attempt. A newly learned secret invalidates these
values on all active bindings. Explicit overrides and mutable plan fields
are sanitized on each event. Rebinding clears the previous oracle difference.
An explicitly replaced pytest node ID no longer routes late events to that test.

Two payload fields exist because a metric was wrong without them, and both must be
honoured by anything aggregating a ledger:

- **`children` on `step.end`.** An ActionMap method composes primitives, so steps
  nest and a composite's duration *contains* its children's. Summing every
  `step.end` counted the same milliseconds twice — in one run 48 of 95 step starts
  were nested and the step total exceeded the test total, which cannot be true.
  Per-interaction latency means leaves (`children == 0`). Ledgers written before
  this field carry none; aggregate those as before rather than guessing.
- **`code` on `test.start`.** A digest of the file the test is defined in, so
  flakiness can be keyed by `(test, code)`. Without it, a case going fail → pass
  while being authored counts as flaky: a nine-case suite read 44.4 % with four
  named tests, none of which had ever flapped.

The envelope `test` key on new lifecycle events is the full pytest nodeid;
`display_name` remains the short human label. Legacy `pass`/`fail` events normalize to
`passed`/`failed`. `nodeid` and `markers` are there for the reporting exporters
([ADR-0013](adr/0013-reporting-as-export.md)): a format needs the test's full address
and the suite's own taxonomy. They are the worked example of the rule above — an
integration that needs data gets a **new ledger field**, never instrumentation in
test code. Both are optional on read: ledgers written before them export with the
test name as its own address and no tags.

## Evidence pack (per failed test)

Use the run-relative `pack.dir` or `test.end.pack` in the reconciled ledger.
Each attempt claims a fresh directory on first use. When another worker,
variant or retry already owns the readable name, the new directory has a
unique suffix. For attachments and recordings use the recorded `path`.
The built-in Playwright engine creates no folder just to discard a recording.

Older runs can reference one pack from multiple attempts. The reconciler
marks the run incomplete with integrity code `shared_pack`, removes those
ambiguous references from the read model and marks them
`pack_unavailable: shared_pack`. Even the last manifest can include earlier
files. Attempt results, other packs and the original ledgers are preserved.

Directory `runs/<run>/<attempt-folder>/pack/` contains the following files.

| file | content | token budget |
|---|---|---|
| `pack.json` | machine index: test, PlanSpec, claims, error, page_url, section sizes, taxonomy and verdict-template path | — |
| `manifest.json` | `testence/pack-manifest/2`: identity plus relative path, byte size and SHA-256 for every captured artifact | — |
| `TRIAGE.md` | for a person first: the error, the page, which section to open; then the judge contract: taxonomy + instructions | — |
| `verdict.template.json` | `testence/verdict/2` starter with exact project/case/variant/attempt/run/proof and plan/test/claim IDs | — |
| `verdict.json` | typed agent verdict after successful validation; created by the agent, not the runner | — |
| `aria.txt` | ARIA snapshot of the page at failure | 8 000 |
| `network.jsonl` | full API request ledger since test start (bodies of non-2xx, plus `failure` on aborted requests) | 8 000 |
| `console.txt` | errors/warnings/pageerrors | 2 000 |
| `events.json` | bounded execution history for the same test/proof/attempt from the owning writer shard (`testence/pack-events/1`) | 4 000 |
| `oracle.json` | UI↔API diff, when an oracle fired | 2 000 |
| `heal.json` | drift proposal: new address, score, rationale, suggested edit ([ADR-0011](adr/0011-heal-as-proposal.md)) | — |
| `browser.json` | live-attach manifest: CDP endpoint, page URL | 500 |
| `screenshot.png` | for humans; agents start from text | — |
| `full-*` | sanitized extended content when a budget clipped a section; capped at 262,144 characters | — |

Budgets are enforced by truncation with an explicit `<truncated: full content in …>`
marker — an agent must always be able to tell "small" from "clipped". Token counts
are estimates (~4 bytes/token); byte sizes are recoverable from the files themselves.

`events.json` is a JSON projection, never a clipped JSON fragment. It retains up to
64 recent step, assertion, oracle, native-use, network-mock and API-call records within
the section budget (an `api.request` body is cut to 300 characters there; the ledger
keeps it whole), scanning at most the last 1 MiB of the writer's flushed ledger prefix.
The source filename, prefix byte length/SHA-256 and each record's byte offset,
length/SHA-256 identify the recorded source. The prefix digest is verified on read
when the whole prefix fits; a tail read does not rehash the omitted prefix. Matching
also requires the test, all six identity fields and any bound proof digests.
Allowlisted payloads are sanitized again; parameters, risk labels, source traces and
unrelated payloads are omitted. `status` is `complete`, `partial` or `unavailable`;
`omitted` counts skipped source-prefix bytes, matching records dropped for budgets,
and invalid records. Partial history cannot establish that an absent action never
ran. No full-history companion is emitted. Generic successful steps do not establish
pre-state, native dispatch or a handler's cause; this file does not change assurance.
Older packs without this additive artifact remain readable.

The history scan checks the whole source window and counts invalid records
even before the retained events. It selects the longest suffix that fits
after redaction, API body clipping and JSON encoding. The network and console
counts in `TRIAGE.md` describe the logs captured for their sections before
text truncation. Callbacks arriving during a later screenshot cannot change them.

Sanitization happens before the ledger or pack text is written. Structured credential
keys (Authorization, cookies, passwords, tokens and API/private keys), Bearer/Basic
values, secret query parameters and the configured Testence username/password are
replaced with `<redacted>`. Ledger strings are capped at 16,384 characters. The
manifest contains only filenames relative to its pack; it intentionally excludes its
own hash. Screenshots remain visual captures and may contain application data, so the
production-data restriction still applies until visual masking and the full
T12 security review are complete.

## Verdict taxonomy (triage contract)

`real_bug` · `test_bug` · `behaviour_change` · `ui_change` · `flaky_timing` ·
`environment` —
definitions live in `TRIAGE.md` inside every pack (self-describing artifact).
Three hard rules: an element *gone* from the page is `real_bug`, not drift; a
proposed fix for `ui_change`/`flaky_timing` is a reviewable diff (motion), never a
runtime patch; and when every layer agrees with itself and only the test disagrees,
the PlanSpec distinguishes a `test_bug` from a real `behaviour_change` (ADR-0014).

`blocked_on` names the one thing that would settle a verdict the pack cannot settle
— usually the specification. A verdict carrying it is provisional and says so.

`testence verdict validate <pack>/verdict.json --plan <planspec> --json` checks the
schema version, exact plan/test/full-claim-set match, abstention rules, and the four
immutable bindings copied from the template: `plan_digest`, `test_digest`,
`policy_digest`, and `pack_digest`. The pack digest covers the exact bytes of the
immutable manifest; that manifest in turn covers `pack.json` and every captured
artifact by byte size and SHA-256. Editable `verdict.*` files are deliberately outside
the manifest to avoid a circular digest.

Every evidence reference must name a manifested file inside the pack. A fragment on a
JSON or JSONL reference is resolved as an RFC 6901 JSON Pointer, including `~0` and
`~1` decoding. A missing pointer, modified artifact, unmanifested file, stale digest,
cross-attempt event, external path, or URL makes validation fail closed.

## Bound repair proposal

`testence/repair-proposal/1` binds a proposed source diff to the validated verdict,
PlanSpec semantics, and exact source base. Run:

```bash
testence repair validate repair.json --verdict <pack>/verdict.json \
  --plan specs/<feature>.md --base tests/<test>.py \
  --pack <pack> --evidence-root <proof-root> --json
```

Only `ui_change`, `flaky_timing`, and `test_bug` authorize locator, timing, and test
implementation repairs respectively. A proposal cannot change claims and must retain
the protected plan digest. It must bind exactly one healthy proof (`passed` and
`verified`), one defect control (`failed` and `violated`), and one harmless control
(`passed` and `verified`). The validator rejects a stale source base or missing proof
artifact before a patch can be treated as reviewable.

## Redaction when reading a ledger

HTML reports and offline exports apply the recorded policy again before
displaying evidence. A batch can reuse the decision for an exact field name
and short plain text that passed unchanged. Each occurrence still checks
the field and its surrounding name/value record before using that text.
JSON strings are checked structurally. Decisions expire at the end of
the call. No mutable records are shared between the input and the output.

## `/1` compatibility

Only a physical `testence/1` record acquires `source_schema` during import.
A top-level `source_schema` in a `testence/2` record is invalid, even if null.
Nested payloads may use that name. A run with any current record requires
a manifest. Its run and project IDs must be strings and each ledger's
`bytes` must be a JSON integer matching the file size. A size written as
`42.0` fails even if the digest matches.

Readers accept `testence/1`, normalize legacy status spellings and retain unknown
fields. Missing identity and proof are marked `legacy`/`unknown` and assurance remains
`unverified`; the adapter never invents successful proof. Writers emit only `/2`.
Unknown evidence majors fail loudly before a report or quality result is produced.
