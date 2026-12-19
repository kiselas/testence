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
