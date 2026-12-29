# NextDish · repeated actions, serial review and missing screens

22 December 2026. Testence a03ee797, NextDish application 04f436f9, frontend
tree da400a5d, tests 6b6a5c3b on codex/nextdish-testence-local.
Windows, Chromium headless, local synthetic RU instances, real browser
forms and fresh PostgreSQL reads. No hosted receipts, release or CI.
See the exact plan IDs, expected deltas, numbers, timings and commands in
tests_e2e/testence/{LEARNER,BANQUETS}.md in the NextDish checkout. All times
below are local measurements. The case totals count one ordinary replay per
scenario, excluding control, recovery, rehearsal and superseded attempts.

## S8-204 · Identity and action windows

CORE-289 exercises an employee asking an unsupported question, two
incorrect votes on one earlier answer and an owner inspecting aggregate
knowledge gaps. Only the earlier answer is seeded. The new response is a
refusal without citations and persisted without model usage. A separate
manager-facing list of review tasks remains unverified. The aggregate
and one open task with the correct source were observed. External provider
behavior remains out of scope for this synthetic case.

Two logins and two votes have identical targets within each pair.
In [advice.py](advice.py), dropping each action or changing its method
to verify must invalidate exactly the planned group. Changing each UI
proof to API or marking it failed must be rejected by the separate
NextDish binding check. Across 292, 294, 302 and 304 all 64 action mutations
and 128 UI proof mutations were rejected. Durations for 48 in-memory changes
were 9.32, 12.43, 10.90 and 9.67 ms respectively. The live disclosure
controls 293 and 303 changed only privacy. Earlier attempt 287 stopped
on a SQL-driver import, 288 predated the request-count check. The new
plan digest is sha256:1f8a81618f167c789501b0c3633f9a132ed45324627d221438f132ee9cf81ab1.

CORE-460 extended S8-200 to a pair of freshly created templates. Four
expectations varied across 298, 299 and 301, so that comparison is rejected.
No 300 ledger exists across the interruption. The new projection compares
template and dish IDs to their own ordered receipts, maintaining cardinality,
identity, numeric type, option labels and the exact DOM value. Missing and
repeated IDs, a different dish, booleans, leading zeroes, reordered rows
and a stale inactive template must fail. No PlanSpec expectation changed.

## S8-205 · Exact serial comparison in one process

NextDish stand.review_cycle runs two comparisons and all three UI reviews
with one plan load. It keeps file-order checks separate from Testence's
reconciled projection since sorting first could hide a late observation.
It requires three different run identities, an exact control declaration
and a single expected new failure. Recovery must match test digest,
expectations, observed outcomes, scope and UI report. Only known missing
prerequisites tied to an already failed assertion may be reported alongside
that failure. Unknown categories, incomplete observations and altered
prerequisites fail the comparison. A red baseline still returns 1 and
reports its violations. Inspect remains independent.

[cycle.py](cycle.py) starts fresh Python processes in AB, BA, BA, AB order
on each of three immutable synthetic triples. The four separate commands
are compare --control-delta, compare --expectations and review_ui on the
two ordinary runs. The combined command also checks the controlled UI.
Require exactly equal decoded JSON for all four common sections in every
pair, with the original exit statuses including the red selection baseline.

| First ID | Case | Four CLI processes, median ms | Combined, median ms | Reduction |
| --- | --- | ---: | ---: | ---: |
| 302 | CORE-289 | 672.11 | 205.94 | 69.36% |
| 289 | CORE-458 | 643.18 | 205.57 | 68.04% |
| 295 | CORE-459 | 718.48 | 235.48 | 67.23% |

All twelve pairs preserved the four common report sections. These are
post-run costs only. Four pairs per case do not establish p95 or a full
suite gain. Across the ten final triples (first IDs 281, 284, 289, 295,
302, 305, 308, 314, 317 and 320) all 433 assertions were reached. Eight
ordinary cases verified, two violated. Both CORE-458 roles triggered a
foreign click after selecting a table. CORE-463 failed both return paths.
No integrity issues were reported. Each control added exactly one failure
and each recovery restored the original outcomes, including the violations.

## S8-206 · Independent results when a return route fails

CORE-463 reached only 8 of 38 assertions in 311–313. The UI returned to
the dashboard after a direct editor visit. The current scenario records
all original checks and the failed route before using a different menu
item to prepare printing. No failed action is repeated. Both links fail to
open the requested list even though the correct establishment is saved.
The initial reference and recovery have ten failed assertions in 39 plus
two unbound failed row counts. The policy also rejects again because
work.sum was unsuccessful. This remains a separate failed prerequisite
in the diagnostic, with both IDs validated against the plan. Control 318
adds only paper.selection. The original paper.route stays failed throughout.

[delays.py](delays.py) counts only contiguous failed leaf checks between
the click and native route sampling. It checks all four text IDs and the
specific count step per return. It rejects a changed order or a different
UI total. Within 317 and 319 the ten waits took 100.156 of 128.67 s and
100.134 of 130.30 s respectively. No parent duration
is added.

[listing.py](listing.py) isolates this shape on synthetic HTML with
Playwright locators, one main document, four exact texts and one row
count. Every predicate requires a unique match. A hidden duplicate cannot
be ignored. One combined body filter waits for simultaneous satisfaction,
then diagnostic reads after timeout can only describe failure. Each
sequential predicate and the combined predicate use the same 300 ms limit.
This probe does not emit Testence proof. It must not be used to approve a
live check, reduce a timeout or join independent actions.

| Synthetic screen | Sequential median / p95, ms | Combined median / p95, ms | Median reduction |
| --- | ---: | ---: | ---: |
| Healthy | 21.875 / 25.21 | 5.98 / 7.41 | 72.66% |
| Dashboard instead of list | 1552.41 / 1562.51 | 320.59 / 325.03 | 79.35% |

Ten pairs per fixed screen with alternating first arm. The nearest-rank
p95 is the maximum at this sample size. Both arms classified the delayed
success, wrong amount, hidden state, hidden duplicate link, extra row and
absent list as specified. In the split case the heading vanished before
the correct total appeared. Sequential checks accepted it, simultaneous
checks rejected it. The post-timeout snapshot only identified the final
missing heading. A production design must retain the individual check
outcomes and actual engine provenance, including the row count, without
claiming a passing result from a later read. Next run the same controls
with a real Testence group and with a route change between observations.
The experiment is restricted to this locator shape and uses a shorter
synthetic timeout. It does not measure a speedup of the live suite.

## Reproduction

Run from the isolated NextDish checkout's tests_e2e/testence directory.
Replay setup and stand commands are recorded in the two NextDish documents.
The scripts below read only synthetic local evidence. Use fresh run IDs
and update the benchmark fixture numbers together if reproducing elsewhere.

```powershell
$fw='D:/Projects/testence-s873'
$tv="$fw/.venv/Scripts/python.exe"
$a="$fw/docs/audits/2026-12-21/learner-cycle"
$audit="$fw/docs/audits/2026-12-22/learner-live"
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONPATH="$pwd;$a/../banquet-cycle"
uv run --no-project --python $tv python "$audit/advice.py" 292 294 302 304
$env:PYTHONPATH="$pwd"
uv run --no-project --python $tv python "$audit/delays.py" 317 319
uv run --no-project --python $tv python "$audit/cycle.py"
uv run --no-project --python $tv python "$audit/listing.py"
```

Local files under Testence outputs/s8155-20261221 include advice206.log,
delays206.log, cycle206.log, listing206.log, cycle-N.json for the initial
IDs, harness-206.log and collect206.log. Raw run.jsonl, replay logs, service
and inspection files remain in the isolated checkout. No core library
changes. Next repeat the real return check after the product fix and
keep the stale establishment control. The separate approval question on
the manager queue and the full RU and INTL suites remain open.

Harness from tests_e2e/testence in the isolated checkout, with TEMP and
TMP in the existing local scratch directory. The dedicated kitchen SQL
audit is separate. All 1430 harness checks passed in 10.95 s, 153 tests
collected in 7.71 s. The last browser run was nd058-322, 32/32 passed
in 23.03 s. All final banquet markers showed empty residual lists.
Seven new learner workspaces and their users were retired. All three
owned containers exited with code zero, all nine local ports released.

```powershell
uv run --no-project --python $tv python registry.py
$checks=@(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py'|Sort-Object Name|ForEach-Object {"stand/"+$_.Name})
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-206 --tb=short
$q=(Get-Location).Path
. ./stand/local.ps1
Set-Location $q
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
uv run --no-project --python $tv python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-206
```
