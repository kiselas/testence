# S8-81 · Fresh CSS diagnostic fingerprints

2026-12-19. Testence base `0a7dd9040b456beb18d1a956cc6fb2bbcd38e56e`,
branch `codex/outcome-scopes`. Windows 11 build 26300, Python 3.13.11,
pytest 9.1.1, Playwright 1.62.0, local headless Chrome 151.0.7922.34.
Local engineering evidence only. No claims about hosted runs or six-hour suites.

## Decision

Keep fresh capture by default. In this driver, `evalOnSelectorAll` calls
`queryArrayInMainWorld` and evaluates on the resulting handle. For a single
native tag, ID or class compound the first match can be described in one
page evaluation. The diagnostic script follows the driver's light DOM first,
then open shadow roots in host order. It uses the same fingerprint function
and result validation. No second read after an error. Playwright still
performs every action and evaluates all UI assertions.

The guard in `src/testence/engine/playwright_wait.py` requires the audited
driver and an unchanged locator selector. Other versions, complex CSS,
custom locators, frames, tracing, nested scopes and indexed targets retain
the locator path in `src/testence/engine/playwright_cdp.py`.
`src/testence/fingerprints.py` rejects ambiguous masked identities and
invalid storage shapes for reuse. Redacted identity collisions must force
a fresh read even with opt-in `once`.

## Measurement

`bench/fingerprint_latency.py` runs the same 16 bound rendered-text
assertions, steps, evidence writes and store flush. Only the diagnostic
guard is disabled in the locator reference. Each fresh process runs
seven forward/reverse blocks, excluding the first block. Times in ms are
medians for 16 checks. The saving is the median of (locator − direct) /
locator for aligned pairs, independent of the two marginal medians.

| Process | Locator | Direct | Once cold | Once warm | Paired saving | Faster pairs |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 124.992 | 107.140 | 101.683 | 78.180 | 10.85% | 10/12 |
| 2 | 149.714 | 124.162 | 127.650 | 101.791 | 7.48% | 12/12 |
| 3 | 132.541 | 132.555 | 122.888 | 96.654 | −0.14% | 4/12 |
| All | 133.464 | 122.516 | 115.344 | 95.209 | 6.90% | 26/36 |

All `rows.item-0` through `rows.item-15` bindings, results and fresh
snapshots matched. With an existing baseline, changing a selector refreshed
one entry. A duplicate target and wrong text `01` for `0` both failed.
The third series shows noise. On the local NextDish replay `nd058-042`
(NextDish tests `a193b1b9`, Testence `61f7ed1`), 1860 successful steps had
targets. Only 317 of 1531 recorded fingerprints had a target description
matching the simple CSS shape, before scope or trace guards. A warm baseline
can also hide changed diagnostic attributes. Do not extrapolate these
block savings to that replay.

## Commands and proof

Run from `D:/Projects/testence-s873`. Use a new directory for all temporary
paths on repetition. Logs and raw samples are ignored under `$z`.

```powershell
$z="D:/Projects/testence-s873/outputs/s881-20261219"
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
uv run --no-sync pytest -q tests/test_fingerprint_baselines.py --basetemp="$z/red-tmp" --tb=short
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py -k css --basetemp="$z/red-css-tmp" --tb=short
$env:TEMP="$z/tmp";$env:TMP=$env:TEMP
function Invoke-DiagnosticGate([string]$name,[string[]]$command) {
    $timer=[Diagnostics.Stopwatch]::StartNew()
    uv run --no-sync @command *> "$z/$name.log"
    $code=$LASTEXITCODE
    "$name exit=$code s=$([Math]::Round($timer.Elapsed.TotalSeconds,2))" |Tee-Object -FilePath "$z/gates.txt" -Append
    Get-Content "$z/$name.log" -Tail 4
}
Invoke-DiagnosticGate focused @('pytest','-q','tests/test_fingerprint_reuse.py','tests/test_fingerprints.py','tests/test_fingerprint_roles.py','tests/test_fingerprint_baselines.py','tests/test_playwright_wait.py', "--basetemp=$z/focused-tmp")
foreach ($n in 1..3) {Invoke-DiagnosticGate "paired$n" @('python','bench/fingerprint_latency.py')}
Invoke-DiagnosticGate format @('ruff','format','--check','src','tests','bench','scripts','examples')
Invoke-DiagnosticGate lint @('ruff','check','src','tests','bench','scripts','examples')
Invoke-DiagnosticGate types @('mypy','src','scripts')
Invoke-DiagnosticGate spa @('python','bench/spa_latency.py')
Invoke-DiagnosticGate examples @('pytest','examples','-q','--testence-headless',"--basetemp=$z/examples-tmp")
Invoke-DiagnosticGate parallel @('pytest','examples','-q','-n','2','--testence-headless',"--basetemp=$z/parallel-tmp")
Invoke-DiagnosticGate full @('pytest','-q',"--basetemp=$z/full-tmp")
```

The two initial runs failed before implementation (6 failures, 2 passed
each). The focused run passed 87 tests in 7.05 s. All three paired runs
passed. Format, lint and type checks passed. The SPA probe completed 20
iterations with Actions fill p50/p95 of 8.96/11.94 ms. The local HTTP
server logged a connection reset (WinError 10054) in `spa.log`, exit 0.
The examples passed 5 with 1 skipped in 8.42 s serial and 6.57 s on two
workers. Full regression passed 2184, skipped 4 with one parameter-ID
warning from the synthetic secret case in 1071.87 s. Exit 0. See
`gates.txt`, `focused.log`, `paired1.log` through `paired3.log` and `full.log`.

Next compare representative mixed selectors and writer costs with the
same control failures, all assertion IDs and source types preserved.
Reproduce the isolated probe with `uv run --no-sync python bench/fingerprint_latency.py`.
