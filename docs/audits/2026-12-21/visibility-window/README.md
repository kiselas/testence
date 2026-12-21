# S8-140 · Time from a layout change to a visibility verdict

[NextDish S8-139](../nextdish-role/README.md) recorded 115 successful visible
and 62 successful hidden checks, 26.09 and 29.05 s in two runs. Those
intervals include application work. This experiment separates two clocks
on a synthetic page. No NextDish case was replayed in this experiment.

Base `066086baa1c6d0926f7cc83d38385b14059bbe24`, Windows 11 build 26300,
CPython 3.13.11, Playwright 1.62.0, local headless Chromium. One process
at a time, fresh browser per invocation. Local artifacts stay under
`outputs/s8140-20261221`. No release or CI execution.

## Correctness first

The original `expect_visible` accepted a successful driver response
delivered 1 ms late in three deterministic cases. A 250 ms budget, a
split 1000 ms wait and a traced 1000 ms wait all failed the negative
control in `red.log`. All three exact-boundary controls passed.

Start a monotonic deadline before resolving the target. Deduct lookup
time and round the remaining driver timeout up to a whole millisecond.
An exhausted positive budget never becomes Playwright's unlimited zero.
Check the original deadline again after a match. A late reply fails the
assertion with a chained timeout and one failed wait record. A duplicate
match or closed page remains a driver error, even after a probe timeout.
This bounds the verdict. It cannot interrupt a driver that is already
blocked. Only failed read probes that time out can continue within the
budget. No user action is repeated.

## What was measured

[probe.py](probe.py) alternates two schedules for the same public
`expect_visible` and `expect_hidden` calls under a 2200 ms deadline.
Compare the original windows with the candidate using the same verdict
code within each pair. The baseline isolates the original schedule.
The first two exploratory series predate the final lookup deduction.
The local Playwright driver (`lib/coreBundle.js`,
`retryWithProgressAndBackoff`) trims its backoff sequence against a
fifth of the timeout. A 245 ms call keeps the 20 ms interval where a
250 ms call allows 50 ms. This is version-specific. Do not rely on it
for correctness. The probe uses public strict locator reads.

| Schedule | Initial windows in ms | Then |
| --- | --- | --- |
| Original | 100, 100, 100, six × 250 | remaining time |
| A, B | 100, three × 245, four × 250 | remaining time |
| C, D, G, H | 100, 200, 245, five × 250 | remaining time |
| I–L | three × 100, 245, five × 250 | remaining time |

Per arm, each run covers 18 ready, 27 short and 81 late samples on a
CSS selector. Three blocks each exercise appearance, hiding and removal.
A–D use fixed delays. G–L vary delays across blocks with one seeded
draw per interval of 80 ms from 300 to 1019 ms and three earlier draws.
G/H and K/L use seed 8140, I/J use a second seed 8141.
The second process of each pair reverses the order. The unit of comparison
is a pair with the same mode, block and requested delay.

Measure host elapsed time around the public check. Separately record
the renderer timestamp immediately after checking the new layout.
Bracket the renderer clock three times before and after each pair with
host monotonic reads, allow 1 ms for clock resolution and use the midpoint
of the intersection. The shared offset cancels in paired lag differences.
This measures response after a DOM layout change, not compositor paint.
Independently verify presence and visibility after every response.
Use 18 further pairs on a counting selector to estimate browser queries.
Keep these timings separate. Query counts are a proxy for work, not CPU.

Every run checks strictness with two matches, a 150 ms visible state
starting at 390 ms followed by disappearance, a renderer blocked for
900 ms under a 600 ms budget and native tracing without split probes.
A transient observation does not establish persistence. The first
setup attempt (`series1.log`) failed during warmup because the custom
selector was registered as a factory instead of an object. Discard it.
The first narrow suite (`target.log`) had one failure in 75 tests.
A check still expected ten calls for a 1975 ms arrival. Pin every
window, the remaining budget, arrival time and single verdict.

## Results

Lag in ms uses median and nearest-rank p95 for late CSS checks. Paired
gain is the median of baseline lag minus candidate lag. Saved time is
the difference of summed host intervals over the 81 late samples.
Calls count host wait requests. Queries come from the separate meter.

| Run | Lag median | Lag p95 | Paired gain | Faster / 81 | Saved ms | Calls | Queries | Max clock ± ms |
| --- | --- | --- | ---: | ---: | ---: | --- | --- | ---: |
| A | 22.01 → 18.91 | 48.20 → 51.18 | 0.96 | 48 | 462 | 378 → 286 | 319 → 384 | 2.53 |
| B | 21.03 → 18.05 | 49.39 → 50.25 | 6.55 | 53 | 603 | 379 → 285 | 318 → 382 | 2.09 |
| C | 21.24 → 18.96 | 48.30 → 49.98 | 10.77 | 50 | 430 | 378 → 306 | 314 → 349 | 2.42 |
| D | 21.64 → 18.34 | 40.64 → 42.01 | 13.70 | 52 | 629 | 378 → 306 | 319 → 350 | 2.14 |
| G | 18.89 → 20.43 | 53.41 → 54.33 | 0.20 | 41 | −112 | 398 → 327 | 318 → 349 | 2.50 |
| H | 19.35 → 21.62 | 51.37 → 52.79 | 1.59 | 44 | −44 | 401 → 331 | 316 → 351 | 2.31 |
| I | 21.52 → 18.79 | 52.19 → 36.82 | 12.16 | 59 | 799 | 402 → 403 | 318 → 363 | 2.06 |
| J | 27.49 → 19.34 | 51.47 → 50.05 | 14.37 | 60 | 605 | 402 → 405 | 314 → 361 | 2.09 |
| K | 18.14 → 20.39 | 52.11 → 54.26 | −0.04 | 40 | −218 | 397 → 404 | 318 → 361 | 2.07 |
| L | 20.63 → 21.89 | 51.47 → 64.89 | 0.40 | 45 | −79 | 400 → 403 | 318 → 362 | 1.97 |

A and B increased selector queries by about 20% without reducing p95.
C and D brought that increase down to about 10%. They improved summed
late times by 0.85% and 1.25%, yet both lost more than 200 ms across
the nine pairs at a 790 ms delay. On the first unseen delays, G and H
saved 169 and 233 ms below 550 ms in the late group but lost 281 and
277 ms from 550 ms onward. Fewer driver calls did not reliably save
time. Reject both schedules.

I and J isolated the fourth window. On new delays they saved 1.42%
and 1.07% in the late group. Against the difficult G/H delays, K and L
lost 0.39% and 0.14% with higher p95 and about 14% more queries. In
K/L the 300–549 ms group still saved 135 and 326 ms, but the 550–1019 ms
group lost 353 and 405 ms. Keep these small wins on record for future
work. No tested change gave a reliable overall benefit across distributions.
**Keep the original production schedule**, including trace, short budgets,
text, count and action outcomes. Only the verdict fix changes runtime behavior.
No extrapolation to a thousand tests or four workers.

## NextDish follow-up

[field.py](field.py) reads the existing sanitized nd058-214 ledger,
with one wait summary for each of 134 distinct proof identities.
Its 11 failed text waits took 110082.2 ms across seven scenarios.
The paired failures in CORE-147, CORE-148 and CORE-151 have intervening
clicks. They test different screens or states. CORE-117 s5 and s6 are
adjacent but each still requires its own bound result. Keep both deadlines.

The successful operations include 763 visibility checks (88977.1 ms),
1050 text checks (87281.7 ms), 1044 clicks (67428.7 ms), 216 navigations
(53727.0 ms) and 324 hidden checks (18504.6 ms). Of the 1050 text checks
only 155 appear in the per-case slow samples, accounting for 63473.5 ms.
The samples are truncated. Do not treat them as a representative distribution.
Three waits in CORE-266 (s23, s33, s42) took 3221.4–3230.8 ms each.
Two visibility waits in CORE-443 (s47, s50) took 8360.7 and 8369.8 ms.
Together those five reads took 26413.4 ms. This includes application
work and is not a forecast of savings.

S8-141 should target the final native call beyond the initial 1.8 s.
First vary actual readiness around 3 and 8 seconds with the original
10 s deadline. Compare median and p95 detection lag, driver requests
and renderer queries, keeping an unchanged near-deadline verdict.
Require strict duplicate handling, hidden text rejection, frame scope,
no action retry, missed-state controls, and an unchanged trace path.
Record slow failed waits separately. Reject a change that only shifts
the polling phase or shortens the verification window.

## Verification

80 focused tests passed in 18.86 s, including the 11 new deadline
cases and stricter coverage of the original 1975 ms observation.
The live assertion check rejected hidden text and duplicate matches
on both paths. Each row has 32 observations per path.

| Check | Engine p50 / p95 ms | Actions p50 / p95 ms |
| --- | --- | --- |
| Visible | 5.96 / 9.23 | 11.89 / 16.44 |
| Text | 7.56 / 9.14 | 13.42 / 16.83 |
| Delayed text | 40.32 / 42.11 | 44.21 / 47.45 |

The 20-iteration SPA diagnostic measured Actions fill at 11.21 / 15.05 ms
and the mutation response at 24.28 ms. These are local snapshots.

The full suite passed 2399 in 1175.98 s. Four tests were skipped on
Windows, two for unavailable link creation and two for process semantics.
One pytest warning came from the parameter ID safety fixture. The headless
examples passed 5 in 7.24 s with the opt-in failure demo skipped.
Ruff passed on 415 files with the follow-up probe present, mypy on
136 source files. All 14 documentation checks passed in 0.30 s.
Each candidate in the final replay tool passed the controls and 18
meter pairs separately. These smoke checks are outside the timing table.

## Reproduce

From the Testence worktree in PowerShell, use fresh names on each run.
The original experiments used the candidate in the engine and replayed
the old schedule in the probe. For reproduction the committed probe calls
the unchanged engine schedule as baseline and reconstructs candidates
with `--candidate`, sharing the final deadline fix across both arms.
The failed E run used the same command as G with output stem `e`.
It stopped before its reverse partner. A 200 ms driver timeout at the
second window of `expect_hidden` consumed the remaining host deadline
in block 1. Windows Kernel-Power recorded standby at 11:15:22 and 11:15:42
and returns at 11:15:42 and 11:19:38 local time. E ended at 11:15:44.
This is a confounder, not proof of cause. Retain the failure in `e.log`.
Exclude E from latency statistics. Log each probe start, elapsed time
and renderer clock on any further failed sample. Do not extend the budget.

```powershell
$z='D:/Projects/testence-s873/outputs/s8140-20261221'
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
# Before the fix, with only the boundary test added
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/red" tests/test_state_deadline.py -k visible_counts --tb=short *> "$z/red.log"
# Candidate
$probe='docs/audits/2026-12-21/visibility-window/probe.py'
uv run --no-sync python $probe "$z/a.json" --candidate wide *> "$z/a.log"
uv run --no-sync python $probe "$z/b.json" --reverse --candidate wide *> "$z/b.log"
uv run --no-sync python $probe "$z/c.json" --candidate merged *> "$z/c.log"
uv run --no-sync python $probe "$z/d.json" --candidate merged --reverse *> "$z/d.log"
uv run --no-sync python $probe "$z/g.json" --candidate merged --holdout *> "$z/g.log"
uv run --no-sync python $probe "$z/h.json" --candidate merged --reverse --holdout *> "$z/h.log"
uv run --no-sync python $probe "$z/i.json" --holdout --seed 8141 *> "$z/i.log"
uv run --no-sync python $probe "$z/j.json" --reverse --holdout --seed 8141 *> "$z/j.log"
uv run --no-sync python $probe "$z/k.json" --holdout *> "$z/k.log"
uv run --no-sync python $probe "$z/l.json" --reverse --holdout *> "$z/l.log"
foreach($candidate in 'wide','merged','single'){
    uv run --no-sync python $probe "$z/smoke-$candidate.json" --candidate $candidate --blocks 0 *> "$z/smoke-$candidate.log"
}
uv run --no-sync python docs/audits/2026-12-21/visibility-window/field.py D:/Projects/ai_rest_gid_nd058/tests_e2e/testence/runs/nd058-214 *> "$z/field.log"
Get-WinEvent -FilterHashtable @{LogName='System';ProviderName='Microsoft-Windows-Kernel-Power';ID=42,107,506,507;StartTime=[datetime]'2026-12-21T11:14:00';EndTime=[datetime]'2026-12-21T11:20:45'} -ErrorAction SilentlyContinue|Select-Object TimeCreated,Id,@{Name='standby';Expression={$_.Message -match 'standby|ожидания|ожидание'}}
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/green" tests/test_state_deadline.py tests/test_text_wait_budget.py tests/test_playwright_wait.py --tb=short *> "$z/green.log"
uv run --no-sync python bench/assertion_latency.py *> "$z/assertion.log"
uv run --no-sync python bench/spa_latency.py *> "$z/spa.log"
uv run --no-sync pytest -q -rs -p no:cacheprovider --basetemp="$z/pytest-all140" --tb=short *> "$z/all140.log"
uv run --no-sync pytest examples -q -rs --testence-headless -p no:cacheprovider --basetemp="$z/pytest-ex140" --tb=short *> "$z/ex140.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc140" --tb=short *> "$z/doc140.log"
```
