# S8-89 · Fresh diagnostics for a CSS descendant

## Motivation and scope

In the local ND-058 run `nd058-084` (NextDish tests 9d872044 on
application 04f436f9), 2,618 successful steps recorded fingerprints.
Of the associated target descriptions, 567 matched the existing simple
CSS shape. A further 253 matched a single class or ID ancestor followed
by one space and one simple compound. The most frequent were
`.breadcrumbs .current-context` (106) and `.user-info .user-email` (37).
These counts describe potential use before checking scope, trace and
driver guards. They do not predict end-to-end savings.

The existing Playwright 1.62.0 direct diagnostic read now accepts these
descendants. Its CSS evaluator searches the light tree first and visits
open roots in host order. Native CSS cannot see ancestors outside the
current shadow root. Carry a boolean across each boundary when the host
or one of its ancestors matched. Recompute that condition on every
snapshot. Keep the existing default locator for frames, indexed targets,
nested scopes, tracing, unsupported syntax and untested drivers.
All actions, waits, visible assertions and proof bindings are unchanged.
No snapshot is reused or retried by this optimization.

## Paired probe

Windows 11 build 26300, Python 3.13.11, pytest 9.1.1, base Testence
1356570, Playwright 1.62.0, bundled headless Chromium 151.0.7922.34.
The local paired probe runs without a network or model dependency.
Compare 16 bound rendered text assertions, fresh snapshots, event writes
and a store flush per sample. Alternate the modes in forward and reverse
order. Exclude one warm-up block from each process. For paired savings
take the median of (locator − direct) / locator on aligned samples.

| Process | Locator median ms | Direct median ms | Paired saving | Faster pairs |
|---|---:|---:|---:|---:|
| 1 | 129.709 | 119.317 | 8.87% | 8/12 |
| 2 | 121.404 | 117.465 | 10.03% | 8/12 |
| 3 | 121.922 | 104.763 | 11.03% | 12/12 |
| Combined | 125.239 | 113.929 | 10.58% | 28/36 |

All 16 assertion IDs from `rows.item-0` to `rows.item-15` and every
fresh fingerprint were checked per block. The aggregate difference was
467.353 ms for 576 pairs of checks. A stored baseline must refresh only
the changed locator. Duplicates and wrong text still failed. The first
trial of the benchmark reset all 16 selectors during that control.
It correctly stopped at the snapshot-count check. Exclude
`invalid-control.log`. The repaired fixture keeps the same selector
mode across all rows except the intentional replacement.

## Verification

Run from `D:/Projects/testence-s873` with a fresh output directory.
Local artifacts are under `outputs/s889-20261219`. The initial three
tests in `red.log` failed before implementation. They cover a class
and ID ancestor, elements outside the scope, two nested open roots,
absence and a changed host. Compare against freshly evaluated Playwright
results after each mutation. Tests also check the locator fallback.

```powershell
$z="$PWD/outputs/s889-20261219"
New-Item -ItemType Directory -Path "$z/tmp"
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py -k descendant_css --basetemp="$z/red-tmp" --tb=short
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py tests/test_playwright_wait.py --basetemp="$z/green-tmp" --tb=short
foreach ($i in 1..3) {
    uv run --no-sync python bench/fingerprint_latency.py --descendants *> "$z/paired$i.log"
    if ($LASTEXITCODE) { throw 'paired probe failed' }
}
function Invoke-DescendantCheck ([string] $Label, [string[]] $ArgList) {
    $timer=[Diagnostics.Stopwatch]::StartNew()
    uv run --no-sync @ArgList *> "$z/$Label.log"
    $status=$LASTEXITCODE
    "$Label $status $($timer.ElapsedMilliseconds)" | Tee-Object "$z/gates.txt" -Append
    if ($status) {Get-Content "$z/$Label.log" -Tail 15;throw $Label}
}
Invoke-DescendantCheck focused @('pytest','-q','tests/test_fingerprint_reuse.py','tests/test_fingerprint_baselines.py','tests/test_playwright_wait.py',"--basetemp=$z/focused-tmp")
Invoke-DescendantCheck format @('ruff','format','--check','src','tests','bench','scripts','examples')
Invoke-DescendantCheck lint @('ruff','check','src','tests','bench','scripts','examples')
Invoke-DescendantCheck types @('mypy','src','scripts')
Invoke-DescendantCheck simple @('python','bench/fingerprint_latency.py')
Invoke-DescendantCheck spa @('python','bench/spa_latency.py')
Invoke-DescendantCheck examples @('pytest','examples','-q','--testence-headless',"--basetemp=$z/examples-tmp")
Invoke-DescendantCheck parallel @('pytest','examples','-q','-n','2','--testence-headless',"--basetemp=$z/parallel-tmp")
Invoke-DescendantCheck full @('pytest','-q',"--basetemp=$z/full-tmp")
```

* Initial focused run 39 passed in 5.05 s. Extended run 48 passed
  in 5.22 s. Format, lint, types and simple selector benchmark passed.
* SPA probe on 20 iterations, Actions fill p50/p95 8.02/9.80 ms,
  mutation response 30.10 ms, 750 ms settle 754.98 ms.
* Examples 5 passed and 1 skipped in 8.60 s on one worker, then 5
  passed and 1 skipped in 6.40 s on two workers. See `gates.txt` and
  the corresponding named logs. All series ran sequentially.
* Full regression passed 2,201 tests, 4 skipped, 1 parameter-ID warning
  from the synthetic case in `test_secret_outside_values.py`, 1052.59 s,
  exit 0. See `full.log`. The run started on December 19 and finished
  on December 20 local time.

## Local mixed screen check

On December 20 the same Testence code at 30a66f4 ran against NextDish
tests 0ccf6cf2. Its scoped reader signed in through the UI, saw the
dashboard and opened the Academy URL. The document requested
`/training`, then the application returned the reader to `/dashboard`.
At both screens the probe compared the four complete, nonempty
diagnostics of the venue, account, heading and dishes link. Two CSS
descendants use the new path. A role and an attribute selector retain
the normal path. Only the time of those four reads is measured. The
probe discards values and stores counts and durations locally.

Use PowerShell in NextDish `tests_e2e/testence` with its RU stand and
seed as documented there. The user account has a five-login budget in
300 seconds. Run each process sequentially. Use fresh IDs on repetition.

```powershell
$tv="D:/Projects/testence-s873/.venv/Scripts/python.exe"
. ./stand/local.ps1
Set-Location $Suite
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$env:TESTENCE_DEBUG_PORT='0'
foreach ($id in 'nd058-089','nd058-090','nd058-091') {
    $env:ND058_RUN_ID=$id
    uv run --no-project --python $tv testence run --project . --run-id $id -- test_academy_reader.py -p stand.bench_reader --testence-headless --testence-browser-reuse --basetemp=".local/tmp/$id" -q --tb=short --durations=4
    if ($LASTEXITCODE) { throw $id }
    uv run --no-project --python $tv testence inspect "runs/$id" --json > ".local/$id-inspect.json"
}
```

A is locator evaluation, B uses the new guard. One warm-up pair per
screen is excluded. Each screen keeps eight pairs, four AB and four BA.
Each of the three runs reached all 13 mandatory assertions and was
verified without integrity errors. See `.local/<id>-reader.json`
and `runs/<id>/run.jsonl` in the local suite.

| Run | A median ms | B median ms | Median paired saving | B faster |
|---|---:|---:|---:|---:|
| nd058-089 | 11.400 | 9.237 | 16.09% | 14/16 |
| nd058-090 | 13.375 | 10.706 | 17.29% | 16/16 |
| nd058-091 | 12.603 | 10.075 | 17.50% | 13/16 |
| Combined | 12.127 | 9.988 | 16.86% | 43/48 |

All 192 pairs of fingerprints matched. The total difference was
107.171 ms. Do not extrapolate this isolated read result to replay
time. The uninstrumented `nd058-087` verified 8 UI, 2 API and 3 custom
assertions. Control `nd058-088` inserted a forbidden link on the final
dashboard. Only `training-admin.ru.core-244.denied` failed, event 81.
The control also logged a guest analytics 401 and three console errors.
A logout is recorded at event 82. The precise cause of that background
response is unresolved. The normal and instrumented runs had no such
errors.

## Authoring follow-up

In the client harness at fecb23e3, a typed Actions parameter such as
`owner_page` now gets the same static check as `ex`. In 18 negative
examples the old source check let mislabeled dictionary comparisons
and unsupported assertion bindings through to the inventory check.
All 18 now stop before launch. The separate-client and nested-function
control passed. Static checks do not prove that a bound UI step ran.
Compare another author's project before promoting this local heuristic
into the framework. Next measure mixed screens where role lookups dominate
and repeat the live control before extending the CSS grammar.

## Full local replay

The RU fixture 0ccf6cf2 ran against Testence 3112174 (runtime 30a66f4).
See the client receipt at NextDish c44605e5 in
`docs/testcases/runs/2026-12-20-testence-ru114.yaml`. The two new cases
had the same 42 outcomes as their isolated runs. On nd058-092,
`training-admin.ru.core-244` passed. In CORE-269 the external request
count was five (event 347) and the location row ended in a slash
(event 351). Both violations remained. A separate probe attributed
five external XHRs to a local security product's domain. No application
API requests were observed on this demo path.

Against nd058-084 all 112 shared cases matched by plan, source, policy
and outcome. All 989 previously observed assertions retained their
sources and outcomes. Sum of shared test durations 354.755 → 349.778 s.
The new cases added 4.310 s. The full wall time including preparation
grew from 379.567 to 381.279 s. One pair with a different case count
cannot establish suite speedup.

Exit 1, 90 verified and 24 violated. 982 assertions passed, 49 failed,
9 unreached, all in failed cases. No missing or repeated tests, integrity
errors or unexpected assertions. Six failed text waits used 60.059 s.
Do not shorten the deadlines. Investigate the underlying mismatches.
From the local suite, with the prepared stand and a fresh run ID, repeat

```powershell
pwsh -NoProfile -File ./replay.ps1 -RunnerPython $tv -RunId nd058-092
uv run --no-project --python $tv python stand/compare.py runs/nd058-084 runs/nd058-092
uv run --no-project --python $tv testence timing runs/nd058-092 --aggregate --json
```

Artifacts in the suite under `runs/nd058-092/run.jsonl`,
`.local/nd058-092-compare.json`, `.local/nd058-092-inspect.json`,
`.local/nd058-092-op1.json` and `.local/preflight/nd058-092/`.
The isolated kitchen check passed. The training workspace had no
active materials or linked locations after the run.
