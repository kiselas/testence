# S8-222 · Simultaneous row checks for S8-119

23 December 2026, Testence e21a60d, Windows, Python 3.13.11, Chromium
headless, Playwright 1.62.0, single worker. [Local experiment](row.py).
No application endpoint is used. This is a feasibility study inspired by
the reward row in CORE-299 and CORE-322. It has no production binding.

## What breaks

The script first reads one row, the status «Доступна» and the button
caption. At this time the action is disabled. A browser frame changes
the status to «Погашена» and enables the button. The following enabled
assertion passes. The scripted sequence succeeds although no valid frame
ever existed. A combined observation rejects the final state. A separate
control alternates incompatible states on every animation frame during
the entire wait. The simultaneous check rejects that too.

One Playwright selector query resolves the row and its children together.
The strict variant checks uniqueness before filtering, including hidden
duplicates. It uses Testence rendered text and Playwright's visible and
enabled role filters, with the button scoped to the same row. The scanner
returns a detached result, never a page mutation. No previous DOM nodes
survive a query. Six local labels describe row, status node, button node,
status text, caption and enabled state. The benchmark checks a conjunction
only. Individual ledger assertions and action bindings are still required
before this could be used as evidence in a plan.

## Timing

Run each command five times sequentially in a fresh process, from the
worktree root. Start a fresh browser for each invocation.

```powershell
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1'
$z='outputs/s8155-20261221'
$env:TEMP="$PWD/$z/tmp"
$env:TMP=$env:TEMP
$file='docs/audits/2026-12-23/loyalty/row.py'
1..5 | ForEach-Object { uv run --no-sync python $file --strict }
1..5 | ForEach-Object { uv run --no-sync python $file --strict --marker }
1..5 | ForEach-Object { uv run --no-sync python $file --strict --marker --compare }
```

Ten warmup pairs and 80 measured pairs in alternating order per process.
Times include building locators and performing the checks in the Python
client, without application traffic, startup or evidence writes. Each row
pools 400 pairs. p95 uses nearest rank. Price the already-ready path separately
from waiting for a change.

| Series | Reference → candidate | Median ms | p95 ms | Median reduction |
| --- | --- | ---: | ---: | ---: |
| c | Four Testence reads → strict native expectation | 7.481 → 3.118 | 12.481 → 4.850 | 58.32% |
| d | Four Testence reads → strict marker | 7.315 → 2.932 | 12.341 → 4.743 | 59.92% |
| e | Strict native expectation → strict marker | 3.151 → 2.979 | 4.597 → 4.307 | 5.45% |

In series e the median paired difference was 0.1513 ms. The marker was
faster by median in each of five processes. The marker uses one timed
get_attribute call on a selector that only yields a result for the full
set. The expectation uses one to_have_attribute call. Each can internally
sample many times. Four separate checks are the current engine API
baseline. These counts describe Python operations, not protocol messages.
Only if 1,000 tests each contain one such already-ready group, the series d
median difference would amount to about 4.38 seconds. Series e is contained
in the improvement and must not be added again. No full-suite speed claim.

All three final series each accepted 15 positive cases (ready, replaced
after six frames, replaced after a 100 ms timer) and rejected 100
negative cases, plus the deliberately split observation in every process.
Controls include the wrong label, stale status, empty row, neighboring
button, hidden and temporary duplicates, hidden text, transparent content,
disabled fieldset, aria-disabled, inaccessible button, and wrong accessible
name. In series d the 10 asynchronous waits took a median 105.48 ms.
An action that became ready around 100 ms could be observed up to 109.37 ms
later. The slowest negative returned in 246.18 ms for a 230 ms Playwright
timeout. The deadline rejects late success. Wall-clock return can be later.

## Negative results to retain

- The initial loop with an unbounded page animation-frame promise took
  503.97 and 510.56 ms on two negative cases budgeted at 230 ms. It can
  also stop short of the deadline. Keep this arm for diagnosis only.
- An attempt to return both a detached marker and a duplicate page element
  made Playwright's error formatter fail while generating selectors. The
  isolated guard now rejects a second raw match before returning a result.
- The initial native probe expected a differently formatted timeout and
  then rejected a legitimate empty set of flags in the expanded fixture.
  The marker avoids parsing timeout text. The experimental expectation
  arm depends on Playwright error formatting.
- A preliminary strict process failed replacement at 505.27 ms on a
  500 ms budget. There was no frame trace, so the cause is unresolved.
  The final series adds frame timestamps and a separate timer control.
  Both variants retain the original deadline. Do not retry a failed action.
- One worker and one fixture do not establish parity for arbitrary targets,
  frame transitions, tracing, shadow DOM, different Playwright versions or
  loaded hosts. The script registers test-only selectors via the engine's
  private driver. Do not expose that handle to authors.

Receipts in outputs/s8155-20261221: row222.log, native222.log,
native222b.log, strict222.log, strict222b.log, row222-strict-1.log,
row222-strict-b1.log, then row222-strict-c1.log through c5, row222-marker-d1.log
through d5 and row222-pair-e1.log through e5. Fixture modes and wall times
precede the raw timing arrays. The probe has no secrets or user data.

Next prove one stable claim and assertion ID per bound property through
PlanSpec, evidence review and control deltas. Reject duplicated or missing
properties, a wrong action, a successful earlier frame and a changed owner.
For negative diagnostics, return structured unsatisfied IDs from a single
observation. Keep one shared deadline across all steps. Measure CPU load and
tracing independently before proposing a default. Re-run the strict marker
command above first.
