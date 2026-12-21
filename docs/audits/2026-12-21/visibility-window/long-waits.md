# S8-141 · Detect long-delayed text and visibility sooner

Follow-up to [S8-140](README.md#nextdish-follow-up) on Windows 11 build
26300, CPython 3.13.11, Playwright 1.62.0, local headless Chromium.
Testence base `4189239a3192329ccc03878bee7166bea034d353`. Each run is a
fresh process, with no concurrent test suite. Logs and raw samples stay
under ignored `outputs/s8140-20261221`.

## Decision

Keep the first 1.8 s of native wait windows intact. The remaining call
could previously back off to a 500 ms interval. If at least 2500 ms
remain, give Playwright up to three 2450 ms windows and then the rest
of the original budget. At this driver revision that keeps polling at
most 100 ms apart during these windows, excluding scheduling, selector
work and transport. This is a tuning observation, not a timing guarantee.

Apply this only to standalone appearance and the initial visible text
candidate. Keep rendered text verification, outcomes, tracing, hidden,
count and short waits unchanged. Catch only driver timeouts on read
probes, charging actual elapsed time against one deadline. No repeated
actions, new selectors, skipped observations or longer budgets.

## Evidence

[tail.py](tail.py) uses the [same clock brackets](README.md#what-was-measured)
as the short experiment. Eight paired delays near 3 s for text and six
near 8 s for visibility per process. The timeout is 10 s. Alternate
arms, then reverse order in the next process. Verify the final visible
layout and exact text independently. Two extra pairs use a counting
selector, excluded from these timings. Lag starts at the page layout
change. Saved time is the difference of summed host intervals.

A and B used the original engine with a temporary cap in the probe.
C and D measured the implementation with different delays and the
original schedule as control, disabling only the extra windows.
Use C and D for the implementation result. The final script reproduces
both sets of delays on the actual implementation.

| Run | Lag median ms | Lag p95 ms | Faster pairs | Saved ms | Saved % | Max clock ± ms |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| A | 284.42 → 44.62 | 500.21 → 102.53 | 12 / 14 | 3105.60 | 4.06 | 1.70 |
| B | 283.59 → 52.83 | 516.95 → 143.03 | 13 / 14 | 2996.67 | 3.91 | 1.55 |
| C | 261.22 → 51.57 | 486.07 → 113.25 | 11 / 14 | 2461.15 | 3.24 | 1.44 |
| D | 361.43 → 59.96 | 503.29 → 114.08 | 14 / 14 | 3502.44 | 4.54 | 1.46 |

Pool the raw C/D samples before computing quantiles. The p95 is the
nearest rank and the sample is small. Round only after summing.

| Checks | Pairs | Host time ms | Saved | Median lag ms | p95 lag ms |
| --- | ---: | --- | ---: | --- | --- |
| Text | 16 | 54110.84 → 50216.68 | 7.20% | 316.34 → 44.34 | 503.29 → 98.61 |
| Visible | 12 | 98889.35 → 96819.93 | 2.09% | 222.23 → 88.29 | 484.14 → 114.08 |
| Combined | 28 | 153000.19 → 147036.61 | 3.90% | 293.38 → 59.96 | 501.62 → 113.25 |

**Cost.** Driver reads rose from 156 to 168 per run. Text calls stayed
at 96. Visibility calls went from 60 to 72. At 8 s the separate meter
recorded 59 → 104 selector invocations in both C and D. The text meter
recorded 154 → 253 and 190 → 209. These very small samples cannot
estimate CPU cost or four-worker performance. Longer failed waits may
also do more work. Track this before extending the optimization.
The synthetic speedup cannot be applied to an entire NextDish run.

## Failure controls

Both schedules in all four runs preserved the delayed iframe result
in the presence of a ready parent decoy, rejected a late duplicate,
rejected hidden text inside a visible box and failed a 5150 ms arrival
under a 5000 ms deadline. Trace mode kept native calls.

[pulse.py](pulse.py) creates a real, short-lived message after 2750 ms
in baseline, candidate, candidate, baseline order. Independently record
layout at both edges and require disappearance in all arms. The baseline
missed both messages (232.8 and 235.7 ms). The engine detected both
(231.9 and 225.3 ms). This is one deliberately chosen phase. Polling
cannot guarantee observation of every transient or establish persistence.

Ten new schedule expectations failed on the previous implementation,
five controls passed. All 95 focused tests passed in 15.02 s after the
change, including the 9999 ms case, overhead, missing results, and
strict errors. The live assertion probe rejected hidden text and
duplicates, with Actions p50/p95 of 6.56/10.26 ms for visibility,
6.14/8.09 ms for text, and 40.48/42.30 ms for delayed text. The SPA
diagnostic returned 6.33/8.77 ms for Actions fill and 37.79 ms for
mutation response. These single-host snapshots do not measure speedup.

The full suite passed 2414 in 1023.75 s. Four Windows skips covered
link permissions and process semantics. The pytest parameter ID safety
fixture emitted its expected warning. Headless examples passed 5 in
7.66 s with the opt-in failure demo skipped. Ruff passed on 418 files
including the follow-up field review. Mypy passed on 136 source files
and 14 documentation checks passed in 0.24 s. The next verification
is a local replay of CORE-266 and CORE-443 against the 55 previously
verified assertions in nd058-214.

## Reproduction

Run from the Testence worktree in PowerShell using fresh output names.
The red check belongs before the engine change with the new tests present.

```powershell
$z='D:/Projects/testence-s873/outputs/s8140-20261221'
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/red141" tests/test_text_wait_budget.py -k long --tb=short *> "$z/red141.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/green141" tests/test_state_deadline.py tests/test_text_wait_budget.py tests/test_playwright_wait.py --tb=short *> "$z/green141.log"
$tail='docs/audits/2026-12-21/visibility-window/tail.py'
uv run --no-sync python $tail "$z/tail-a.json" *> "$z/tail-a.log"
uv run --no-sync python $tail "$z/tail-b.json" --reverse *> "$z/tail-b.log"
uv run --no-sync python $tail "$z/tail-c.json" --holdout *> "$z/tail-c.log"
uv run --no-sync python $tail "$z/tail-d.json" --reverse --holdout *> "$z/tail-d.log"
uv run --no-sync python docs/audits/2026-12-21/visibility-window/pulse.py *> "$z/pulse.log"
uv run --no-sync python bench/assertion_latency.py *> "$z/assertion141.log"
uv run --no-sync python bench/spa_latency.py *> "$z/spa141.log"
uv run --no-sync pytest -q -rs -p no:cacheprovider --basetemp="$z/pytest-all141" --tb=short *> "$z/all141.log"
uv run --no-sync pytest examples -q -rs --testence-headless -p no:cacheprovider --basetemp="$z/pytest-ex141" --tb=short *> "$z/ex141.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc141" --tb=short *> "$z/doc141.log"
```
