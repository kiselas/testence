# S8-82 · Redundant scrolling and image selection

Local engineering experiment, 2026-12-19. Testence `b06d934`, Python 3.13.11,
Playwright 1.62.0, Windows 11 build 26300, headless Chromium 151.0.7922.34.
The separate menu checkout used application `04f436f9`, tests `1f565313`,
comparison `51d4b0ce` and final tests with probe `ade8da13`. Only the
application's local test suite and documentation changed. No runtime change
to Testence, hosted acceptance, CI run or release.

## What failed

The guest scenario `public-menu.ru.core-355` opens two layouts in 390 px
windows at DPR 1 and 2, then at 1440 px and DPR 1. A separate 430 px
window checks the selection boundary. A synthetic menu names six WebP
files served over real local HTTP. The UI test records requests, decodes
the chosen image, reads a color sample and compares the effective width
with the layout. No production data. The background image worker and the
standalone age placeholder component remain outside this test.

At 430 px and DPR 1 a 380 px dialog image triggered a 1200 px download
after a 400 px card download. The dialog sizing hint included the gutters.
The same discrepancy at 390 and 1440 appeared across 18 checks, including
legacy sources that do not use responsive selection. The remaining three
failures concerned the selected file and requests at 430 px. All 43 UI
bindings passed, alongside 34 of 55 custom bindings. This is a failing
product scenario with several observations of one problem.

An explicit control loaded another 1200 px image for the 88 px thumbnail.
Comparing `nd058-052` and `nd058-051` with matching plan, test and policy
digests isolated two additional failures, `m1_thumb_v2_card_requests`
and `m1_thumb_v2_modal_requests`. All 98 bindings were present. The same
check rejected pilot `nd058-050` because its source digest differed.
A failing baseline cannot establish negative proof. Preserve this distinction
in future diagnostics and keep the existing assurance gate.

## Measurement

Omit only the request to scroll an already displayed dialog into view.
Keep all scrolls to the dish cards, target visibility checks, settling,
decoding, viewport intersections and network observations. The local
`stand/bench_photos.py` creates two isolated copies, uses ABBA twice,
then runs the control once in each copy. Every invocation uses a fresh
process and an isolated browser. All ten exited 1 with the expected product
violations. No retries. The probe checks the observed values and bindings
within each group, excluding only transient animation state outside the
expectations.

| Pair | Original call ms | Candidate call ms | Original process ms | Candidate process ms |
|---|---:|---:|---:|---:|
| 1 | 11588.1 | 11600.2 | 14970.1 | 15007.8 |
| 2 | 11929.9 | 11350.2 | 15506.4 | 15296.0 |
| 3 | 11593.7 | 11187.7 | 15253.6 | 15115.4 |
| 4 | 11784.8 | 11369.1 | 15231.1 | 14691.2 |

The candidate won three pairs. Median paired savings were 3.51% for
pytest call and 1.13% for the run process. Scrolls dropped from 38 to 20
and their median total from 3191.0 to 2356.2 ms. Median visibility wait
rose from 646.7 to 1150.6 ms and settling rose from 1116.9 to 1245.6 ms.
Removing a wait can transfer its cost to the next operation. These timings
are diagnostic only. Both variants were red and the operation counts changed.
The experiment provides no speed estimate for other suites.

The 97-case run on the original code took 326.564 s with 83 verified,
14 violated, zero integrity errors, 34 failed assertions and nine unreached.
The candidate was then adopted for this one test. Targeted runs
`nd058-053` and `nd058-054` preserved all 98 outcomes and observations
against their respective references. All 46 harness checks passed. The
full 97-case run has not been repeated on the candidate.

## Reproduction and follow-up

Use the isolated local menu stand, pinned application revision and
`tests_e2e/testence` directory. The local suite README contains the
stand creation, seeding and original replay commands. In its own PowerShell
process with the stand variables and runner path set, use fresh run IDs
for any new replay. From the suite directory run

```powershell
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$env:TESTENCE_DEBUG_PORT='0'
$env:TEMP=(Resolve-Path .local/tmp).Path
$env:TMP=$env:TEMP
uv run --no-project --python $tv python stand/bench_photos.py
uv run --no-project --python $tv python stand/compare.py runs/nd058-053 runs/nd058-054 --control-delta oversized-photo
```

Local evidence in `.local/bench-photos-052.log`,
`.local/photo-bench-b26c43747ffd4de8981f4e60c0533c2d/`,
`.local/nd058-053-delta.json` and `runs/nd058-05{1,2,3,4}/run.jsonl`.
Next test an authoring hint for scrolling visible dialogs. Require a fully
visible target, unchanged lazy loading and a negative offscreen control.
Measure total process time and adjacent waits. Do not automatically
remove scrolling. For comparisons on red baselines, reject mismatched
variants and changed or missing evidence before listing new failures.
