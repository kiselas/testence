# S8-153 · The local cycle with menu, booklet and touch

Keep the optional build on the main RU stand. It helped both menu
pairs without the observer. It did not pass the wider rollout criteria.
Actual elapsed time including login limits increased, and case p95 rose
by 245.3 ms in one pair. This is a local result on the selected 25
cases, with no estimate for a full suite or multiple workers.

| nd058 | mode | login sleep (s) | preparation (s) | pytest (s) | cycle to inspect (s) | cycle minus sleeps (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 234 | dev | 0 | 20.422 | 134.81 | 157.531 | 157.531 |
| 235 | built | 192.745 | 20.848 | 117.49 | 333.467 | 140.722 |
| 236 | built | 255.001 | 19.880 | 110.91 | 387.682 | 132.681 |
| 237 | dev | 194.522 | 18.316 | 122.62 | 337.708 | 143.186 |

The clock covers the two login checks, readiness, the Testence command
including pytest, and inspection. Service lifecycle and the build are
outside that clock. The final column subtracts only the requested
sleeps from the local helper's output. It estimates the cost given
an available login window. The actual elapsed time matters to a
person repeatedly launching tests on a shared machine.

- Combined pytest time fell from 257.43 to 228.40 s (−11.28%).
  Savings were 17.32 and 11.71 s in opposite orders. Of 50 matched
  case durations, 49 improved.
- Charging the measured 2.794 s build once for both replays, the
  cycle less explicit sleeps took 300.717 vs 276.197 s (−8.15%).
  Even charging one build per pair leaves 14.015 and 7.711 s saved.
- **Observed cycles including one build** took 495.239 vs 723.943 s.
  The built series spent 253.224 s longer sleeping for login limits.
  Only 234 started with an empty window. The other three overlapped
  the final 18 s of the wait with fresh read-only preparation and
  checked the counter again. No additional sleep was needed.
  All four started pytest with an available window. The waits
  depend on earlier activity. Do not attribute them to the build.
- The effective interval available for further overlap above 18 s
  was only 0.316–2.848 s in these preparations. Leave the login
  limit and the second check intact. The four readiness reports
  attributed 19.427, 19.799, 18.257 and 17.375 s to probes.

| nd058 | menu total (s) | 31 transitions (s) | transition p95 (ms) | booklet (s) | touch / case p95 (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 234 | 67.613 | 23.786 | 1059.0 | 36.718 | 30.192 |
| 235 | 54.305 | 13.650 | 553.4 | 32.781 | 30.145 |
| 236 | 53.355 | 13.536 | 556.6 | 30.317 | 26.942 |
| 237 | 64.420 | 22.881 | 999.9 | 31.243 | 26.697 |

Menu totals from test.end fell 18.46%. Navigation or click plus the
first heading was faster in 62 of 62 comparisons and fell 41.74%
in aggregate. These steps are already included in case time. With
only 25 cases the nearest-rank p95 is the second slowest case.
CORE-454 was that case every time. Its 0.92% regression in the
reverse pair warrants another measurement under controlled load.
The comparison covers a single host with variable load and restarts.

Each pytest command exited 1. In every run, inspection found zero
integrity errors, 24 verified cases, one violation, 185 passes and
two failed assertions. CORE-041 still fails the guest seasonal tag
at s28 and the independent public read at event 575. The exact
comparison exited 1 with seven changed API expectations per pair.
Independent diagnostics found only fresh IDs, checked the links
between owner and public records, and rejected four collateral
mutations per pair. All 16 synthetic ledger changes were rejected
for every run. No retry or release.

## Coverage and regression criteria

The menu inventory is the same 23 cases as in S8-152. Add
`banquets.ru.core-453` (printed booklet and fixed version, 48
checks) and `banquets.ru.core-454` (touch editing and adjacent table,
42 checks). The manager starts on the main frontend. The banquet
screen uses its own Vite development process on 15166 and dedicated
APIs on 18066 and 18067. In the network journals, CORE-453 and
CORE-454 each have one POST on 15158 and 14 and eight mutations
respectively on 15166, including revocation. These two scenarios
check coexistence with a separate port. There is no measurement of a
built private frontend, 15167, or parallel workers in this series.

Use all 25 bindings from the previous full suite nd058-214.
CORE-049 used a prepared session in its early login order. Standalone
menu execution instead performs a form login, with three more steps.
Require the same assertion IDs, claims, variants, digests, sources
and outcomes between 214 and 233. Use the latter's standalone step
sequence for menu and the former's for banquet. Check against this
reference even if both sides of a comparison are identically wrong.

Each preflight must validate 65 plans and 134 scenario digests,
including the 25 selected cases. Check all 1,300 HTTP responses and
390 environment observations. Require all 903 steps, 75 pytest phases,
69 direct requests, 22 native call declarations, UI step bindings,
210 click dispatches and all 187 required observations (115 UI, 23
API and 49 custom). Compare recorded click fingerprints between modes,
including absent fingerprints. Keep guest observations in their original
custom category. Zoom has to work. Button dimensions remain diagnostic.

[The offline review](cycle_review.py) injects 16 changes into each
ledger in memory. It rejects a changed variant or assurance, a different
target or result, a missing phase, lost mutations, a changed claim,
oracle, step, outcome, expected value or plan digest, a changed native
intent, HTTP 429, a missing request and a missing failed observation.
The exact comparison stays separate from the [ID diagnosis](../nextdish-role/check_ids.py).
Keep nonzero comparison results and the two failures in CORE-041.
Do not declare the method faster if the result depends on a missing
observation, a longer timeout or an altered gesture.

## Reproduce

Use the isolated RU stand and dependencies from [S8-152](heading.md).
NextDish application `04f436f9`, suite `f93409d1`, Testence
`1a24447` plus [cycle_review.py](cycle_review.py) for offline analysis.
Windows 11 build 26300, CPython 3.13.11, Chromium 151.0.7922.34 headless,
Playwright 1.62.0, Node 22.22.0, Vite 8.4.2, one pytest worker. No
heading observer. The two HTTP workers operate only within each
approved read-only readiness group. No concurrent replays.

Use a new PowerShell process per run and unused run IDs and temporary
paths. Only use the loopback stand in its own worktree. Start with
no active service and no root .env. From the NextDish root, run the
following starts separately. Stop and verify all local listeners and
the three Compose services between stands as in the suite README.
The middle stand serves both 235 and 236. Check for the menu readiness
line before each series. The measured gate starts after startup and
the frontend marker check.

```powershell
$app='D:/Projects/ai_rest_gid/.venv/Scripts/python.exe'
$q='tests_e2e/testence'
pwsh -NoProfile -File "$q/stand/start.ps1" -AppPython $app *> "$q/.local/nd058-234-start.log"
# After shutdown
pwsh -NoProfile -File "$q/stand/start.ps1" -BuiltFrontend -AppPython $app *> "$q/.local/nd058-235-start.log"
# After shutdown
pwsh -NoProfile -File "$q/stand/start.ps1" -AppPython $app *> "$q/.local/nd058-237-start.log"
```

From `tests_e2e/testence` with 234 dev, 235 built, 236 built, 237 dev.
Keep the same local synthetic fixtures and a
clean login window before pytest in both orders. Do not clear any
counters. Neither the real wait nor previous outcomes authorize a
fresh login without the second check. Reuse only the browser process.
Keep the context and the private servers isolated per case.

```powershell
$ErrorActionPreference='Stop'
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
$env:TESTENCE_DEBUG_PORT='0'
$q=(Get-Location).Path
. ./stand/local.ps1
Set-Location $q
$env:ND058_BANQUET_REUSE='0'
$env:PYTHONUTF8='1'
$env:TEMP=(Resolve-Path .local/tmp).Path
$env:TMP=$env:TEMP
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$id='nd058-234'
$mode='dev'
$env:ND058_RUN_ID=$id
if((Test-Path "runs/$id") -or (Test-Path ".local/tmp/$id") -or (Test-Path ".local/preflight/$id") -or (Test-Path ".local/$id-times.log")){throw 'used ID'}
if($env:PYTEST_ADDOPTS -or $env:ND_HEAD_TRACE){throw 'unexpected probe'}
$doc=(Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:15158/' -TimeoutSec 5).Content
if(($doc.Contains('/@vite/client') -ne ($mode -eq 'dev')) -or (($doc -match 'src="/assets/') -ne ($mode -eq 'built'))){throw 'wrong frontend'}
$prefix=@('run','--no-project','--python',$tv)
$timer=[Diagnostics.Stopwatch]::StartNew()
function Write-Nd058Timing([string]$phase){
  "$phase $($timer.ElapsedMilliseconds) $(Get-Date -Format o)"|Tee-Object -FilePath ".local/$id-times.log" -Append
}
Write-Nd058Timing $mode
uv run --no-project --python $env:ND058_APP_PYTHON python -m stand.login_window --before-preparation *> ".local/$id-before.log"
if($LASTEXITCODE){throw 'before'}
Write-Nd058Timing before
uv @prefix python registry.py --registry "$Root/docs/testcases/suites" --prepare ".local/preflight/$id" --http-workers 2 --read-only *> ".local/$id-prep.log"
if($LASTEXITCODE){throw 'preflight'}
Write-Nd058Timing prepared
uv run --no-project --python $env:ND058_APP_PYTHON python -m stand.login_window --after-preparation *> ".local/$id-after.log"
if($LASTEXITCODE){throw 'after'}
Write-Nd058Timing cleared
uv @prefix testence run --project . --run-id $id -- test_menu_admin.py test_menu_tags.py test_banquet_template.py::test_banquet_booklet test_banquet_template.py::test_banquet_touch --testence-headless --testence-browser-reuse --basetemp=".local/tmp/$id" -q --tb=short --durations=4 *> ".local/$id-replay.log"
$rc=$LASTEXITCODE
Write-Nd058Timing "exit-$rc"
Get-Content ".local/$id-replay.log" |Where-Object {$_ -match '^[= ]*\d+ (failed|passed)' -and $_ -notmatch 'password|secret|token|key|\@|dsn|://'}|Select-Object -Last 1
uv @prefix testence inspect "runs/$id" --json > ".local/$id-inspect.json"
Write-Nd058Timing inspected
$inspection=Get-Content ".local/$id-inspect.json" -Raw|ConvertFrom-Json
$inspection|Select-Object run_id,tests,execution,assurance,@{n='integrity';e={$_.integrity_errors.Count}}|ConvertTo-Json -Compress
exit $rc
```

Review from the Testence worktree. The strict comparison must keep its
own exit status. Diagnose ID changes independently.

```powershell
$z='D:/Projects/testence-s873/outputs/s8153-20261221'
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$s='D:/Projects/ai_rest_gid_nd058/tests_e2e/testence'
$d='docs/audits/2026-12-21/visibility-window'
uv run --no-sync python "$d/cycle_review.py" "$s" 234 235 237 236 *> "$z/AB-cycle.log"
$rc=$LASTEXITCODE
uv run --no-sync python "$d/../nextdish-role/check_ids.py" "$s/runs/nd058-234" "$s/runs/nd058-235" *> "$z/AB-234-ids.log"
uv run --no-sync python "$d/../nextdish-role/check_ids.py" "$s/runs/nd058-237" "$s/runs/nd058-236" *> "$z/AB-237-ids.log"
exit $rc
```

The local suite holds `runs/<id>/run.jsonl`, `.local/preflight/<id>`,
`.local/<id>-inspect.json` and `.local/<id>-*.log`. The comparison
also needs the historical 214 and 233 ledgers. Keep all raw evidence local.
