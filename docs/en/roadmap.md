# Roadmap

## S8-530 · Button visibility on both sides of the state read

[The extended trial](../audits/2026-12-23/playwright-diagnostics/button-entry.md) targets two commands instead of four on
ready buttons. Both visibility calls cost 920 ms across 114 checks.
The combined queries still need measurement. All 96 controls await
execution. No production change. Next inspect missing engine timings
when the same operation is absent from both comparison inputs.

## S8-529 · Track nested steps by active attempt

[All 46,836 step boundaries](../audits/2026-12-23/playwright-diagnostics/profile-stacks.md) retained the same open depths
and error counts. Orphan ends no longer leave an empty list per owner.
NextDish profiling with diagnostics took 2.0–5.1% less time. Results for
the two 1,000-case archives varied. Run the 29 controls and revisit
Playwright round trips by aggregate cost.

## S8-528 · Lower peak memory during timing projection

[All 181 archived reports](../audits/2026-12-23/playwright-diagnostics/wait-storage.md) retained their values and order.
Peak traced memory for 1,000 cases fell from 12.71 to 9.41 MB.
Wait summaries took 17–23% less time. Full NextDish timings varied.
Next measure workload validation and profiling separately. The 19 new
controls and serial browser checks await execution.

## S8-527 · Compare outcomes within each variant

[The new comparison](../audits/2026-12-23/playwright-diagnostics/timing-outcomes.md) distinguished an extra settle in a negative
demo. It checks wait totals, errors and grouped conditions and reuses
decoded summaries. Full projection medians rose 0.4–4.0% relative to S8-526.
Run the 71 controls and measure temporary counters and peak memory.

## S8-526 · Match summaries to the worker's active attempt

[The ownership audit](../audits/2026-12-23/playwright-diagnostics/timing-owners.md) found one orphan assertion in a damaged
ledger and preserved the other 180 reports. Duplicate wait summaries
and misattributed observations withhold the wall percentage. Timings
varied by order. Run the 110 controls and check non-network wait outcomes.

## S8-525 · Match recorded dispatch before reporting a speedup

[Overall and position comparisons](../audits/2026-12-23/playwright-diagnostics/timing-dispatch.md) now check both boundaries,
engine, producer, method, outcome and operation settings. Agreement on
operations held across 16,290 archive pairs. Building the workload from
six NextDish archives in memory took 285 vs 304 ms. The two scale archives
showed order effects. Run the 56 controls and audit per-attempt wait ownership.

## S8-524 · Driver gaps after Save

[Six archived modules](../audits/2026-12-23/playwright-diagnostics/hidden-polls.md) place 96.05% of the hidden step after
Save inside wait_for, including application latency. The isolated observer
joins each call to the driver and bounds the part of its gaps after closure.
Measure observer overhead in both orders before changing intervals.
The 60 controls and live series are pending.

## S8-523 · Locate delay within a single native wait

[260 of 264 saves](../audits/2026-12-23/playwright-diagnostics/save-clock.md) used one Playwright call each, totaling 20.155 s.
The serial lab now brackets dialog closure and checks 50 hidden steps
per run. Run the 53 controls and both observer orders. Next correlate
the interval with driver polls before changing the schedule.

## S8-522 · Measure dialog closure

[264 NextDish saves](../audits/2026-12-23/playwright-diagnostics/hidden-probes.md) reached a visible result in 161 ms at p95.
Record the DSL operation and separate hidden probe counts. Processing
2,000 saved wait events took 9.2–12.9% less time. Verify 60 new controls
and measure the gap from disappearance to driver confirmation before
changing the polling schedule.

## S8-521 · Compare browser reuse within each attempt

[21 of 181 saved runs](../audits/2026-12-23/playwright-diagnostics/timing-contexts.md) recorded browser contexts. A change of context
within a step blocks a speed claim. Five NextDish comparisons kept 2,432
positions each. Verify 41 controls. Next trace the 576 untyped steps
following clicks, including dialog closure, through the visible result.

## S8-520 · Prepare diagnostic locators after row actions

[6,984 projected queries](../audits/2026-12-23/playwright-diagnostics/row-factories.md) retained the same selectors and frames.
Python preparation fell by 6.2–17.2% on 2,208 scoped actions across two
processes, or 2.4–7.1 ms per thousand such queries. Verify the 31 new
controls and whole interactions in the lab. Next separate actionability
from input on frequent button clicks after entering the section.

## S8-519 · Measure through button confirmation

[144 archived paths](../audits/2026-12-23/playwright-diagnostics/path-gaps.md) include both inter-step gaps. Together they
account for 1,166 of 6,100 ms on first visits and 102 of 55,040 ms
on later ones. Keep CORE-460 separate. Verify 53 new controls and
compare complete paths, p95 and driver load in both orders of S8-508.
Then inspect repeated Playwright calls after the navigation.

## S8-518 · Dispatch an SPA route in one Playwright call

[Mount check and route dispatch](../audits/2026-12-23/playwright-diagnostics/route-dispatch.md) share a browser call and wake on
the first DOM mutation. The 181 folders have no recorded SPA dispatch.
Run 38 new controls and measure route latency on the lab host. Include
the 1,161 ms gap across six CORE-460 visits in the S8-508 comparison.

## S8-517 · Detect impossible capture before a write

[Playwright capture policy](../audits/2026-12-23/playwright-diagnostics/capture-preflight.md) now prevents an action when its required
JSON cannot be captured. Run the 36 controls on the lab host. None of the
six NextDish archives exercised the response wait. Return to S8-508 for
navigation through visible confirmation.

## S8-516 · Match a specific request field

[Request identity](../audits/2026-12-23/playwright-diagnostics/network-identity.md) supports an explicit `correlation_path`.
Strict decoding cost 6–8 ms more on one pass over 1,000 archived rows.
Reusing a parse within the same wait paid off on the second pass in
both samples. Run 69 controls. Investigate capture diagnostics before
a click and the S8-508 transition latency.

## S8-515 · Confirm the original response within budget

[Late responses and substituted records](../audits/2026-12-23/playwright-diagnostics/response-deadlines.md) cannot authorize a
reviewed persistence read. Searching preloaded NextDish mutation groups
took 2.10 ms compared with 3.50 ms for 1,224 lookups. Run the 39 controls
and SPA bench. Audit ambiguous JSON in request correlation next.

## S8-514 · WebSocket delivery and wait outcomes

[Capture timestamps and failed waits](../audits/2026-12-23/playwright-diagnostics/ws-delivery.md) now distinguish a late frame
from a timely frame returned late. Reusing the strict JSON decoder reduced
parse time by 6.9% and 15.3% on two 5,000-line samples. The archived runs
contain no WebSocket waits. Verify 30 timeouts and 60 matches on loopback,
then measure the delay between capture and return. Keep S8-508 first for NextDish.

## S8-513 · Guard repeat diagnostics

[Review of 23,033 successful steps](../audits/2026-12-23/playwright-diagnostics/repeat-edges.md) preserved all 1,644 repeat
groups in 181 archives. A weakening on either boundary or a method mismatch
now excludes a sample. Prioritize the S8-508 serial Playwright wait experiment
when an interactive host is available.

## S8-512 · Profile cost on large runs

[All 181 timing reports matched](../audits/2026-12-23/playwright-diagnostics/profile-groups.md). With two 1,000-test logs in
memory, median profile time fell from 176.7 to 157.5 ms. Peak traced
allocations on the first fell from 964 to 485 kB. File-to-report timings
remain mixed. Check that repeated steps have equivalent safeguards before
using them to suggest faster flows.

## S8-511 · Keep the visible node through geometry measurement

[A settled box](../audits/2026-12-23/playwright-diagnostics/single-box.md)
should take five Playwright commands instead of seven. Require the same
visible node at confirmation. Run the 49 cases and compare page and frame
latency. None of the 181 archives measured boxes. Keep S8-508 first for
NextDish wall time.

## S8-510 · Build row diagnostics with fewer Playwright locators

[All 6,984 projected selectors](../audits/2026-12-23/playwright-diagnostics/row-scan.md)
matched the native baseline. Two processes saved about 21 ms per 2,208
scoped queries, 16.6–18.1% of Python preparation time. Run the 29 cases,
then measure trusted clicks and replacement IDs across browser channels.
Keep the S8-508 end-to-end comparison as the main speed gate.

## S8-509 · One deadline for field, list and view waits

[All 2,439 archived summaries](../audits/2026-12-23/playwright-diagnostics/field-deadlines.md)
matched the parent. A populated field needs one read. An initially empty
field may need one extra read. Run the 22 new cases and React benchmark.
Next measure the full S8-508 click path. No NextDish speed estimate.

## S8-508 · Link presence, geometry and the enabled result

[Six pinned archives](../audits/2026-12-23/playwright-diagnostics/seek-pairs.md)
show 11 of 35 shorter pre-attempt intervals without a shorter three-step
path. Eleven other paths improved without a shorter search. The lab records
the first sampled match separately from geometry. Compare both execution
orders, p95, total path and driver CPU before changing the lookup schedule.
The new browser measurement is pending.

## S8-507 · Reuse UI step boundaries for action review

[Across 22 archived runs](../audits/2026-12-23/playwright-diagnostics/ui-timeline.md)
all 184 messages and diagnostic details matched. Median plan review on
two 1,000-case runs fell from 268.91 to 248.04 ms and on six NextDish
runs from 245.60 to 232.49 ms. Only in-memory review was timed.
Run the 58 new cases on the test host. Next separate link readiness
from Playwright lookup delays using S8-504.

## S8-506 · Strict UI evidence at both step boundaries

[All 2,744 verdicts across 181 archives](../audits/2026-12-23/playwright-diagnostics/step-weakenings.md)
were preserved. Closing flags now affect reviewed actions, UI checks,
fresh reads and wall-time comparisons. The archives contain no malformed
flags. Run the 101 new cases on the test host. No consistent speed gain.
Next measure repeated action analysis in reports with reviewed UI plans.

## S8-505 · Compare step identities with less work

[Replay of 181 archives](../audits/2026-12-23/playwright-diagnostics/step-identities.md)
preserved the index for 23,338 step pairs. Building the profile from
reconciled events took 10.0% less time on the two scale archives and
13.1% less on NextDish. End-to-end results were mixed. Exclude positions
with weakenings on either boundary. Next audit malformed weakening
metadata across assurance and workload checks.

## S8-504 · Account for locator work before a click

[138 archived dashboard transitions](../audits/2026-12-23/playwright-diagnostics/selector-clock.md)
spent 32.34 of 54.81 seconds before the first pointer attempt. The lab now
separates unsuccessful lookups, result acquisition and handoff. Compare
extra query cost with gaps after the DOM marker and total navigation,
click and enabled time. Pending live measurements.

## S8-503 · Repeated costs after clicks

[Six NextDish comparisons](../audits/2026-12-23/playwright-diagnostics/adjacent-costs.md)
yielded 45 groups covering 371 pairs each. Prioritize the 23 transitions
to the enabled template button, then the 44 recurring dialog closes.
Measure the sum and p95 of the full pair with one click and the original
assertions. The comparison runs offline. Live validation is pending.

## S8-502 · Individual Playwright waits during login

[Of 144 logins](../audits/2026-12-23/playwright-diagnostics/native-waits.md), 118 used three calls and 26 used two.
The median difference includes application readiness. Record native
durations and outcomes per call in the lab. Compare the split and joined
schedules with a plain control, preserving fast calls and the deadline.
Next identify the targets of 383 steps combining one wait and input_value.

## S8-501 · Check worker addresses while reading

[All 181 archives matched S8-500](../audits/2026-12-23/playwright-diagnostics/reader-addresses.md). Across two 1,000-case
runs, median time for the decoded validation stage fell by 14.5%.
Full ledger reads took 2.7% less time in this sample. Browser runtime
remains unmeasured. Next quantify repeated native Playwright waits
during NextDish login while preserving strictness and the deadline.

## S8-500 · Verify worker completion before merging

[Review of 181 archives](../audits/2026-12-23/playwright-diagnostics/xdist-boundaries.md) found two false passes.
Check boundaries, ownership and sequence in physical xdist order.
Next compare an integrated scan against this separate in-memory pass.
Preserve all five new diagnostics and every confirmed crash outcome.

## S8-499 · Consistent shared xdist collections

[Among 181 archives](../audits/2026-12-23/playwright-diagnostics/shared-inventory.md) one previously successful run declared three
workers but recorded two collections. Both tests still passed and the run
is now incomplete. Validate ordered selections in five shared queue modes.
Next examine missing worker boundaries on idle and replacement shards.

## S8-498 · Controller completion and manifest variants

[Across 90 archived runs](../audits/2026-12-23/playwright-diagnostics/manifest-completion.md) all 104,543 source records matched.
One damaged archive gained a diagnostic for missing controller completion.
Check completion fields and ordered case identities before merging shards.
Next examine divergent worker inventories under `load` and missing cases
with unchanged totals.

## S8-497 · Saving the run manifest

[Across eight worker ledgers](../audits/2026-12-23/playwright-diagnostics/manifest-checkpoints.md) chunked reads reduced peak traced
Python allocations from 17.44 to 0.26 MiB for size and digest calculation.
Masking the selected cases again took about 38% less time on six NextDish
archives. Next compare completed manifest requirements with reader checks
and characterize older formats.

## S8-496 · Mask the collected inventory once per record

[Across two thousand-case archives](../audits/2026-12-23/playwright-diagnostics/collection-redaction.md) each of four workers saved
the entire inventory. Preparing the eight records took 746 ms in total
versus 1,741 ms. Queue contents matched for 96,988 events. Measure
repeated inventory processing in the manifest next, including a change
of registered secrets across checkpoints. Live pytest startup is pending.

## S8-495 · Prepare report cards in one pass

[Replaying 90 saved ledgers](../audits/2026-12-23/playwright-diagnostics/report-index.md) preserved event references and order
across 2,474 cards. Data preparation in Node took 33.18 ms versus 72.30 ms
total for two thousand-case runs, and 34.53 ms versus 60.13 ms for six
NextDish runs. Measure time to the first interactive failed card and markup
parsing in Chromium next. Pytest execution time remains outside this sample.

## S8-494 · Reruns and report warnings

[90 archives](../audits/2026-12-23/playwright-diagnostics/report-warnings.md) contain 2,348 final outcomes and 126 earlier
attempts. HTML separates these counts and keeps target changes visible
alongside incomplete runs. Next measure the cost of preparing collapsed
details on a thousand cases. Preserve steps, page search and printing.

## S8-493 · HTML report data preparation

[Loading, redaction and script serialization](../audits/2026-12-23/playwright-diagnostics/report-json.md) took 6.29 s
instead of 16.02 s across six NextDish runs and 7.03 s instead of
7.48 s across two 1,000-case runs. All 13 archives retained the same
JSON and attempt outcomes. Next check simultaneous warnings for an
incomplete run and a change to the application under test.

## S8-492 · Repeated evidence values

[Across 96,988 archived events](../audits/2026-12-23/playwright-diagnostics/redaction-scalars.md) reapplying redaction took
19.1–19.4% less time. In-memory event preparation for the two large
runs improved by 3.74–4.34% in two passes. Mutable policies now force
fresh checks on read. Next measure full report loading and compare
attempt outcomes, including damaged ledgers.

## S8-491 · Redaction cost

[Two passes over 96,988 archived events](../audits/2026-12-23/playwright-diagnostics/redaction-prefixes.md) preserved queued
bytes across all shards. In-memory event preparation took 1.05–5.62%
less time across two 1,000-case archives. NextDish varied substantially.
Next explore repeated work on nested fields while preserving name checks
across mixed case and Unicode.

## S8-490 · Dashboard timing integrity

[Individual heading samples](../audits/2026-12-23/playwright-diagnostics/dashboard-samples.md) matched 144 historical login
timers. New captures must reconcile probe counters with the recorded
heading when available. Run the pending browser comparison across both
schedules and the control, preserving all outcomes and reporting p95,
call counts and whole-module time.

## S8-489 · Operation and outcome totals

[Summary construction](../audits/2026-12-23/playwright-diagnostics/wait-sums.md) took 18.18% less time for 1,992 complete
samples, about 4.4 ms per thousand samples. Operation and outcome rows
remain independent. All 144 NextDish dashboard waits matched the host
clocks. Next cross-check their individual probe records before comparing
Playwright schedules.

## S8-488 · Individual engine calls

[85 saved ledgers](../audits/2026-12-23/playwright-diagnostics/slowest-waits.md) support a bounded ranking in `timing` and
`inspect --timing` without new events. Twelve calls in CORE-443 account
for 74.3% of successful tests' visibility time across six runs. Next,
measure the gap between dashboard visibility and Playwright's return
with missing-signal controls. Pytest and live Chromium checks remain pending.

## S8-487 · Assemble events without an extra dictionary

[Both writer improvements together](../audits/2026-12-23/playwright-diagnostics/writer-merge.md) cut in-memory preparation
by 15.28–17.94% on two 1,000-case journals and 5.41–8.55% on NextDish.
All shard queue hashes matched. Next investigate 558 successful
expect_visible calls in NextDish.

## S8-486 · Field checks during evidence recording

[Reprocessing 96,988 archived events](../audits/2026-12-23/playwright-diagnostics/writer-keys.md) preserved queued bytes
per shard. In-memory preparation took 12.35–16.67% less time across two
1,000-case journals. Results varied on NextDish. Next measure the cost
of merging test bindings with the per-event fields.

## S8-485 · Repeated strings in failure history

[Paired measurement of S8-484 and S8-485](../audits/2026-12-23/playwright-diagnostics/history-memo.md) cut history generation
time by 21.96% on the large pair and 19.80% on NextDish. All 32 files
matched byte for byte. Next measure event recording costs on passing tests.

## S8-484 · Faster failure history

[32 histories](../audits/2026-12-23/playwright-diagnostics/history-decoder.md) matched byte for byte. Building them took 10.6%
less time on two large journals and 15.0% less on NextDish. The strict
reader also rejects floating-point overflow. Next measure duplicate
text sanitization within one history while retaining all redaction rules.

## S8-483 · Settling during failure capture

[Measure the pack's settle call directly](../audits/2026-12-23/playwright-diagnostics/pack-settle.md) and distinguish its
result from other waits in the attempt. All 85 older reports matched.
Next run the live two-wait control and compare raw, test and worker costs.

## S8-482 · Attempt accounting

[All 85 archived runs](../audits/2026-12-23/playwright-diagnostics/attempt-scopes.md) retained the same test and worker reports.
Processing attempts in two 1,000-case journals took 35.50 ms in total
versus 52.89 ms. Pairing remains independent for each test and the run.
Next measure the settle call directly inside failure capture.

## S8-481 · Faster wait summaries

[All 85 saved reports](../audits/2026-12-23/playwright-diagnostics/wait-projection.md) retained their data and rendered text.
Wait projection across two 1,000-case journals fell from 122.5 to 82.7 ms.
Keeping group attribution active during the first pass slowed large reports,
so attribution stays conditional. Next measure duplicate attempt accounting.

## S8-480 · Rank failed grouped checks by exclusive duration

[Saved-run timing](../audits/2026-12-23/playwright-diagnostics/failed-groups.md) found both CORE-463 failures and
20.017 s in the latest capture. All prior fields matched across
85 archives. The 30 new cases await execution. Next assess the
cost of the conditional second pass on large ledgers.

## S8-479 · Identify split observations and reject contradictory group evidence

[Archive review](../audits/2026-12-23/playwright-diagnostics/group-integrity.md) preserved 5,930 UI bindings across 85 runs.
A split observation now identifies the failing step. Row membership
and shared ambiguity must agree in the engine reply and saved evidence.
22 new and 12 strengthened cases await execution. Next audit time
attribution for grouped failures.

## S8-478 · Build grouped checks without copying growing selector prefixes

[Selector comparison](../audits/2026-12-23/playwright-diagnostics/scan-arms.md) matched 4,850 collection checks and
12 five-field groups. Native locator constructions per group fell
from 53 to 11. The 31 new cases and live timing await execution.
Next audit how reports distinguish simultaneous matches from fields
seen in different observations.

## S8-477 · Construct the fingerprint query in one locator

[Playwright 1.62.0 comparison](../audits/2026-12-23/playwright-diagnostics/fingerprint-scan.md) matched 12,032 selectors
byte for byte. Preparation saved 5.8–6.6 ms per thousand requests.
The 31 cases and browser timing await execution. Next examine
selector construction for grouped assertions.

## S8-476 · Format evidence addresses without a temporary list

[Archive comparison](../audits/2026-12-23/playwright-diagnostics/target-description.md) matched 17,512 addresses. The saving
was 0.12–0.18 ms per thousand Python descriptions. Eleven cases
await execution. Next examine the 3.38 s spent in secondary calls
on 414 scoped role clicks. Keep fresh post-action observation.

## S8-475 · Build exact text filters without redundant Python regex work

[Playwright selector comparison](../audits/2026-12-23/playwright-diagnostics/text-candidate.md) matched 4,898 archived
observations. Construction took 16.26% less time across two large
archives and 17.92% less across six NextDish modules. The saving is
about 5–7 ms per 1,000 text checks. Live time remains unmeasured.
The 68 new cases await execution. Next profile successful step diagnostics.

## S8-474 · Count raw matches on the same Playwright path

[Opt-in counted-list experiment](../audits/2026-12-23/playwright-diagnostics/row-count-scan.md) reduced projected selector bytes
by 16.49% across 2,403 archived reads. Twelve Python builds took 3.36 ms
vs 3.93 ms. Browser latency remains unmeasured. Keep the current engine
pending 70 live controls and paired reads, including duplicate-heavy lists.

## S8-473 · Keep only candidate events for UI comparisons

[Control indexing](../audits/2026-12-23/collection-guard/control-index.md) retained 44 of 11,000 events per large run.
Offline attempt indexing and pinned review took 8.12% less time across
two 1,000-case archives and 10.80% less across six NextDish runs.
Forced full lookup took 0.89–2.54% longer. The 26 cases await pytest.
Next examine repeated Playwright calls while waiting for grouped checks.

## S8-472 · Enforce approved actions in negative controls

[Plan review](../audits/2026-12-23/collection-guard/negative-actions.md) excluded an archived mismatch without its required
selection and kept all eight eligible failures across two 1,000-case runs.
Ordinary diagnostics matched on 11 runs. The 39 new cases await pytest.
Next measure repeated event indexing for action and result comparisons.

## S8-471 · Match UI failures across runs

[Negative proof](../audits/2026-12-23/collection-guard/negative-ui.md) now compares the operation, engine type, target
and check settings, including all fields of a simultaneous observation.
All 5,930 archived UI observations mapped to steps. The 39 new cases
await pytest. Next check controls that change the required action while
retaining the result check.

## S8-470 · Reject substituted negative evidence

[Cross-run proof comparison](../audits/2026-12-23/collection-guard/negative-oracles.md).
Both claim and variant proof check the project, plan, case and variant.
A failed assertion must retain its claim, ID and oracle kind.
A substituted API failure alone can no longer prove a UI assertion.
Both archived control pairs retained their original reports.

## S8-469 · Reduce per-event work while a test is running

[Comparison across 96,988 archived events](../audits/2026-12-23/collection-guard/writer-fields.md).
Reuse analysis of unchanged short strings within a bound attempt.
Registration of a secret invalidates prior decisions. Deferred event
processing on two 1,000-case archives took 20.13% and 27.93% less time
in opposite orders. Output hashes matched. Full suite timing is pending.

## S8-468 · Distinguish row reads from polling pauses

[CORE-463 measurements and live controls](../audits/2026-12-23/playwright-diagnostics/row-cost.md).
Timing reports now separate time in joint reads and pauses, and count
terminal timeouts and late replies. Previous summaries matched across
2,400 wait records. Keep the existing cadence pending live duplicate
and remount checks.

## S8-467 · Avoid copying private event records during export

[Both projections matched on 85 archives](../audits/2026-12-23/playwright-diagnostics/export-rows.md).
On 1,000-case inputs the second reconciliation after redaction
used 1.38 MB of additional peak allocations, down from 23.87 MB.
Mean time for this step fell from 335 to 215 ms. Measure plugin
output separately before estimating full export performance.

## S8-466 · Reduce allocations during inspection

[Measurements and parity checks on 85 archives](../audits/2026-12-23/playwright-diagnostics/inspect-allocation.md).
Inspection now skips the export tree. Across two 1,000-case ledgers
peak additional model allocations fell from 5.142 to 3.274 MB.
Eight timed inspections saved an average of 128 ms each (6.02%).
Reports matched. Browser execution time was outside this measurement.

## S8-465 · Reuse one locator inside a step

[Step-scoped locator reuse](../audits/2026-12-23/playwright-diagnostics/step-locator.md)
reduced returned locator objects from 2,524 to 1,232 per projected
NextDish module. Each browser observation stays fresh. Next check
replacement fingerprints and full module time including GC pauses.

## S8-464 · Time the menu transition through button readiness

[The paired experiment](../audits/2026-12-23/playwright-diagnostics/button-clock.md)
now defers its page read until after the enabled check. Later transitions
accounted for 47 of 51.6 seconds in six archives. Compare their total and
p95 in both orders and protect the first transition separately.

## S8-463 · Time the action and the following check

[`testence timing`](../audits/2026-12-23/playwright-diagnostics/step-offsets.md)
now ranks opposite changes in adjacent steps. In CORE-442 the click
took 46.5 ms less, but the pair saved only 4.8 ms. Checked 2,996 pairs
across four workers. Next measure the whole transition to a ready form.

## S8-462 · Click phase attribution

[Bound the interval after the DOM marker](../audits/2026-12-23/playwright-diagnostics/click-intervals.md)
inside the initial search, its polling gaps and subsequent pointer retries.
All 144 menu entries had one pointer attempt. Prioritize lookup gaps
and compare time through the next screen's enabled button.

## S8-461 · Private fingerprints within a form

[Reuse the original field locator](../audits/2026-12-23/playwright-diagnostics/scoped-field.md)
in the isolated diagnostic selector for exact labels and named controls
within one simple CSS scope. The 276 archived reads cost 1.003 seconds.
Check privacy, parity and time through the next action on both channels.

## S8-460 · Last polling pause

[After a middle sample](../audits/2026-12-23/collection-guard/window-pause.md)
the final pause can stop at the edge of the window. Keep the closing
read and deadline. Compare real time and call counts for aligned and
unaligned windows before claiming a speedup.

## S8-459 · Evidence for stability windows

[The final matching sequence](../audits/2026-12-23/collection-guard/persistence-window.md)
has its own count and span. Legacy evidence must meet the available
lower bounds. Measure the last polling pause after two matches and
guard against rollbacks and overshooting the deadline.

## S8-458 · First read after a mutation

[Require both retained GETs](../audits/2026-12-23/collection-guard/persistence-polls.md)
to agree on the endpoint. Allow a transient error before a usable response.
All 126 archived observations with multiple reads kept their verdicts.
Run the 21 new controls, then check minimum sampling for stability windows.

## S8-457 · Confirming persisted state

[Replay](../audits/2026-12-23/collection-guard/persistence-oracle.md)
now checks the API source, boolean outcome and typed payload of a linked
observation. All 252 archived runs retained their verdicts. Run the ten
new damage controls and collection suites, then review the first poll
when a check takes multiple reads.

## S8-456 · Export model construction

[Reuse a projection](../audits/2026-12-23/playwright-diagnostics/attempt-projection.md)
when the worker's most recent project, case, variant and attempt
strings all match by identity. Model construction took 8.91% less
time across two 1,000-case archives and 10.44% less on NextDish.
Full inspection timing remains inconclusive. Include input and output
costs in the next idle-host comparison.

## S8-455 · Playwright field polling

[Visible value checks](../audits/2026-12-23/playwright-diagnostics/field-pacing.md)
now deduct the current snapshot cost from the next polling gap.
78 of 612 archived checks needed further reads. The 157 pauses
took 3.75 seconds. Verify confirmation latency, p95, snapshot counts
and verdicts in Chromium.

## S8-454 · State confirmation after a click

[`testence timing`](../audits/2026-12-23/playwright-diagnostics/state-probes.md)
separates state mismatches, probe timeouts, inter-probe pauses and
native expectations on successful checks. Six archived modules spent
2.22 of 9.94 seconds of post-menu button checks in explicit pauses.
Validate new counters in Chromium. Include button readiness when
comparing initial menu lookup schedules.

## S8-453 · Playwright diagnostics on successful clicks

[Deferred source lookup](../audits/2026-12-23/playwright-diagnostics/click-stack.md)
preserved formatted output for 3,708 modelled stacks. Median
construction time for 618 summaries fell from 113.3 to 1.6 ms.
Formatting every stack took about 141 ms in both arms. End-to-end
Chromium timing remains open. Initial menu search stays first.

## S8-452 · Measuring a list in Playwright

[`ex.boxes`](../audits/2026-12-23/playwright-diagnostics/box-collection.md) now checks that the same nodes
remain in order after measurement. At 20 matches and a positive
minimum the binding predicts 43 commands instead of 63. Live timing
and 40 controls are pending. The six NextDish archives contain no
boxes calls. Prioritize the first click's locator search there.

## S8-451 · Worker ledger merge

[Validation and ordering](../audits/2026-12-23/playwright-diagnostics/worker-merge.md) took 2.61–5.73% less
time across four-worker archives, with 11 of 24 blocks faster. Full
single-ledger NextDish reads took 1.72–7.43% longer. Verify on an idle
host. Keep live Playwright comparisons ahead of further parser tuning.

## S8-450 · Wait totals in pytest

The [controller summary](../audits/2026-12-23/playwright-diagnostics/terminal-profile.md) flags incomplete worker
ledgers. All 63 archived retries with shared evidence packs now retain
slow steps and withhold misleading wait totals. Speed results varied.
Next measure decoding and validation of worker ledgers separately.

## S8-449 · Inspection with timing

[`testence inspect RUN --timing`](../audits/2026-12-23/playwright-diagnostics/inspect-timing.md)
shares one ledger read and one profile. Producing both reports took
44.64% less time on the four-worker scale archives and 47.59% less on
NextDish. These measurements cover saved reports only.

## S8-448 · Chronological ledger reads

[Already ordered single ledgers](../audits/2026-12-23/playwright-diagnostics/reader-order.md)
avoid a second pass for sorting. NextDish validation and ordering took
22.41% less time across 72 paired blocks. Full report time was flat.
The 1.53% aggregate saving on four workers varied between passes.

## S8-447 · Button identity and read cost

[126 button checks](../audits/2026-12-23/playwright-diagnostics/button-sample.md)
spent 723 ms on final visibility and diagnostics across six runs.
The lab compares three commands with two and challenges the candidate
with replacements and state changes. Chromium timing is pending.

## S8-446 · Inline field diagnostics

[Saved-run timing](../audits/2026-12-23/playwright-diagnostics/field-timing.md)
counts explicitly marked field samples, including empty and failed
diagnostics. All eight earlier text and JSON reports were unchanged.
17,512 untimed records remain unmeasured.

## S8-445 · Same-sample visible field diagnostics

[612 bound checks](../audits/2026-12-23/playwright-diagnostics/field-sample.md)
spent 1.869 s of 10.108 s on separate fingerprint commands. Playwright
can return the fingerprint of the confirmed field during the successful
poll. Timeouts and pending polls remain. Live latency checks are pending.

## S8-444 · Focused case reference

[Case inventory](../audits/2026-12-23/playwright-diagnostics/inventory-case.md)
reduces the visible reference from 208,545 characters to 4,774 for CORE-341.
Compared both CORE-341 and parameterized CORE-139 against independent proof
selection on three archives. The complete ledger is still loaded.

## S8-443 · Screen inventory

[Inventory collection](../audits/2026-12-23/playwright-diagnostics/inventory-cost.md)
took 25.72–35.25% less time across four NextDish archives. Successful
expect_text samples have a separate list. Trap recovery respects worker
and variant boundaries. Browser duration was outside the comparison.

## S8-442 · Clock call identity

[Clock review](../audits/2026-12-23/playwright-diagnostics/clock-scope.md)
rejects changes in attempt type and explicit null identity fields.
Seven archived CORE-341 attempts retained all 35 calls across two
contexts per attempt. Execution of 29 controls remains pending.

## S8-441 · Assurance evaluation

[Comparing 2,144 attempts](../audits/2026-12-23/playwright-diagnostics/verdict-cost.md)
preserved all verdicts and reasons. Median time spent evaluating verdicts
fell by 11.93% in the scale series and 8.52% in NextDish. The first
difference is about 8.5 ms per 1,000 cases. Browser time was outside the
measurement. Mixed UI and API bindings and duplicates await regression.

## S8-440 · Profile frequent and slow steps

[Step ranking](../audits/2026-12-23/playwright-diagnostics/profile-ranking.md)
checks full IDs, excludes conflicting display labels and separates dropdown
modes. Saved profiling with a limit of 15 took 15.66% less time on the
1,000-case data and 21.87% less on NextDish. Full report reads improved
by 0.49% and 4.41%, with mixed directions on the larger archives.
Replay time was outside the measurement.

## S8-439 · Two visible frames for a settled panel

[Geometry checks](../audits/2026-12-23/playwright-diagnostics/settled-identity.md)
now require two consecutive visible frames inside the viewport.
With Playwright Python 1.62.0 the measurement checks the single match
against the original visible node. One fewer driver command is expected.
The paired page and iframe benchmark awaits a live run. The six NextDish
archives did not call this method.

## S8-438 · Prevent an unwanted change before autosave

[Native Playwright Python 1.62.0 locators](../audits/2026-12-23/playwright-diagnostics/select-value.md)
now send an exact value filter. A label collision must produce one change
for the intended option. Timing comparisons withhold a run percentage
when selection modes differ. Four archive pairs checked. Chromium
verification and live timings remain open.

## S8-437 · Repeated work in timing reports

[Workload computation](../audits/2026-12-23/playwright-diagnostics/workload-projection.md)
took 10.04% less time on the four-worker archives and 9.47% less on
NextDish. Complete NextDish comparisons took about 2% less time with
identical serialized reports. Dropped a slower declaration cache.
The menu polling experiment remains the next browser priority.

## S8-436 · Match the collected variants and expectations

[Timing comparisons](../audits/2026-12-23/playwright-diagnostics/timing-bindings.md)
check parameters and full declarations across inventories, starts and
ends. All four archive pairs retained their previous reasons to withhold
a percentage. The added check cost 54 ms per 1,000-case workload summary.
Next reduce repeated encoding without losing type or snapshot checks.

## S8-435 · Waiting for a menu link

Across [144 menu entries](../audits/2026-12-23/playwright-diagnostics/click-seek.md),
36.04 of 41.11 seconds elapsed before the first pointer attempt, including
page load. The isolated probe separates gaps and prechecks. Compare both
schedules for latency, CPU and missed defects before considering a change.
No live speedup measured yet.

## S8-434 · Changes in individual step time

[Run comparison](../audits/2026-12-23/playwright-diagnostics/step-changes.md) in `testence timing A B`
ranks changes before trimming. Verified all 20 top results in four
archived pairs. Next separate application readiness and selector
resolution on CORE-460 s10. 95.47% of click time preceded the first
attempt across six runs.

## S8-433 · Brief states after a click

[Transient controls](../audits/2026-12-23/playwright-diagnostics/pulse.md) compare the current schedule
and a 20 ms pause on disappearing text and a duplicate that quickly
becomes a single match. Any miss blocks a schedule change. Live proof
is pending.

## S8-432 · Playwright polling after clicks

[Text wait timing](../audits/2026-12-23/playwright-diagnostics/poll-spans.md) isolates 64 positions
responsible for 74.28% of send time among consistently repeated waits
after clicks. Separate callback, gap and post-cancellation time. Measure
observer overhead before comparing schedules. No live speed result yet.

## [S8-431. Descendant CSS diagnostics](../audits/2026-12-23/playwright-diagnostics/descendant-cost.md)

The new diagnostic path fits 90 reads in each of four archives.
Compare the first Playwright match and latency at 1, 50 and 500 nodes.
Separate renderer work from app latency on text waits after clicks.

## [S8-430. Text inside forms](../audits/2026-12-23/playwright-diagnostics/named-controls.md)

Use native DOM traversal to avoid skipping a transparent ancestor or
returning to a named form. Run 27 new controls and compare five markup
shapes, then profile frequent direct CSS targets in NextDish.

## [S8-429. Preparing Playwright outcome queries](../audits/2026-12-23/playwright-diagnostics/outcome-query.md)

Share live selector construction within a wait. Two archived shapes saved
0.092 ms per pair in Python. Measure full Chromium waits and profile
frequent NextDish operations next.

## [S8-428. Transient outcome conflicts](../audits/2026-12-23/playwright-diagnostics/wake-conflict.md)

Keep conflicts and duplicates seen at wake. A fresh confirmation remains
mandatory. Replay 14 disappearing faults on both engines, check the 33 new
controls and measure the extra selector work per poll.

## [S8-427. Playwright outcome signal](../audits/2026-12-23/playwright-diagnostics/outcome-signal.md)

S8-74 page medians were 15–19 ms to wake and 2.92 ms to confirm.
Use the native visibility filter with a separate duplicate arm.
Measure complete waits and guard conflicts that clear before confirmation.

## [S8-426. Concurrent outcomes with simple CSS](../audits/2026-12-23/playwright-diagnostics/css-outcomes.md)

One query checks direct simple CSS and semantic alternatives in the same page
or frame. Added 25 controls. Measure screen transitions, conflicts and
four-worker latency, then review the visibility signal before confirmation.

## [S8-425. Writing evidence](../audits/2026-12-23/collection-guard/wire-encoding.md)

Encoding, appending and hashing archived events in memory took 5.0% less
time across two 1,000-case runs and 10.7% less on NextDish. All 96,988 lines
matched. Next measure disk writes in both durability modes and verify
deferred writer failure handling.

## [S8-424. Explain rejected comparisons](../audits/2026-12-23/collection-guard/missing-summaries.md)

Both comparison commands identify missing summary fields by side and worker.
Four archived CLI calls returned exit 2 with empty stdout. Next attribute
the cost of writing evidence during execution, including JSON serialization.

## [S8-423. Ordering events for combined comparisons](../audits/2026-12-23/collection-guard/typed-order.md)

Preparing two archived 1,000-case runs for reconciliation took 26 and 17 ms
less respectively. Both comparisons retained all 968 membership changes.
Next diagnose missing run.end fields without printing ledger values.

## [S8-422. First dish click](../audits/2026-12-23/playwright-diagnostics/catalog-clock.md)

Across 138 archived triples the median excess before the first attempt was
30.522 ms. A lab probe separates resource completion, DOM insertion and title
input. Check its overhead in a serial ABBA run before attributing the gap.

## [S8-421. Reconcile independent worker histories once](../audits/2026-12-23/collection-guard/combined-merge.md)

Median combined comparison time fell from 3.47 to 3.14 s on two archived
1,000-test runs and from 816 to 790 ms on NextDish. Both directions
preserved all 968 membership changes. Next revisit Playwright and separate
first-row readiness from the cost of locating an available button.

## [S8-420. Collection counts and node IDs](../audits/2026-12-23/collection-guard/collection-counts.md)

Timing withheld percentages for 756 archived mismatched pairs and preserved
the expected −20% in 63 controls. Added 33 malformed data and omission cases.
Next measure repeated reconciliation when comparing variants and assertions
together. Preserve physical worker order checks and chronological step checks.

## [S8-419. Memory during ledger reads](../audits/2026-12-23/playwright-diagnostics/owned-rows.md)

On two archived 1,000-test runs, loading metrics used 16 MB less peak
working set. Timing reports used 11–13 MB less. All nine comparisons
preserved the output. Next check whether malformed collection counts
or node IDs can allow an invalid speed comparison.

## [S8-418. Reuse shard ends when building timing reports](../audits/2026-12-23/playwright-diagnostics/shard-ends.md)

Gather profiles in the main timing loop and keep unmerged worker ends.
Extracting fixture samples and end counts saved 19–24 ms in two archived
1,000-test runs. Each retained its four violations. Next measure peak memory
when releasing processed records and exercise missing and duplicate worker ends.

## [S8-417. First catalog selection](../audits/2026-12-23/playwright-diagnostics/row-order.md)

The first step was slower than the mean of the next two in all 138
archived triples. The largest click difference preceded the first
attempt. Run the balanced marker experiment on ready and delayed lists.
Then correlate the response and first visible row in one document.

## [S8-416. Find the container along the ancestor path](../audits/2026-12-23/playwright-diagnostics/row-ancestors.md)

Nested row fingerprints no longer issue a document-wide container query.
Run 12 new cases and paired reads on 10, 100 and 500 rows before and
after a button replacement. Rotate three distinct markers to separate
position effects from form updates. Speed impact remains open.

## [S8-415. Post-action read time](../audits/2026-12-23/playwright-diagnostics/fingerprint-timing.md)

`testence timing` breaks down fresh fingerprint reads by method. Matched
1,920 archived NextDish reads including 618 after clicks. Run 39 new
controls, measure recorder overhead and compare two post-click lookup
paths while preserving actionability.

## [S8-414. Private fingerprints and selection timing](../audits/2026-12-23/playwright-diagnostics/private-fingerprints.md)

Playwright now omits text at capture for 3,720 private reads identified
in six NextDish archives. Track selection by value separately. Run the
22 controls and compare short and long option lists, then measure fresh
post-click reads. The speed impact is open.

## [S8-413. Multiple reports from one ledger read](../audits/2026-12-23/collection-guard/export-many.md)

Repeat `--to` and add `--html` for one redacted snapshot and isolated
exporters. Preparing four views of 1,000 cases took 5.37 s versus 15.22 s,
with peak working set rising from 157 to 161 MiB. Run 29 controls and verify
final files. Next separate successful Playwright waits from framework overhead.

## [S8-412. Redaction before reporting](../audits/2026-12-23/collection-guard/ledger-redaction.md)

One pass over 136 archives took 15.79 s for redaction, down from 81.80 s.
All 139,108 reconciled events matched, plus 25 events from five older
captures with redaction markers. Run 31 controls and measure end-to-end
HTML, Allure, CTRF and JUnit output. Evaluate sharing a single read for
a multi-format request while isolating each consumer.

## [S8-411. Record identifiers and sequence numbers](../audits/2026-12-23/collection-guard/record-types.md)

Reject malformed IDs and sequence fields before sorting. All ordered events
matched across 136 archives. Review added 37 cases for 68 pending controls
in total. Next run those controls and check for redundant report reads.

## [S8-410. Ledger provenance](../audits/2026-12-23/collection-guard/reader-provenance.md)

Reserve legacy provenance for imported records. All 139,116 ordered events
matched across 136 archives. Validation took 12.63 ms less while total read
time grew by 40.41 ms in one pass. Run 31 controls and check for redundant
decoding when generating multiple reports from a run.

## [S8-409. Step pairing and workload comparison](../audits/2026-12-23/collection-guard/step-pairs.md)

Distinguish nested operations from adjacent operations with identical
completion order. All prior workload fields and 3,282 attempt projections
matched across 136 archives. Rebuild older reports for the new `nesting`
digest. Run the 52 controls and measure reading, normalization and
integrity validation separately next.

## [S8-408. Single UI check boundaries](../audits/2026-12-23/collection-guard/leaf-checks.md)

Reject actions nested inside a bound check while preserving scenario wrappers.
Stop processing assertion-free steps after popping their frame. Eight timing
reports matched byte for byte. Run the 39 controls, inspect broken step nesting
and separate workload generation from ledger reading next.

## [S8-407. Assertion fields and simultaneous UI reads](../audits/2026-12-23/collection-guard/assertion-fields.md)

Validate all seven assertion fields for in-memory evaluation and reject
nested steps inside simultaneous checks. All 3,282 archived projections
matched. Run the 51 new controls, measure total report cost and inspect
nested actions during individual UI checks next.

## [S8-406. Ledger parsing and missing wait totals](../audits/2026-12-23/playwright-diagnostics/ledger-strings.md)

Kept the current parser. A single pass with a temporary dictionary saved
3.9% on two large archives and cost 9.4% on six NextDish archives. Five
test modules now pass extended type checks. Run those controls in pytest
and review the payload types for required and simultaneous assertions next.

## S8-405. Comparing recorded network activity

[Timing comparisons](../audits/2026-12-23/playwright-diagnostics/network-comparison.md) now include writes, mock and WebSocket gate
events and network waits per variant. Of 136 archived runs, 132 had older
writes without a mock flag. The lab separates ready and pending Playwright
events. The 82 new controls await execution.

## S8-404. Waiting for the response to an action

[Network waits](../audits/2026-12-23/playwright-diagnostics/network-candidates.md) filter each request by URL and method once per wait.
Body, completion and predicates are checked again. Logged adapters must return the
current window's record. The SPA probe requires a visible outcome and a single
server receipt. The 84 new cases and live measurements await execution.

## S8-403. Locator suggestions on failure

[Candidate scans](../audits/2026-12-23/playwright-diagnostics/candidate-scan.md) include H4–H6 and withhold suggestions on overflow.
A bounded per-ranking cache saved 2,460 text comparisons across six archives
with all 10,686 scores preserved. Live Chromium verification is pending.

## S8-402 · Native wait return time

[The dashboard experiment](../audits/2026-12-23/playwright-diagnostics/dashboard-return.md) now changes the polling schedule
only for the intended post-login heading. Fingerprints and end records
took 1.330 s after 144 archived waits. The report bounds detection latency
using the browser round trip. A paired live comparison is pending.

## S8-401 · Time within steps without method labels

[Six archived runs](../audits/2026-12-23/playwright-diagnostics/step-sources.md) show median totals per 24 scenarios
of 11.70 s in wait_for, 6.24 s in database reads and 5.24 s awaiting events.
The 144 successful dashboard heading checks account for 262 of 279 intermediate
wait_for exceptions. Measure detection latency after the heading appears while
preserving strict matching and the deadline.

## S8-400 · Ledger parsing and nested actions

[Two ordered key caches](../audits/2026-12-23/collection-guard/ledger-pool.md) preserved all 96,988 archived rows.
The second added 30 ms across two 1,000-test archives and saved 56 ms
across six NextDish archives. The parser stays unchanged. Next, attribute
time inside 667 steps without method labels after subtracting their children.
The 28 new parser cases await execution.

[S8-399](../audits/2026-12-23/collection-guard/plan-findings.md) · UI plan diagnostics identify the first
recorded failure in each attempt and link dependent checks to earlier
failures. Six archives matched 132 failed assertions and six links from
s50 to s45. The 22 new cases await execution.

[S8-398](../audits/2026-12-23/collection-guard/visual-observation.md) · Screenshot assurance checks the pixel verdict,
baseline binding and artifact references. Read 240 archived comparisons.
Each of six NextDish runs has 22 failed assertions and one unmet
prerequisite under current plan review. The 84 new cases await execution.

[S8-397](../audits/2026-12-23/playwright-diagnostics/nested-fingerprint.md) · Button diagnostics in 414 of 3,708 click
steps accounted for 23.7% of the time spent on post-click reads. The
new query follows the marker through a matching container to its row.
The native click stays unchanged. The 35 controls and paired timings
are pending.

[S8-396](../audits/2026-12-23/playwright-diagnostics/row-samples.md) · Two CORE-463 steps took 10.1–10.8% of each
archived run. Row diagnostics count identical replies and fields that
only matched across separate samples. Consecutive identical flags avoid
another parse. Every browser read remains. The 62 new cases and the
effect on elapsed time await execution.

[S8-395](../audits/2026-12-23/playwright-diagnostics/ledger-ranges.md) · Ledger parsing now matches the test binding directly
in the input bytes. All six archived files round-tripped byte for byte.
Parsing 42,894 events took 976 versus 911 ms in one comparison. Both orders,
damaged ledgers and end-to-end report costs still need verification.

[S8-394](../audits/2026-12-23/playwright-diagnostics/text-sync.md) · All six archives reconcile 475 bound text checks
and three synchronization waits with 478 engine operations each. The selector
now reuses its JSON encoder. The 41 new controls and a timing comparison
are pending.

[S8-393](../audits/2026-12-23/playwright-diagnostics/text-probes.md) · The timing report now counts native calls and
intermediate timeouts in successful text checks. Each archive contains
478 engine waits and 475 bound UI steps. The two counts stay separate.
The 45 controls and the timing comparison await execution.

[S8-392](../audits/2026-12-23/playwright-diagnostics/poll-context.md) · In six archives, 89 consistently repeated waits
after clicks account for 73.15% of all text-check time inside `send`.
The report now separates reloads and compares fixed groups across runs.
The 33 report controls and live driver measurements remain pending.

[S8-391](../audits/2026-12-23/playwright-diagnostics/text-wrap.md) · A zero-width space at a soft line break now
needs supporting line geometry and rendered spelling. Internal nonbreaking
spaces stay distinct in exact checks. The expanded set of 99 cases and
five paired layouts awaits a Chromium run.

[S8-390](../audits/2026-12-23/playwright-diagnostics/text-layout.md) · A hidden separator can no longer join
visible words. Multi-part labels reuse one Range within a single sample.
The 71 browser controls and four paired DOM shapes await execution.

[S8-389](../audits/2026-12-23/playwright-diagnostics/state-budget.md) · 296 of 300 hidden checks used one
Playwright wait. Kept the polling intervals. State checks now deduct
lookup time and reject late frame confirmations. The 61 controls
and end-to-end timing comparison await execution.

[S8-388](../audits/2026-12-23/playwright-diagnostics/issued-row.md) · A reviewed POST and its fresh singleton
list read can supply the ID for a later UI revocation. The 58 checks
await execution. Next measure the S8-386 Playwright waits and review
an explicit second read origin.

[S8-387](../audits/2026-12-23/playwright-diagnostics/collection-proof.md) · For DELETE 204 followed by a list read,
a reviewed rule now binds a pytest parameter to the retained row.
The 49 cases and seven browser variants await execution. A generated
ID still needs a link to the independent read after creation.

[S8-386](../audits/2026-12-23/playwright-diagnostics/visibility-probes.md) · 144 dashboard checks involved
406 native waits. Timing reports now distinguish intermediate timeouts
from failed checks. Keep default intervals while the two schedules await
a paired comparison. The 33 new cases await execution.

[S8-385](../audits/2026-12-23/playwright-diagnostics/collection-transition.md) · All 14 NextDish DELETE scenarios retain the
revoked invitation. Check the transition on the same row. Older logs require
manual review. The 54 new cases await execution. Measure dashboard readiness
next. The full sign-in sequence spans 6.13–6.62% of summed test durations.

[S8-384](../audits/2026-12-23/playwright-diagnostics/delete-oracle.md) · Each NextDish run includes 38 writes with
status 204. For an item DELETE, check presence before the click and
absence afterwards. Other 204s need manual review. Reuse seven draft
shapes across 200 writes. The 42 cases and generator timings are pending.

[S8-383](../audits/2026-12-23/playwright-diagnostics/network-window.md) · Each of 126 abort controls recorded two
waits and charged the full duration to success. Record one outcome
and skip unrelated requests on later polls. A missing request record
prevents proving absence or uniqueness. The 28 new cases are pending.

[S8-382](../audits/2026-12-23/playwright-diagnostics/oracle-hints.md) · In 126 archived control runs the suggestion
tool could treat mocked saves as real. Track individual response
provenance and match the actual GET before grouping. Separate parent
and entity ids and reuse path templates per digest. The 34 new cases
and replay of 882 archived writes are pending.

[S8-381](../audits/2026-12-23/playwright-diagnostics/network-taps.md) · Six NextDish archives imply at least 12,068
header dictionaries built with body capture off. Skip those reads
in the Playwright listeners. Keep request metadata and the response
when decoding fails. The 19 new cases and paired timing are pending.

[S8-380](../audits/2026-12-23/collection-guard/attempt-artifacts.md) · Both failures pointed to the second pack in
63 archived retry runs. Give each attempt its own directory and flag
ambiguous old packs. Two 1,000-case runs left 996 empty folders each.
Playwright now requests a destination only when saving a recording.
Retry, export and browser regression checks are pending.

[S8-379](../audits/2026-12-23/collection-guard/writer-binding.md) · In each large ledger, 27,004 events repeated
the same labels and plans as their 1,000 attempt starts. Reuse masked
labels and flat plan copies until the binding or secrets change. Clear
the prior oracle difference on rebind. Writer parity and timings in
three modes are pending.

[S8-378](../audits/2026-12-23/collection-guard/pack-history.md) · The 24 NextDish packs retained 318 of 7,818
matching events. History now projects only candidates for the bounded
suffix. Triage warns about omissions and counts the captured logs once.
Verified source hashes across 32 archived packs. Byte parity between
versions and timing still need a run.

[S8-377](../audits/2026-12-23/collection-guard/worker-overhead.md) · The aggregate can compare four workers
by parsing four final timestamps instead of 1,000. Phase accounting
now checks each attempt so a duplicate cannot hide a missing sample.
Recounted eight source ledgers. Regression and paired timings are pending.

[S8-376](../audits/2026-12-23/collection-guard/ui-observation.md) · UI review now checks the actual target and
typed result flags. An API body cannot stand in for observed text.
We inspected the shape of 5,870 archived observations. The 645 mutations
and report cost measurements remain pending.

[S8-375](../audits/2026-12-23/playwright-diagnostics/text-polls.md) · Across six NextDish runs, 101 of 475 text checks
accounted for 84.2% of the time inside `send` for text assertions.
An opt-in probe will compare polling counts, driver CPU and elapsed time.
The default schedule is unchanged. No speedup has been measured.

[S8-374](../audits/2026-12-23/collection-guard/typed-scope.md) · Strict UI review reuses
attempt membership within one pass. Each 1,000-variant archive
suggests 3,000 redundant scope lookups. Malformed parameter maps
now invalidate bound observations. Report parity and timings are pending.

[S8-372 and S8-373](../audits/2026-12-23/collection-guard/attempt-parameters.md) · Export now materializes
parameters once per attempt. Each archived 1,000-variant run previously
required 27,004 conversions. Events missing a node ID now use the matching
attempt, with worker-scoped lookup for imported names. Mixed-ledger tests
and end-to-end report measurements remain open.

[S8-371](../audits/2026-12-23/playwright-diagnostics/dashboard-clock.md) · The first menu click took a median
444.7 ms across 20 saved runs. The remaining 460 clicks took a median
279.7 ms. CORE-460 always ran first. Separate order from scenario effects.
The optional browser observer and negative controls await execution.

[S8-370](../audits/2026-12-23/playwright-diagnostics/repeated-steps.md) · Saved-run timing now ranks recurring
successful labels by exclusive time outside the largest observation.
Two groups took 11.76–12.26 s per 24 cases in six archived runs. No single
member reached the top 15. Next verify the report against the archives and
measure the delay between target readiness and detection.

[S8-368 and S8-369](../audits/2026-12-23/playwright-diagnostics/list-window.md) · Playwright list reads check the actual
returned rows and take one selector call when ready. Kit checks reject late
confirmations and incomplete observation windows. Browser behavior and
wall time still need validation.

[S8-367](../audits/2026-12-23/collection-guard/each-handoff.md) · Added queue transfer checks for the built-in
xdist 3.8.0 `each` scheduler. A controller receipt, a replacement marker
and an open attempt must agree. Invalid transfers retain the full inventories.
Real replacement and reader cost still await verification.

[S8-366](../audits/2026-12-23/collection-guard/worker-replacement.md) · The report now matches a crash to its worker.
Complete inventories avoid another scan of attempt boundaries. Twelve
regression cases and a separate xdist replacement probe await execution.
Static checks passed. Timing and reassigned copy counts remain open.

[S8-365](../audits/2026-12-23/collection-guard/envelope-cost.md) · Reading two 1,000-variant reports
took 8.33% and 3.42% less time. Arrays of pairs are rejected as ledger
events. [S8-363](../audits/2026-12-23/collection-guard/retry-workers.md) · Corrected missing copy attribution
after interrupted retries, duration samples and JUnit session time.
A real xdist worker crash during a retry is covered.

[S8-364](../audits/2026-12-23/playwright-diagnostics/reader-schedule.md) · Starting the reader early on the first
case reduced mean CLI time for two cases by 5.66% on one worker.
The result on two workers was inconclusive. [S8-362](../audits/2026-12-23/playwright-diagnostics/guest-cleanup.md)
kept both the launch timeout and the profile cleanup error under a Windows
file lock. Both experiments remain local.

[S8-358](../audits/2026-12-23/collection-guard/fixture-wake.md) · Short HTTP fixtures can use
[`serving_port`](reference.md). Setup and teardown for 13 servers
took 77 ms instead of 768 ms. Total module time was inconclusive.

[S8-359](../audits/2026-12-23/playwright-diagnostics/guest-lifetime.md) · Profile cleanup hid a guest browser timeout
on Windows in the NextDish harness. [S8-360](../audits/2026-12-23/playwright-diagnostics/loyalty-channel.md) and
[S8-361](../audits/2026-12-23/playwright-diagnostics/loyalty-field.md) · Starting the reader early reduced setup
including the first read by 36.27% for the first case only. Next,
measure early startup just for the first case per worker. Both
experiments remain local.

[S8-357](../audits/2026-12-23/collection-guard/attempt-names.md) · Metrics, negative
controls and HTML now keep legacy names distinct from structured
attempt keys. HTML and JUnit use the same test stream in the regression.

[S8-354 and S8-355](../audits/2026-12-23/collection-guard/attempt-projection.md) · Reading two 1,000-variant runs from disk
took 3.82% and 1.22% less time. Fixed a lost failure caused by a legacy
name collision and a duplicate missing result after an interrupted retry.
[S8-353](../audits/2026-12-23/collection-guard/fixture-next.md) · Teardown of 13 fixtures saved 3.11 s per module run.

[S8-352](../audits/2026-12-23/playwright-diagnostics/port-lifetime.md) · A Windows port file lock test stopped only the selected
Chromium process tree. [S8-356](../audits/2026-12-23/playwright-diagnostics/loyalty-pipe.md) · Matching the request sequence
and operation rejected stale responses in three simulated loyalty flows.
S8-360 covers both ends of the pipe.

[S8-345 and S8-348](../audits/2026-12-23/playwright-diagnostics/reader-clock.md) · Across two pairs of 24 NextDish scenarios,
starting the reader during setup and sharing the QR decoder within a
module reduced mean pytest time by 9.23 s (4.70%). All 1,063 results
matched, including four violations. Both modes are experimental.
[Port file contention](../audits/2026-12-23/playwright-diagnostics/port-sharing.md) and [decoder shutdown](../audits/2026-12-23/playwright-diagnostics/owned-decoder.md) were tested on Windows.

[S8-346](../audits/2026-12-23/collection-guard/fixture-pilot.md) · Faster server teardown saved 2.53 s across 78 Testence tests
in a single comparison. [S8-350](../audits/2026-12-23/collection-guard/each-review.md)
and [S8-351](../audits/2026-12-23/collection-guard/retry-review.md) · Direct UI plan review
now reports missing xdist each worker evidence and incomplete retry history
even if every surviving variant is verified.
[Regression checks](../audits/2026-12-23/collection-guard/series350.md).

[S8-342](../audits/2026-12-23/playwright-diagnostics/qr-session.md) · A dedicated session reduced decoding time
for 14 NextDish screenshots from 4.04 s to 0.49 s. Both readers ran
in the same experiment. [S8-344](../audits/2026-12-23/playwright-diagnostics/port-ready.md) · All 1,063 results
were present after three injected Chromium port file access errors.
Both experiments remain in the local plugin.

[S8-336](../audits/2026-12-23/collection-guard/loopback.md) · Shorter HTTP fixture shutdown reduced the time
for 47 tests across four modules from 16.17 s to 10.98 s in one comparison.
[S8-338](../audits/2026-12-23/collection-guard/small-rules.md) · Simple UI rules now take less work.
With the new safeguards, median paired review savings were 1.14%
on 24 small NextDish plans.

[S8-337](../audits/2026-12-23/collection-guard/interrupted-writes.md) · UI plan review detects misbound API
writes across interruptions and reruns. Both CI modes rejected all ten
damaged copies in [S8-340](../audits/2026-12-23/collection-guard/each-probe.md). The [report prototype](../audits/2026-12-23/collection-guard/each-coverage.md)
shows 24/48 verified results when two of four worker ledgers disappear.

[S8-335 and S8-339](../audits/2026-12-23/playwright-diagnostics/step-clock.md) · Cross-checked 2,450 steps in each
of two local NextDish runs. Run v spent 16.88 s in 150 Manager queries.
[S8-341](../audits/2026-12-23/playwright-diagnostics/input-budget.md) · Diagnostic reads took 5.42 s of 199.19 s.
Next priorities include first independent reads and [QR decoding](../audits/2026-12-23/playwright-diagnostics/qr-session.md).

[S8-334](../audits/2026-12-23/collection-guard/fixture-stop.md) · Faster local server shutdown saved an average
of 7.32 seconds in a 19-test API module. Only that fixture uses
the shorter polling interval.

[S8-332](../audits/2026-12-23/collection-guard/scenario-scale.md) · Parsing a synthetic 1,000-scenario plan fell
from 44.4 to 10.3 ms. Listing all missing cases in an empty report took
6.0 ms instead of 209.3. Reviewing a populated 35,000-event model
took 60.8 ms instead of 162.1. [S8-330](../audits/2026-12-23/collection-guard/attempt-writes.md) catches a test API write with
a missing or foreign attempt binding in independent UI review. Combined
review time across 24 small NextDish plans rose by a paired median of 1.44%.

[S8-328](../audits/2026-12-23/playwright-diagnostics/click-boundary.md) · Both buttons were removed before the delayed diagnostic
read in a new NextDish experiment. Visible and independent checks passed.
[S8-329](../audits/2026-12-23/playwright-diagnostics/row-scope.md) cut a synthetic 500-row flow by 11.58%, with slower small forms.
[S8-331](../audits/2026-12-23/playwright-diagnostics/fieldset-budget.md) bounds the potential savings in NextDish.
[S8-333](../audits/2026-12-23/playwright-diagnostics/step-budget.md) accounts for 28–37 s inside composite steps after subtracting their children.

[S8-325](../audits/2026-12-23/playwright-diagnostics/post-action.md) · A fresh isolated fingerprint now uses two selector
branches. Across 2,880 synthetic reads, total time fell by 14.19%
on Chromium and 13.07% on Headless Shell. Diagnostic text no longer
travels in the attribute exposed by Playwright's node preview. Fresh
post-fill fingerprints omit text in the ledger and the store.
In NextDish, diagnostic time across 1,136 actions fell by 1.51% and
8.85% respectively. Two extra empty reads after clicks in Shell
remain unresolved in the strict fingerprint comparison.

[S8-326](../audits/2026-12-23/playwright-diagnostics/read-deadline.md) · Reject the combined text and diagnostic deadline.
An expensive diagnostic caused 12 false failures across 198 edge cases.
[S8-327](../audits/2026-12-23/collection-guard/actor-writes.md) caught all five test client substitutions in two
browser contexts during independent review with a pinned plan.

[S8-320](../audits/2026-12-23/collection-guard/review-actions.md) · Review with `--ui-plan` now flags test client writes
from the beginning of a reviewed sequence until the visible result.
It caught 416 of 416 injected POSTs and produced no new errors for
416 GETs. In-memory review time fell by a paired median of 3.97% over
24 cases. [S8-322](../audits/2026-12-23/playwright-diagnostics/fingerprint-status.md) distinguishes empty, malformed and failed
fingerprint reads without an extra browser request.

[S8-321](../audits/2026-12-23/playwright-diagnostics/read-cost.md) · Combining text and fingerprint reads cut elapsed
time by 41–50% in three synthetic trials. [S8-323–324](../audits/2026-12-23/playwright-diagnostics/read-budget.md)
examine the scope. Separate fingerprint reads on 169 eligible NextDish
checks took 0.226–0.243% of session time. After isolating diagnostic
failures, synthetic trials saved 33–41%. Keep the prototype in the lab.
Next measure fresh diagnostics after click, fill and select.

[S8-318](../audits/2026-12-23/collection-guard/compare-proof-guard.md) · Replay comparison caught all 28 previously missed
UI substitutions and changes in action order. With 1,000 variants
per run, the event analysis took about 27 ms longer. Each ledger
was read once. A gesture missing from
both runs still needs an independent check against the UI plan.

[S8-315–317](../audits/2026-12-23/playwright-diagnostics/fingerprint-cost.md) · The fingerprint store reuses prepared masking forms
for an unchanged set of values. It checks for rotation before every
field. With rotation every 40 steps, median time for 1,000 records
fell from 833 to 134 ms. Across 24 NextDish cases in-memory writes
took 1.41–1.53 s less. Browser read times also varied, so the improvement
over an entire run remains unknown.

[S8-319](../audits/2026-12-23/playwright-diagnostics/selector-cost.md) saved 8.70% on repeated
scoped queries over 500 rows. None of 299 eligible NextDish queries
recurred within the last 16 candidates. Keep locator reuse in the lab.

[S8-310–314](../audits/2026-12-23/playwright-diagnostics/click-cost.md) · `testence timing` now separates recorded browser
GET groups from test API calls. Motion caused no actionability retries
in 1,236 NextDish clicks. Waiting for a 570 ms synthetic transform saved
33.56–37.15% but slowed the 120 ms case. Keep normal clicks. Next,
measure fresh fingerprint capture on field steps.

[S8-309](../audits/2026-12-23/playwright-diagnostics/channel-module.md) · Reproduced a locked port file and partial port
publication in the NextDish guest harness. A readiness prototype
passed 12 Chromium launches with real tab visibility changes.
Application integration and full scenario replay remain open.

[S8-307 and S8-308](../audits/2026-12-23/playwright-diagnostics/channel-module.md) · Across two complete pairs of 24 NextDish
scenarios, Headless Shell saved 24.27 seconds per replay and 7.71%
per stand cycle. Two of seven runs missed checks, one per build.
Changed variants now include pointers to the first and last failed
steps in each attempt.

[S8-306](../audits/2026-12-23/playwright-diagnostics/scale.md) · Four pairs of 1,000 short synthetic UI variants on
four workers saved 45.18% with Headless Shell, averaging 48.92 seconds
per run. All 32 injected failures were detected. Comparing both reports
together saved 43.82% on the first pair of ledgers.

[S8-305](../audits/2026-12-23/playwright-diagnostics/launch.md) · The supported Chromium Headless Shell channel cut
total time by 22.16% across eight pairs of three tests. Checked
CDP, emulation, isolation, traces and video. Removing the debug
port had mixed effects across the two builds.

[S8-304](../audits/2026-12-23/collection-guard/combined.md) · `inspect --compare-all` reads each ledger once
to compare variants and bound assertions. Two archived NextDish pairs
took 46–49% less CLI time with a 0.39–0.41 MiB increase in median
peak working set.

[S8-303](../audits/2026-12-23/collection-guard/variant-comparison.md) · A single read saved 46.98% and 48.29%
of input preparation time for two reports on two NextDish pairs.
All 1,063 observations per run matched. Measure memory and worker
ordering before adopting this prototype.

[S8-302](../audits/2026-12-23/collection-guard/variant-comparison.md) · `inspect --compare-variants` identified two
replaced variants despite nine more passing tests. After the fix,
all 3,532 baseline identities remained. Use the separate assertion
comparison to find changes within a test.

[S8-301](../audits/2026-12-23/playwright-diagnostics/channels.md) · All 12 guest browsers closed their output streams
before exit. All six managers closed them afterwards. Both streams
closed together in the 294 ms tail. The previous 15-second delay
remains unattributed.

[S8-300](../audits/2026-12-23/playwright-diagnostics/worker.md) · Pytest browser reuse now starts the built-in
worker without a service context. Ten process pairs saved 15.88%
through first-page setup and 4.92% for the three-test command.
CORE-443 startup took 11.12% less time. Total command time rose
6.47% including a 15-second delay between child exit and close.

[S8-299](../audits/2026-12-23/playwright-diagnostics/shutdown.md) · One of 499 browser closes exceeded one second.
Six CORE-443 runs preserved the three intended failures and left no
processes in the driver jobs. Omitting the worker's service page cut
time to the first test page by 17.09% and the three-case cycle by
6.83% in a local experiment. Check recording and restart before adoption.

[S8-298](../audits/2026-12-23/playwright-diagnostics/deadlines.md) · Testence reports successful checks that consumed
at least 90% of the timeout. CORE-443 had 202–414 ms left in three
runs. Investigate Chromium shutdown after a 15.18 s outlier in
one of 12 runs.

[S8-297](../audits/2026-12-23/playwright-diagnostics/preparation.md) · Two concurrent reviewed GET requests cut time
to prepare 24 plans by 34.12% over four pairs. With S8-295 in a
separate pair the full cycle took 341.169 → 296.143 s (−13.20%).
All 1,063 results matched. Measure remaining time on successful
waits approaching their deadline next.

[S8-296](../audits/2026-12-23/playwright-diagnostics/presence.md) · CORE-443 spent 99.22% of four waits before the
manager received the participant update. Dropped updates, late display
and a missing second name failed the intended UI assertion. Measure
preparation of all 24 plans with two independent requests next.

[S8-295](../audits/2026-12-23/playwright-diagnostics/module-replay.md) · Two pairs of 24 NextDish tests took 12.96% less time
including frontend builds, with paired services and a separate build
without CSS minification. All 1,063 results matched, including 22
violations. Database setup and plan preparation were outside the timer.
Measure the wait for participant updates in CORE-443 next.

[S8-294](../audits/2026-12-23/playwright-diagnostics/paired-services.md) · Added opt-in `testence.services.paired_services`.
Overlapping two independent API lifetimes cut fixture costs by 37.13%
and replay time by 21.28% on two NextDish scenarios. All 72 outcomes
matched. Next compare both optimizations on the 24-test module.

[S8-293](../audits/2026-12-23/playwright-diagnostics/bundle-replay.md) · Sharing one local build across three
servers reduced two paired replays of CORE-460 and CORE-444 from
83.70 to 73.57 s (12.10%). All 72 outcomes matched. Both controls
detected their defects in each mode. Next isolate API setup costs
and verify the full banquet module.

[S8-292](../audits/2026-12-23/playwright-diagnostics/late-preview.md) · The RU build cut first-visit time through the
NextDish banquet button checks by 49.56%. A pre-click wait on that
build added 10.06%. Next verify current-run build handoff to both
private servers, client routing and shared-edit outcomes.

[S8-291](../audits/2026-12-23/playwright-diagnostics/late-field.md) · On the first visit to NextDish banquets,
waiting for attachment saved 6.34% through two button checks. Median
click time grew on repeat visits. Compare the private Vite server with
a production build using the default click first.

[S8-290](../audits/2026-12-23/collection-guard/proof-binding.md) · Both assurance checks detected all 480 incorrect
pytest proof bindings, up from 192 without a plan and 288 with a plan.
For 1,000 successful results the additional work cost 5–11 ms in projection
and 2–3 ms in plan review. Measure late menu links and repeated checks
of one attempt across several plans next.

[S8-289](../audits/2026-12-23/collection-guard/one-review.md) · Combining address lookups reduced median review
time by 26.15% when a new plan rejected 1,000 outcomes after two local
failures. Results for unchanged plans varied. Next, verify that pytest
proof IDs belong to the recorded run, case, variant and attempt.

[S8-288](../audits/2026-12-23/collection-guard/label-speed.md) · Reviewing 1,000 outcomes against a plan with two
missing checks took 78 ms at the median, down from 104 ms. A different
plan required a second lookup, adding 12.6 ms per pair at the median.
Collect both sets of requests before looking up addresses.
A [Playwright trial](../audits/2026-12-23/playwright-diagnostics/late-link.md)
saved 23% through the visible result for late links. Measure actual link
arrival before considering a change to menu navigation.

[S8-287](../audits/2026-12-23/collection-guard/locations.md) · Quality errors now point to the exact terminal
event when sanitized names collide. Both bogus checks among 48 results
were located. With two missing observations among 1,000 copies the extra
work took 34–53 ms. Reduce the cost of checking address uniqueness next.

[S8-286](../audits/2026-12-23/collection-guard/each.md) · Detected all 48 missing worker copies under xdist
each and all 12 missing variants under load. The assurance gate rejected
both bogus UI checks despite 48 pytest passes. Locate each failure in
the report even when every sanitized label is identical.

[S8-285](../audits/2026-12-23/collection-guard/parallel.md) · Reconciliation detected 48 of 48 mutations of
a four-worker Chromium run and accepted all 24 shard orders. Exported
failures follow the next matching final attempt. The faster report
build for 3,343 tests did not reproduce in the second series.
Check missing executions per worker under xdist each next.

[S8-284](../audits/2026-12-23/collection-guard/masked.md) · The 3,343 tests produced 3,314 distinct names.
A serial audit combining project, case, variant and node ID caught all
36 substitutions and 17 swaps. Check retries and independent worker
order next.

[S8-283](../audits/2026-12-23/collection-guard/sessions.md) · Rotating a secret per test, evidence recording took
12.84% less time than S8-282 and 19.26% less than 66a0a54. All 12 pairs
improved in both comparisons. Check identities behind identical masked
labels in the full regression next.

[S8-282](../audits/2026-12-23/collection-guard/reporting.md) · Finishing collection of 166 NextDish cases took
48.44% less time without the inventory and 50.63% less with it.
The entire collection process took 18.08% and 14.65% less time
respectively. Measure repeated encoding when sessions change next.

[S8-281](../audits/2026-12-23/collection-guard/nextdish.md) · Collecting 166 NextDish cases from 97 plans took
2.96% less time without the inventory and 3.20% less with it enabled.
A hidden width substitution and three missing variants were caught.
Profile the collection report next.

[S8-280](../audits/2026-12-23/collection-guard/errors.md) · Keep the original error for malformed metadata
and missing plans. Abort before setup when a worker fails to collect.
The regression retained every previous outcome, with 3,315 passes
and four existing skips.

[S8-279](../audits/2026-12-23/collection-guard/speed.md) · Collection of 1,000 variants of one plan took
5.53% less time without the inventory and 13.78% less with it enabled
across 16 pairs each. Measure workloads with fewer repeats next.

[S8-278](../audits/2026-12-23/collection-guard/README.md) · Pytest can compare selected variants with a reviewed
inventory before setup. Four workers rejected three defective 1,000-case
collections, including a different mapping under identical pytest IDs on one
worker. All 12 variants detected a broken button in Chromium.

[S8-277](../audits/2026-12-23/variant-inventory/collect.md) · A collect-only prototype read and compared
1,000 bindings in 5.84 ms median. All eight faulty sets were detected.
Check shared claims, partial runs and worker collection before integration.

[S8-276](../audits/2026-12-23/variant-inventory/README.md) · Twelve evaluations across six Chromium runs
confirmed that a pinned inventory catches both deletion and replacement.
Next compare 1,000 planned variants with collection before starting
the browser. Keep the final evidence check.

[S8-275](../audits/2026-12-23/attempt-integrity/README.md) · The reviewed plan rejected all 27 Save mutations.
Two recorded variants exposed 49 further mismatches, including nine
report edits. A variant absent from both the summary and the ledger
still needs an independent expected inventory.

[S8-274](../audits/2026-12-23/playwright-diagnostics/README.md) · Refreshing one of 1,000 rows was 11.59% faster
across 24 Chromium pairs. The separate scoped field experiment saved
7.75%. Recheck the smaller table where scoped p95 rose from 473.59 ms
to 477.87 ms. These measurements overlap.

[S8-273](../audits/2026-12-23/ui-client/actions.md) · An isolated
prototype caught 470 affected bindings across 255 injected writes
before result checks. All 109 focused tests passed. Review 29 findings
in CORE-282 and CORE-283 involving negative API tests and one session
boundary in CORE-322 before adopting this policy.

[S8-272](../audits/2026-12-23/ui-client/README.md) · Detected all 260
test client write or unknown-method events inside checks in CORE-134
and CORE-342. All 156 read controls preserved their verdicts. Next,
protect the actions before the check, including overlapping intervals
and failed results.

[S8-271](../audits/2026-12-23/secondary-waits/README.md) · Two NextDish
runs each showed a gap of 101 out of 2,170 clicks and fills. On a
seven-case Chromium reproduction, timing now counts all 108 actions
instead of seven. Recheck a fresh local NextDish run.

[S8-270](../audits/2026-12-23/readiness-redirects/README.md) · Readiness
rejects undeclared redirects even on a round trip. With `"redirects": []`
four probes stopped before a delayed login page in 18.8 instead of 291.5 ms
with an artificial 60 ms delay per page. Next, check the content of direct
200 responses.

[S8-269](../audits/2026-12-23/readiness-guards/opener.md) · With a healthy
local service the separate connection limit added 5.60–19.75 ms per
26 probes in paired runs. Reusing the opener in a prototype reduced
setup time but the two-worker result reversed sign. Keep the default.

[S8-268](../audits/2026-12-23/readiness-guards/definitions.md) · Reviewed
definitions rejected 416 substitutions under unchanged check IDs.
The extra median cost across 97 plans was 5.125 ms. Use
`plan validate PLAN --check-bindings . --draft-readiness --json`
to generate a draft offline. Review it before changing a plan.

[S8-267](../audits/2026-12-23/readiness-guards/README.md) · Integrated
the lab's opt-in local TCP limit and JSON comparisons. Without a local
listener, 26 sequential attempts took 6.93 s versus 53.27 s. Connected
requests kept the regular response timeout. Every HTTP definition is now
checked before the first probe.

[S8-266](../audits/2026-12-23/readiness-bindings/mapping.md) · A reviewed
minimum set of readiness check IDs blocked all 714 missing or substituted
dependencies in copies of the NextDish mappings. All 429 valid inputs
were accepted. Test a changed check definition under an unchanged ID next.

[S8-265](../audits/2026-12-23/table/README.md) · Experimental
[`expect_table`](ui-quality.md#check-the-contents-of-an-html-table) checks
all rows in one sample against the reviewed plan. A 25-row synthetic
comparison took 2.49 ms versus 337.70 ms across separate cell calls.
In CORE-336 the existing custom code was faster. Both caught wrong progress.
Next, measure duplicate timeout costs without skipping any observations.

[S8-264](../audits/2026-12-23/select/schema.md) · The evidence schema
now accepts all 264 typed step events in CORE-336, including 48 previously
rejected selection events. All 48 malformed variants were rejected.

[S8-263](../audits/2026-12-23/academy-launch/README.md) · Three filtering
stages in CORE-336 caught all 171 action substitutions. The three table
reads took 8.5–9.2 ms in total. Evaluate a built-in single-sample row
comparison that preserves action bindings, old rows and duplicate counts.

[S8-262](../audits/2026-12-23/readiness-bindings/README.md) · Strict
preparation now blocks empty prerequisite lists. Offline validation found
a missing CORE-336 mapping in 350 ms. Full preparation took 53.4 s with
the local stand down. Measure the live path separately and keep the full
readiness gate.

[S8-261](../audits/2026-12-23/failed-actions/README.md) · Review actions
even when the bound UI result fails. The report caught 36 of 36 substitutions
in CORE-342, up from 27. All 126 messages across 164 scenarios stayed intact.
Next, measure repeated filtering and check whether we can prove exactly one
row appeared without copying the entire table.

[S8-260](../audits/2026-12-23/academy/README.md) · Checking two menu
headings together cut one failing NextDish case from 21.76 s to 11.24 s.
In the Academy, order analysis caught all 36 substitutions. The standard
report added diagnostics for 27. Expose a missing action alongside a failed
result, preserving both the existing failure and the original verdict.

[S8-259](../audits/2026-12-23/select/collision.md) · Rejected a wrong
value returned by Playwright when an earlier option had the same label.
One change event had already fired. There is no retry or extra read.
In run 476 only one pair of adjacent slow failed UI checks qualified for
review. Measure the direct menu link with both headings present together.

[S8-258](../audits/2026-12-23/select/README.md) · Require the native
selection mode and both action events within the reviewed attempt. Nine
missing choices and 243 substitutions were detected across three runs
of CORE-359. The 26 existing outcomes per run were preserved. Next,
check ambiguous value and label matches in the Playwright adapter and
cover the three date clicks without hardcoding tomorrow's date.

[S8-257](../audits/2026-12-23/loyalty-devices/README.md) · CORE-301 and
322 retained all 92 previous outcomes. Action rules detected 64 of 84
omissions, up from 35. A local check across four browsers caught the
remaining 20. Support reusable form sequences and login evidence in
Testence while retaining detection of all 180 misattributed UI results.

[S8-256](../audits/2026-12-23/action-sensitivity/README.md) · Refusing
one dispatch at a time in run 476 changed passing action rules for 774
of 2,170 clicks and fills. Median audit time fell from 677 to 57 ms
across six pairs. Extra boundaries caught 17 more omissions on
copies of CORE-301 and 322. Verify separate devices, dynamic calendar
dates and time selection for repeated submissions.

[S8-255](../audits/2026-12-23/source-path/README.md) · Avoid resolving
the working directory twice for direct children with unchanged names.
Replaying 3,167 NextDish references saved 250 ms. Recording 1,000
comparisons took 20–23% less time across two runs. Chromium results
varied. Two faster alternatives produced incorrect source references.

[S8-254](../audits/2026-12-23/source-cost/README.md) · Replaying 3,167
source paths from run 476 saved 393 ms without caching and 804 ms with
per-attempt reuse. Check directory changes, links and access failures
on the uncached path first. Runtime path handling is unchanged.

[S8-252–253](../audits/2026-12-23/collect/README.md) · Opt-in
`verify(..., collect=True)` in a soft group cut median time for 1,000
recorded comparisons by 22.4% on success and 21.0% on mismatches versus
a check step per comparison. Nested action failures now stop explicit
check steps. A ledger and source review found 47 call sites including
helpers. Next, separate prerequisites in training scenarios and measure
plan preparation when a local service is unavailable.

[S8-250–251](../audits/2026-12-23/headings/README.md) · Opt-in checks
for simultaneous document headings saved about 10 s in each of two
diagnostic pairs with both headings missing. Delayed rendering sometimes
took longer. CORE-117 still checks headings sequentially and now records
all three outcomes even on HTTP 404. Review 20 comparisons across 11
soft blocks for lost observations after the first mismatch.

[S8-248–249](../audits/2026-12-23/serial-review/README.md) · On run 476,
one command reviewed UI evidence and form submissions in 1.103 s versus
2.374 s for separate processes across seven paired samples. All report
fields matched. The manifest, line sequence and attempt checks rejected
four mutations. Next, evaluate the two role-based waits in CORE-117.

[S8-246–247](../audits/2026-12-23/reader/README.md) · The reader now
checks the same bytes it parses. On the 25,117 events from NextDish run
476, median read time fell 10.49%, time through model construction fell
7.06% and peak traced Python allocations fell 17.73%. All 164 outcomes
matched. Next, preserve file order and manifest checks in serial reviews
while removing redundant work. Browser duration remains unmeasured here.

[S8-243–245](../audits/2026-12-23/login/README.md) · Run 476 accounted
for all 63 typed form submissions and retained 3,167 outcomes. The
correlator rejected 319 mutations. Checking the sources of 43 of 59
expectation differences took 72.91% less time across six paired samples
by median. Next, bind the remaining 16 values to earlier evidence
and account for the second owner's native sign-in in CORE-266.

[S8-240–242](../audits/2026-12-23/list/README.md) · Checking a list in
one sample reduced CORE-463 from 108.94 to 28.94 seconds. The two
164-case local runs differed by 7.06% in pytest time. All 3,165 previous
outcomes matched, with two additional row counts. Timing now separates
condition results within successful reads. [S8-106](../audits/2026-12-23/serial/README.md)
puts a 12.262 s ceiling on moving 240 s of work from the next login
window into CORE-266 for run 470. In 472–474 the two APIs took 15.49–16.24 s
to start and stop per isolated run. Next, check login attribution for
CORE-289 and 301 and measure resource lifetimes inside fixtures.

[S8-237–239](../audits/2026-12-23/serial/README.md) · The local serial
run reached 3,165 of 3,165 checks after scheduling around real rate
limits and checking a QR decoder before replay. Of 1,179 newly reached
checks, 36 failed. Keep the 59 changed runtime expectations visible.
Next, measure simultaneous list checks against total elapsed time,
including any additional wait for login capacity. [S8-238](../audits/2026-12-23/serial/groups.md)
classifies grouped failures from live exceptions for JUnit and Allure.

[S8-235](../audits/2026-12-23/together/ownership.md) · Reviewed rules
can now bind an observation and each action to a prior browser context.
The checker caught 16 of 16 swaps. Across four fresh processes per
revision, the median time to load and validate 95 existing plans fell
from 53.19 to 49.85 ms. Next, expose structured reasons for a missing
or mismatched context without including raw device IDs.

[S8-232–234](../audits/2026-12-23/together/actors.md) · Bind each action
to a participant and the start of the current operation. On copied logs
the prototype caught 16 context swaps that escaped UI policy checks.
Next, generalize fixture readiness and native form validation from CORE-008.

[S8-231](../audits/2026-12-23/together/context.md) · Explicit context IDs
exposed swapped clicks on separate devices. All 18 mutations were rejected.
Measure time to the next start under real sign-in limits before estimating
the end-to-end benefit of advancing browser timers.

[S8-227](../audits/2026-12-23/together/clock.md) records clock dispatch
and gate ownership across devices. [S8-228–229](../audits/2026-12-23/together/builder.md)
covers the public field-value schema and early validation of grouped
CSS. All nine timing and gate mutations were detected. In S8-230 the
NextDish harness accounted for six sign-ins across contexts and rejected
six incomplete logs. Next measure total time including rate limit waits
and test row order changes between reads.

[S8-226](../audits/2026-12-23/together/queue.md) · With a single lost
WebSocket message, real and accelerated browser time yielded the same
35 outcomes, including the redirect defect. One queue test took 7.34 s
instead of 78.02 s. Next record clock operations and dropped messages
by context, and measure batches including login limits.

[S8-224](../audits/2026-12-23/together/nextdish.md) · Real CORE-340
separates a wrong status from a settings redirect.
[S8-225](../audits/2026-12-23/together/remount.md) reduced median step
latency on short synthetic remounts by 17.2%. Next bind absence to a
ready screen and measure polling cost on slow pages.

[S8-223](../audits/2026-12-23/together/README.md) · Experimental row checks
retain separate results. With tracing, median latency on a ready row fell
from 33.42 to 11.29 ms. Next verify a NextDish status change end to end,
then reduce detection lag on remount under load.

[S8-222](../audits/2026-12-23/loyalty/row.md) · P0 for S8-119.
On an already-ready row, one simultaneous selector improved the median
from 7.32 to 2.93 ms across 400 pairs and caught split-frame success.
Next preserve per-property proof IDs, challenge one field and classify
replacement delays under load.

[S8-221](../audits/2026-12-23/loyalty/limits.md) · Confirmed guest-only
422s across four roles. A separate injected failure preserved ND-063.
Next distinguish pending requests and unlabeled 404s without a fixed wait.

[S8-220](../audits/2026-12-23/loyalty/signals.md) · Two contexts, one
route. Ten pairs kept the guest's 422 and 401 separate. Snapshot and
serialization took a median 0.0644 ms. Next test four roles and measure
simultaneous row checks for S8-119.

[S8-219](../audits/2026-12-23/loyalty/privacy.md) · Ten dependency swaps
now fail in the loyalty suite. Next preserve the role and step of network
errors from sibling sessions before teardown.

[S8-218](../audits/2026-12-23/loyalty/scope.md) · Across five pairs,
median wall time for 89 plans fell from 60.58 to 7.20 s with one worker.
Keep full preparation by default. Next challenge a valid probe bound to
the wrong scenario and continue S8-119.

[S8-217](../audits/2026-12-23/loyalty/reward.md) · Measure a shared wait
for row and action state on CORE-299. Preserve hidden button and duplicate
reward detection while reducing browser calls.

[S8-214–216](../audits/2026-12-23/loyalty/spend.md) · Bind each action
and result to a role. Challenge identical elements in different sessions.
Separate reader failure from malformed input. Measured aggregate savings
in NextDish were 82.78% for CSV reads and 20.03% for overlapping HTTPS
startup and form preparation. These are stage timings only. HTTP checks
outside plan mappings still used 49.44 of 53.08 s for 88 plans.

[S8-213](../audits/2026-12-23/loyalty/scanner.md) · HTTP checks outside
each plan's mappings took 55.01 of 59.03 s in a second inventory.
Classify shared dependencies first. Trial concurrent HTTPS and browser
startup for CORE-296 with fresh reads and an explicit stream leak control.

[S8-210–212](../audits/2026-12-23/loyalty/README.md) · Classify shared
dependencies first. HTTP checks outside the current plan's mappings used
44.76 of 48.09 s across 86 plans. Keep the full inventory. Prove control
activation and a new failure on a red baseline. Guarded QR capture and
decoding saved 23.83% on static fixtures. Keep the ordinary capture path
pending animation, mask and node replacement trials.

[S8-207–209](../audits/2026-12-22/learner-live/access.md) · Two orders of
four cases saved 9.1% and 16.6% of pytest time with 211 matching results.
Measure wall time including sign-in limits. Exercise transient forbidden
links, lost observations on group exit and stale results on return to
another attempt before moving the harness changes into Testence.

[S8-204–206](../audits/2026-12-22/learner-live/returns.md) raises the
priority of S8-119. Ten waits cost 100 of 129–130 s across two incorrect
returns in one case. Next test an explicit group with simultaneous results,
bound row counts and a separate outcome per check. The synthetic Playwright
probe reduced median time by 72.66–79.35%. The NextDish three-run diagnostic
reduced review time by 67.23–69.36%. Preserve action windows, failed
prerequisites and UI substitution checks during any transfer to Testence.

[S8-200–203](../audits/2026-12-22/learner-live/README.md) measured 4.1–5.1%
less pytest time for a three-case live RU batch in two orders. All 206
results matched including 24 failures. Next include successful tests,
role-specific login costs and preparation time. Keep all 520 receipt
mutations detectable and reject incomplete controls.

[S8-195–199](../audits/2026-12-21/learner-cycle/knowledge.md) found that two
separate waits can miss titles that never appear together. A scoped
Playwright wait caught that defect and cut the reversed pair from
1020 to 515 ms on a synthetic page. Next measure p95 on real screens,
retain per-row diagnostics and verify each action boundary before adoption.

The [implementation queue](../ru/nextdish-backlog.md) prioritizes
fixture lifetime, fresh reads and authoring repeated UI rules.
[S8-157](../audits/2026-12-21/banquet-cycle/keyboard.md) verified
Enter at three widths. Both Playwright dispatch methods need a
recipient check when focus moves to another field.

The [NextDish field notes](../ru/nextdish-observations.md) track S8-99
through S8-194 with control cases and acceptance checks.
[S8-188–194](../audits/2026-12-21/learner-cycle/practice.md) saved 7.47%
on ten local trials by compiling Vue once for two isolated roles. An upload
prototype detected 45 omissions and metadata changes. Next test canceled
selections and reuse across other role pairs.
[S8-184–187](../audits/2026-12-21/learner-cycle/assessment.md) exposed
a stale assessment result on program return. Remove each click in turn from
copied receipts to test generated bindings. Next check document and request
boundaries independently.
[S8-181–183](../audits/2026-12-21/learner-cycle/resume.md) exposed
an ordering-dependent course selection failure and saved 171 ms per local
menu visit. Bind repeated submissions to distinct clicks and browser requests.
[S8-179 and S8-180](../audits/2026-12-21/learner-cycle/README.md)
exercised eight SQL mutations and five UI faults. Schema reuse with rollback
cut local SQL rehearsal time by 67.8–69.8%. Check for unexpected cards and
actions even when the empty message and zero count both match.
[S8-177 and S8-178](../audits/2026-12-21/banquet-cycle/learner.md) cut
five local authoring trials by 52.4% with one Vue build per series.
Only the separate route check caught an omitted direct visit when the
dashboard stayed unchanged. Bind document navigation to its visible result.
[S8-175 and S8-176](../audits/2026-12-21/banquet-cycle/roster.md) reduced
six-list read time by 78.2% in two local series. An authoring prototype
reproduced 41 assertions and 41 UI rules for seven visits.
[S8-174](../audits/2026-12-21/banquet-cycle/back.md) found four missing
scenario prerequisites. The NextDish registry checks mappings before I/O
to the stand.
[S8-172 and S8-173](../audits/2026-12-21/banquet-cycle/back.md) reduced
local venue and link read time by 54.26%. Strengthened plans caught all
206 simulated click and fill refusals across four synthetic journeys.
[S8-171](../audits/2026-12-21/banquet-cycle/dense.md) reduced SVG
measurement time by 36.47% across two local series. The probe caught
seven injected faults at each width.
[S8-170](../audits/2026-12-21/banquet-cycle/listeners.md) isolates listeners
and cut local writer time with streamed Allure files by 10.37% in aggregate.
[S8-169](../audits/2026-12-21/banquet-cycle/isolation.md) caught both
transient dialog faults missed at the final count.
[S8-167 and S8-168](../audits/2026-12-21/banquet-cycle/rehearsal.md)
use the live test's UI actions for local authoring. Resetting the Testence
session cut time by 23.21% across two widths with synthetic responses.
Keep this diagnostic separate from replay assurance.
[S8-165 and S8-166](../audits/2026-12-21/banquet-cycle/editor.md)
track proof of disappearance after an action and a 15.77% reduction in
synthetic editor probe time. All seven failures survived batching.
[S8-164](../audits/2026-12-21/banquet-cycle/json-output.md) fixed
redirected JSON on Windows. [S8-163](../audits/2026-12-21/banquet-cycle/gestures.md)
found an extra click after a touch and saved 3.98% over complete synthetic journeys.
[S8-162](../audits/2026-12-21/banquet-cycle/contexts.md) measured
32.01% less time across 48 synthetic editor trials with isolated contexts.
Live invitation boundaries still need verification.
[S8-161](../audits/2026-12-21/banquet-cycle/author.md) found eight
hidden alerts that passed Playwright visibility checks. Sharing a build
across two fresh browsers saved 15.30% in aggregate on a synthetic editor
probe. Live replay savings remain unknown.
[S8-155 and S8-156](../audits/2026-12-21/banquet-cycle/README.md)
measured 5.46% and 31.25% less pytest time on two banquet cases
with shared servers. Keep reuse opt-in. A disconnected worker left
access open. After containment a separate audit found all 22 fixtures
closed. Next test independent fixture tracking across abrupt exits.
[S8-154](../audits/2026-12-21/visibility-window/reader.md) saved
70.41% on six independent database reads by sharing an interpreter
within one fixture. Keep fresh connections and transactions. The reverse
pair in S8-155 saved 10.95% of pytest time.
[S8-153](../audits/2026-12-21/visibility-window/cycle.md) saved 11.28%
of pytest time on 25 cases and reached all 187 checks in each run.
Case p95 increased in the reverse pair. Keep preview opt-in.
[S8-152](../audits/2026-12-21/visibility-window/heading.md) saved
21.36% of pytest time across two pairs of local menu runs with a
fresh frontend build. Login waits erased the saving across the gates.
[S8-151](../audits/2026-12-21/visibility-window/dish.md) found
37.94% lower confirmation time after the dish count became visible.
Whole counter time changed by +0.21%. Keep the original poll windows.
[Four NextDish menu runs](../audits/2026-12-21/visibility-window/menu-text.md)
saved 7.93% on successful text calls. Total pytest time rose 1.81%.
[S8-150](../audits/2026-12-21/visibility-window/count.md) rejected
the counting alternative. It increased renderer CPU by 1.10% and
missed the latency target during redraw.
[S8-149](../audits/2026-12-21/visibility-window/strict.md) preserved
native duplicate diagnostics and saved 19.45% on ready bound text
assertions and 7.52% on mixed synthetic waits. Renderer CPU rose
9.01% for single-row updates delayed by at least 100 ms.
[S8-148](../audits/2026-12-21/visibility-window/collection.md) saved
8.46% across 360 synthetic collection waits in a prototype.
[S8-147](../audits/2026-12-21/visibility-window/unique.md) adds an
optional unique text check with a pinned plan rule. On 1000 synthetic
rows, three bound checks saved 9.23–13.46% with one traversal.
[S8-146](../audits/2026-12-21/visibility-window/rows.md) saved 48.50%
on an eight-step synthetic workflow with 1000 rows. Short lists showed
no consistent gain. A duplicate with conflicting text passed a text-only
check.
[S8-145](../audits/2026-12-21/visibility-window/early.md) charges
text locator and filter setup to the assertion deadline. Longer initial
probes helped expensive ready lookups but regressed delayed updates.
[S8-143](../audits/2026-12-21/visibility-window/cost.md) measured extra
CPU work on a 1000-row timeout. Slower polling missed a notification.
[S8-142](../audits/2026-12-21/visibility-window/nextdish.md) verified
55 checks in the two NextDish scenarios. The exact comparison flagged
15 report expectations involving fresh IDs and dates.
[S8-144](../audits/2026-12-21/visibility-window/services.md) checks
the local environment before launching the NextDish workers.
[S8-141](../audits/2026-12-21/visibility-window/long-waits.md) reduced
total time for 28 long synthetic waits by 3.90% and p95 detection lag
from 502 to 113 ms. The 8 s probe queried the selector 104 times
instead of 59.
[S8-140](../audits/2026-12-21/visibility-window/README.md) rejects
late visibility confirmations. Three polling changes failed to show
consistent gains, so the initial wait windows stay in place.
[S8-139](../audits/2026-12-21/nextdish-role/README.md) measured 85 role
clicks on NextDish. Fingerprints took 8.42% of those click intervals.
[S8-137](../audits/2026-12-20/assertion-comparison/README.md) adds
`inspect RUN --compare BASELINE`. It identified all 25 lost observations
despite the same 26 failures in two 134-case replays.
[S8-138](../audits/2026-12-20/ledger-prefix/README.md) cuts JSONL decoding
time by 30.61% and 30.31% in two paired series. Full comparison time
fell by 12.63% and 18.82%. Peak Python allocations during decoding fell
43.5%. All 32,812 events and the complete diagnostic remained identical.
These results measure offline analysis.
[S8-100 click timing](../audits/2026-12-20/click-phases/README.md)
rejects an extra role fingerprint before clicking. It raised median time
through the visible result from 58.17 to 68.21 ms on a local page.
The short pytest trace now identifies an earlier failed step when cleanup
also fails (S8-135). S8-136 covers the active edit dialog above a mobile
table menu and a touch control whose size is tracked separately.
Track time spent before pytest separately (S8-134). Running fresh readiness
checks during the last 18 seconds of a login wait could save 17.47 seconds
in the measured setup. Both complete replays covered the last 18 seconds
of the wait and neither received a 429.
Record which browser observed a form rejection and when (S8-132).
Check SVG positions before reload (S8-131) and the actual print output
(S8-133). Each of the three controls caught a defect missed by the final
database state. The local PDF check took 673 ms instead of 996 ms in
paired measurements on one document.
CORE-450 exposed a fully offscreen alert that passed a visibility check.
Track viewport position before scrolling (S8-129). Explicit check steps
in a [group of comparisons](testing-a-feature.md) restored five missing
measurements on a failing control ([S8-130 timing](../audits/2026-12-20/soft-comparisons/README.md)).
S8-128 calls for measuring how long a failed UI wait continues after a
rejected login. Eight 429 responses matched steps totalling 80.162 s.
Response timestamps are still missing. [Batch plan review S8-127](../audits/2026-12-20/ui-plan-batch/README.md)
saved 111 ms per local report and preserved all 78 findings.
S8-126 calls for structured plan mismatch diagnostics. Separate review
found six text mismatches across seven passing banquet tests. The corrected
plans preserved all 289 observed comparisons.
[S8-118](../audits/2026-12-20/invitations/README.md) now masks the first
URL fragment parameter. Dynamic delivery has a local prototype.
Track separate browser identities and wait times through closure (S8-121).
All 1,623 required checks were reached in 130 local scenarios. Investigate
[independent work during real link expiry](../audits/2026-12-20/expiry-window/README.md) (S8-106), [783 clicks](../audits/2026-12-20/nextdish-clicks/README.md)
and concurrent waits (S8-119). The local comparison found 59 changed
expectations and two changed outcomes across 1,510 shared checks (S8-120).
[S8-122](../audits/2026-12-20/email-boundary/README.md) fixes email masking
next to non-ASCII labels. The S8-123 control caught a temporary rollback
after concurrent edits. [S8-124 and S8-125](../audits/2026-12-20/visibility-and-preflight/README.md)
have local NextDish prototypes. Test isolation across tabs and ambiguous
bindings before adopting visibility and literal checks in Testence.
[S8-99 and S8-105](../audits/2026-12-20/bound-values/README.md) cover
exact form values and isolation of UI observations across variants.
[S8-109](../audits/2026-12-20/phase-time/implementation.md) measures
attempt and failure capture time separately. Sharing server processes
with isolated data and sessions saved 32.49 s and 32.10 s on two paired
banquet runs. The [opt-in fixture profile](../audits/2026-12-20/fixture-time/README.md)
measured one shared activation in each case order (S8-112). A local
NextDish review now counts UI checks across plans (S8-113). Check manual
attempt identity (S8-110), help authors locate a labelled select (S8-111),
relate console events to an expected request failure (S8-114) and account
for unreached checks after the first violation (S8-115).
The local review located all six stops. Nine additional observations
exposed five more violations. Investigate independent `verify` mismatches
inside soft blocks (S8-116) and keep user print events separate from PDF
generation in [S8-117](../audits/2026-12-20/printing/README.md).
Other work covers mandatory product waits, secondary
sessions and tying browser downloads to their triggering action.

## Measured work after 0.1.0

1. **Replay speed.** [S8-73/74](../audits/2026-12-19/outcome-scopes/README.md)
   measured median paired total savings of 1.82% for mixed selectors and
   3.10% in frames on a four-worker invoice workload. Retain reproducible
   small gains. [S8-76](../audits/2026-12-19/diagnostic-sources/README.md#s8-76-development-server-versus-local-preview)
   measured a 23.42% lower median on one isolated guest flow with a built
   frontend. Classify shared errors and compare complete bound outcomes
   including build cost before selecting a replay server.
   [S8-77](../audits/2026-12-19/serial-readiness/README.md) reduced median
   preparation from 16.09 to 4.55 s for 16 plans. Keep the 192 checks fresh.
   [S8-79](../audits/2026-12-19/menu-readiness/README.md) measured 5668 ms
   of HTTP work and 9 ms of plan parsing in 23 preparations. Separate
   request setup from response latency. [The connection reuse trial](../audits/2026-12-19/assertion-costs/README.md)
   opened 80 connections for 96 requests through Vite. Its median was
   5.25% higher. Direct catalog requests also showed no clear advantage.
   Keep the transport and original application origin.
   [S8-82](../audits/2026-12-19/responsive-menu/README.md) removed 18 redundant
   scrolls from one local dialog scenario. Median paired savings were 3.51%
   in the test body and 1.13% for its process. Much of the wait moved to
   visibility checks. Evaluate authoring hints with an offscreen control.
   [S8-83](../audits/2026-12-19/theme-reads/README.md) measured 120 separate
   style reads against 24 grouped reads on the same screens. Time spent
   reading fell from 318 to 78 ms. A stale price color failed exactly one
   check. Keep actions and fresh server observations separate.
   [S8-85/86](../audits/2026-12-19/screenshot-density/README.md) rejected
   a faster PNG path. Six of 36 triplets differed and matched images used
   54% more space. Configure pixel density on context creation. The QR
   dish dialog schedules a one-second delay. Keep its wait.
   [S8-87](../audits/2026-12-19/badge-frame/README.md) measured 36 pairs
   with an extra frame wait. The final assertion looked 210 ms faster
   while navigation through confirmation slowed by a paired median of
   4.97 ms. Keep the original assertion path.
   [S8-88](../audits/2026-12-19/menu-delivery/README.md) measured a
   236 ms earlier catalog request and 258 ms earlier readiness in the
   built frontend, paired medians on fresh opens. Both servers reported
   errors. Compare complete bound outcomes and build cost before switching.
   [S8-89](../audits/2026-12-19/descendant-reads/README.md) measured
   10.58% median paired savings over 36 blocks of 16 bound assertions
   using simple CSS descendants. On a mixed dashboard, four fresh
   diagnostic reads took 16.86% less time by paired median. All 192
   fingerprint pairs matched. Only 253 of 2,618 menu snapshots had
   the additional selector shape. Profile role-heavy screens next.
   [S8-90 and S8-91](../audits/2026-12-20/team-fixtures/README.md)
   measured median paired reductions of 65.40% in isolated team fixture
   time and 33.45% in a block of 26 readiness probes. A venue list 500
   and a lost primary position were detected independently. Keep the
   one-process fixture in the client.
   [S8-92](../audits/2026-12-20/readiness-window/README.md) measured
   31.98% median paired savings in four pairs of 46 complete preparations.
   All non-timing fields and 1,054 bound outcomes matched. The single
   full replay took 20.13 s longer. Keep HTTP overlap opt-in.
   [S8-93 to S8-96](../audits/2026-12-20/dashboard-observation/README.md)
   measured 38.79% median paired savings opening the bundled dashboard,
   including the owner and venue checks. In a separate read-only scenario
   26 redundant visibility steps took 291.5 ms. Both a missing control and
   an enabled control still failed their bound state assertion.
   Moving five local logins earlier left zero seconds on the login
   counters at completion versus 271 s observed after the baseline.
   All 1,151 outcomes matched. Keep scheduling opt-in.
   [S8-97 and S8-98](../audits/2026-12-20/loaded-fingerprints/README.md)
   now discard detached diagnostic snapshots. For 16 checks using
   exact CSS attributes, median paired time fell 12.95% across 36 pairs.
   One process had a worse p95. Measure active login and scoped buttons
   separately. Require parity for duplicate parents and open shadow roots.
   S8-99 should bind form value assertions directly to the plan. Exercise
   stale values after reload, hidden fields and numeric zero before
   replacing the two separate observations used by NextDish CORE-268.
2. **Missed defects.** Keep stale results, simultaneous outcomes and lost
   writes as negative controls. A 1,225 px overflow failed the bound mobile
   layout assertion while three ordinary layouts passed. A late stale dish
   failed the menu check after the fresh catalog read passed. In the reverse
   control, a second tab overwrote the price. Both display checks passed
   and only the independent read detected the lost update. A same-size
   image substitution passed visibility and failed the pixel comparison.
   An extra image download left all 43 UI checks green. Compare changed
   assertions on already failing scenarios separately from negative proof.
   [S8-84](../audits/2026-12-19/chat-evidence/README.md) detected changed
   outgoing chat text even though the UI echo passed. Eleven new preflight
   tests cover misleading UI labels, binding mistakes and grouped errors.
   Check for false positives in another corpus before promoting the rule.
3. **Diagnosis and authoring.** [S8-75](../audits/2026-12-19/diagnostic-sources/README.md)
   exposes invisible separators and the comparison source.
   [S8-78](../audits/2026-12-19/wait-outcomes/README.md) splits engine cost by
   operation outcome. On the local menu the first text check took a median
   550 ms and the same check after rendering took 12 ms.
   [S8-80](../audits/2026-12-19/assertion-costs/README.md) measured a
   3.30–4.06 ms difference between the adapter and bound Actions medians.
   Fingerprints took 2.71–2.97 ms and three emissions took 1.03–1.18 ms
   per check on the probe. [S8-81](../audits/2026-12-19/css-fingerprints/README.md)
   saved a median paired 6.90% over 36 blocks of 16 CSS assertions with
   fresh snapshots. Only 317 of 1531 recorded menu snapshots matched the
   selector shape. Measure mixed scopes and writer overhead separately.
   Preserve every binding, strictness check, rendered text check and deadline.

This roadmap builds Testence as **agent-native UI verification**: a coding agent is the
primary operator, while deterministic execution, inspectable artifacts and owner-defined
policy remain the trust boundary. AI should reduce authoring and triage cost without
turning every CI action into a slow, non-deterministic model call.

The immediate execution order is governed by three launch artifacts:
[Launch Thesis](launch-thesis.md) → [DemoSpec](demo-spec.md) →
[Launch Benchmark Protocol](benchmark/launch-protocol.md). Until their gates pass, a P0
feature moves ahead only when it closes the Trustworthy Proof Loop, strengthens
correctness/security, or makes the public proof more reproducible.

## P0 — safe public alpha foundation (2–4 weeks)

Status on 28 September 2026: shipped with `0.1.0a1` and the launch hardening that
followed ([changelog](CHANGELOG.md)), including a narrow MCP server ([MCP](mcp.md)). The active launch plan is
[stage 4](../stages/04-public-launch/README.md) (Russian).

### Evidence security

- Introduce one redaction pipeline for URLs, query values, cookies, authorization fields,
  form data, JSON bodies, console messages and exported artifacts.
- Default-deny body capture by content type and size; make full payload capture explicit.
- Add secret canaries and golden tests proving they never appear in ledgers, packs, HTML,
  Allure or CTRF output.
- Make cached browser sessions opt-in, permission-restricted, expiring and clearly marked
  as sensitive. Document deletion and CI behaviour.
- Add `SECURITY.md` and a threat model for evidence, CDP endpoints and retained browsers.

### Reproducible release

- Make pytest, Ruff and mypy green; pin an explicit lint rule set.
- Add CI for Windows/Linux and supported Python versions, plus editable-install and wheel
  smoke tests.
- Add build metadata, project URLs, `py.typed`, changelog/release automation and package
  installation verification in a clean environment.
- Add `CONTRIBUTING.md`, a code of conduct and a public API/schema compatibility policy.
- Add `testence doctor` for Python, browser/CDP, profile, TLS and writable-artifact checks.

### Minimum agent product

- **Implemented:** versioned PlanSpec/verdict schemas and claim IDs that survive through
  pytest binding, ledger events, failure packs and the HTML report.
- Ship one portable Agent Skills package covering plan, author, triage and repair; keep
  client-specific instructions as thin adapters.
- **Implemented locally:** conflict-safe `testence agent install/verify`, a file manifest,
  project instructions, a synthetic seed test and no secret copying.
- **Implemented locally:** structured CLI operations for PlanSpec and verdict validation,
  scoped execution, pack lookup and managed verdict submission. The JSON contracts
  become the future MCP foundation.
- Define repository-owned permission policy for approved targets, seed mutations,
  evidence access and source-changing proposals.
- Prove the complete golden path in at least one coding agent: request → reviewed plan →
  generated deterministic test → live proof → evidence-backed verdict.

### Honest benchmark

- Make the synthetic SUT/corpus one-command reproducible in CI.
- Record browser, OS, hardware, corpus revision, repetitions and confidence intervals.
- Publish false-green, false-red and right-reason results beside latency; never extrapolate
  the current 200× per-step experiment into a suite-level claim.

**Gate for `0.1.0a1`:** sanitized tree, redaction tests, green quality gates, clean wheel
install, public benchmark command and one agent-operated end-to-end local example. The
agent may use the CLI directly; an MCP server is not required for this gate.

## P1 — make the agent loop portable and complete (4–8 weeks)

### Multi-client agent experience

- Validate the same portable skills in Codex/ChatGPT, Claude Code and OpenCode; publish
  thin setup adapters only where their discovery conventions differ.
- Add an optional MCP server over the stable CLI/application contracts. Keep tools
  narrow and task-oriented; do not expose every internal helper.
- Complete planner → plan review → controlled discovery → generator → live
  selector/assertion verification → deterministic test code.
- Preserve traceability from requirement and plan through generated test and ledger.
- Let a user pause after any phase, inspect its artifacts and resume with another
  compatible agent.

### Agent triage

- Group related failures, separate product failures from environment/setup failures, and
  expose uncertainty plus `blocked_on` evidence.
- Keep the runner provider-neutral: model adapters belong in an optional analysis package
  or agent tooling, not in the execution core.

### Reviewed healing

- Turn fingerprints and candidate scoring into a complete proposal UX: explanation,
  confidence, evidence, source diff, targeted rerun and accept/reject.
- Track accepted/rejected proposals and measure precision/recall on drift plus defect
  controls.
- Never silently rewrite a test during CI.

**Gate for `0.2`:** the same project and artifacts complete the golden path through
Codex/ChatGPT, Claude Code and OpenCode, including a structured failure verdict and
reviewable locator patch.

## P2 — earn the UI-testing moat (8–12 weeks)

- First-class Chromium, Firefox and WebKit projects, viewports and device profiles.
- Visual assertions/diffs and accessibility checks with evidence-pack integration.
- Trace/timeline UI connecting action intent, locator resolution, DOM/ARIA state, network,
  console, screenshot and API oracle.
- Robust iframes, shadow DOM, popups, tabs, dialogs, uploads/downloads and websocket flows.
- Multi-user and multi-session scenarios with isolated seed data.
- Auth extensions for storage state, OIDC/MFA hooks and email/SMS test adapters.
- Flake history, quarantine with expiry/ownership, repeat policies and failure clustering.

**Gate for `0.3`:** the public corpus covers these UI primitives and at least two real
open-source applications run in the cross-browser CI matrix.

## P3 — ecosystem and scale

- Stable plugin contracts for engines, auth, seed adapters, exporters, evidence filters and
  triage providers.
- Sharding, remote browser providers, Docker image and reusable CI workflows.
- Change-aware test selection and coverage mapping from product surface to specs/tests.
- Historical analytics for flakes, failure families and evidence quality.
- Migration guides from Playwright/pytest and optional adapters for Stagehand or Midscene
  during discovery, while deterministic code remains the promoted artifact.
- Independently reproducible benchmark comparisons and two or more external design
  partners using Testence on real applications.

**Gate for `1.0`:** stable public API and evidence schema, documented migrations, security
review, cross-browser support, external adopters and no critical known correctness or
privacy gaps.

## What not to build yet

- A proprietary browser/device cloud.
- A general-purpose API testing platform; API calls should serve UI seeding and independent
  oracles first.
- Silent self-healing.
- A mandatory hosted dashboard or mandatory model provider.
- Natural-language actions in the default CI path.
