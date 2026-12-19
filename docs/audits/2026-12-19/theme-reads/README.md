# S8-83 · Fewer Playwright reads on a themed storefront

Local engineering measurement on 2026-12-19, Testence `f2452d3`,
Python 3.13.11, Windows 11 build 26300, Playwright 1.62.0, headless
Chromium 151.0.7922.34. Application `04f436f9`, local tests `3957b76a`.
The application suite is outside Testence. No change to Testence runtime,
global wait settings, CI, acceptance criteria or release.

## What was measured

In `public-menu.ru.core-142` the owner selects each of six themes through
the settings form for an isolated venue. Each save has a visible label
and two fresh reads, one as owner and one without the owner session.
An additional tab in the same browser context opens the guest menu.
At 1440 × 900 and 390 × 844 the test checks the actual CSS of the menu
and a dish dialog against pinned values. Cleanup restores the initial
theme through the UI and checks the owner and public records again.

Measure multiple properties of the **same settled state** in a single
synchronous `ex.read_js` call. Return a keyed object and compare it with
an independently authored expectation. Keep the positive UI bindings,
element counts, actions and fresh API checks outside this group. A missing,
extra or invisible dish changes the result. Never batch across a user
action or use a computed style as proof of persistence. A CSS font family
does not establish which glyphs the browser drew.

The explicit local plugin `stand/bench_theme.py` times the complete
`Actions.read_js` calls including step evidence with perf_counter_ns.
A reads one section at a time. B requests all sections in one call.
Each pair runs in the same browser state and both results must match
exactly before the bound comparison. Within each set of four screens
the first reader is A, B, B, A respectively. Both page types have six
pairs in each order. No cached data, changed timeout or interaction retry.

| Observation | Pairs | Calls A / B | Median A / B, ms | Sum A / B, ms | Saved |
|---|---:|---:|---:|---:|---:|
| Menu | 12 | 84 / 12 | 17.803 / 3.629 | 226.091 / 44.783 | 80.19% |
| Dialog | 12 | 36 / 12 | 7.266 / 2.596 | 91.827 / 32.862 | 64.21% |
| Both | 24 | 120 / 24 | — | 317.918 / 77.645 | 75.58% |

B was faster in 24 pairs in `nd058-058`. The difference of 240.273 ms
covers the instrumented reads in one scenario. The pilot ran both paths
and finished in 13.00 s. No end-to-end speedup or fleet projection follows.
The probe received type annotations and an argument guard after measurement.

## False green control

Run `nd058-056` passed 31 UI, 24 custom and 14 API assertions in 12.45 s
of pytest time. Control `nd058-057` changed just the middle price to
white on the 390 px Cosmic Lounge menu. The rendered sequence changed
from three occurrences of `bf5af2` to `bf5af2, ffffff, bf5af2`.
Only `public-menu.ru.core-142.palette_cosmic_lounge_390` failed. All 69
observations were emitted. The same venue returned to its original state.
The comparator requires matching tests, plans, policies and complete
observations. Its output is diagnostic. It grants no assurance by itself.

The local suite now shares a comparison context between its image and
theme scenarios. It accumulates only `OracleFailed` from bound custom
comparisons after Testence emits their evidence. A failed UI check,
action, transport or unsupported operation stops the test. A nonempty
collection raises an exception group on exit.

## Reproduction and follow-up

Use the isolated stand and environment described in the application's
`tests_e2e/testence/README.md`. In that directory, with a fresh ID for
each replay and enough login capacity, run in separate shells

```powershell
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$env:TESTENCE_DEBUG_PORT='0'
$env:ND058_RUN_ID='nd058-056'
uv run --no-project --python $tv testence run --project . --run-id nd058-056 -- test_venue_theme.py --testence-headless --testence-browser-reuse --basetemp=.local/tmp/nd058-056 -q --tb=short --durations=4
$env:ND058_RUN_ID='nd058-057'
uv run --no-project --python $tv testence run --project . --run-id nd058-057 --control stale-price-color -- test_venue_theme.py --testence-headless --testence-browser-reuse --basetemp=.local/tmp/nd058-057 -q --tb=short --durations=4
uv run --no-project --python $tv python stand/compare.py runs/nd058-056 runs/nd058-057 --control-delta stale-price-color
$env:PYTHONPATH="$PWD"
$env:ND058_RUN_ID='nd058-058'
uv run --no-project --python $tv testence run --project . --run-id nd058-058 -- -p stand.bench_theme test_venue_theme.py --testence-headless --testence-browser-reuse --basetemp=.local/tmp/nd058-058 -q --tb=short --durations=4
```

Local evidence in `runs/nd058-056/run.jsonl`, corresponding 057 and 058
directories, `.local/nd058-056-delta.json` and `.local/nd058-058-theme.json`.
Raw evidence stays outside Git.

Next, measure the rate of unsupported proof keywords found before replay.
A local chat plan initially tried to bind `expect_value` and `expect_hidden`.
The source check rejected the first call before Chromium started. Any new
binding must preserve redaction, absence semantics and the distinction
between a visible result and a server observation. Exercise stale inputs,
a missing page, a mismatched ID and an unavailable engine before adoption.
