# S8-149 · Text timing on the NextDish menu

[One read](strict.md) saved 547.82 ms across 360 successful text
checks per mode (7.93%). The 23-case suite as a whole did **not**
speed up. Average pytest time rose from 61.74 s to 62.86 s (+1.81%).
Do not extrapolate this result to a six-hour run or to 1000 cases.

## All four outcomes

| ID | Mode | Login gate and preflight s | Pytest s | Successful text ms | p50 / p95 ms | Wait calls | Failed text ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| nd058-221 | two | 31.79 | 60.70 | 3205.65 | 6.67 / 93.35 | 381 | 10015.49 |
| nd058-222 | combined | 262.29 | 62.95 | 3365.93 | 5.29 / 95.95 | 223 | 10007.39 |
| nd058-223 | combined | 256.76 | 62.77 | 2993.44 | 5.38 / 105.33 | 224 | 10000.79 |
| nd058-224 | two | 262.37 | 62.78 | 3701.54 | 7.89 / 100.38 | 383 | 10012.71 |

The first pair was slower overall. The second pair reversed the order
and took almost the same pytest time. Both include the failed assertion.
The successful-call column includes 180 observations per run. Wait calls
are native wait dispatches on these successes, distinct from internal
renderer polls. The 181st call failed after 14 probes each time.
Preparation includes 0, 232.122, 226.197 and 232.440 seconds respectively
of requested idle time for expiring login counters. Counters were never
reset by the test. The idle gaps before runs 223 and 224 were used for
the [separate synthetic series](count.md), ending before preflight.
The stand stopped after run 224. Only processes with verified start times,
parents and listener ownership were stopped. All three local containers
exited cleanly and all nine ports were clear.

### Where time went

[Matched steps](menu_groups.py) use case, variant, step, outcome and
assertion ID. No outlier removal. The plan subset and timing subsets
overlap the three target groups. They are separate ways to view the
same data.

| Successful checks | Pairs | Faster | Total ms before → after | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| All | 360 | 308 | 6907.19 → 6359.37 | 7.32 → 5.34 | 95.88 → 99.80 |
| Dish count | 46 | 30 | 3176.59 → 3588.86 | 85.46 → 90.50 | 138.74 → 139.66 |
| Venue | 132 | 120 | 1126.09 → 786.18 | 6.50 → 4.27 | 11.74 → 9.47 |
| Other | 182 | 158 | 2604.51 → 1984.33 | 7.48 → 5.55 | 40.51 → 26.94 |
| Bound in plan | 116 | 97 | 1159.56 → 1003.45 | 6.73 → 4.85 | 13.51 → 12.79 |
| No expired probes on either side | 289 | 257 | 2269.38 → 1498.09 | 6.80 → 4.84 | 12.24 → 8.54 |
| At least one expired probe | 71 | 51 | 4637.80 → 4861.28 | 45.93 → 32.67 | 138.74 → 139.75 |

The combined mode issued 41.49% fewer native waits on successful
checks but hit at least one expired probe on 69 calls against 34.
A short first window expiring does not prove a slow application.
CORE-063 step s11 alone changed from 85.17 to 499.17 ms in the first
pair. The dish counter grew by 381.53 ms in the first pair and 30.74 ms
in the second. The records cannot distinguish late data, page scheduling
and selector detection lag. Successful visible waits alone took 16.57
to 16.96 s per run and deserve a separate profile.

### Assurance

Each replay exited 1 with 22 verified cases and one violation.
All 97 required assertions reached a verdict (67 UI, 19 API, 11 custom).
95 passed. CORE-041 retained both failures. The owner saved the seasonal
tag. The guest could not see the tag button on the new pastry at
`menu-admin.ru.core-041.tag` (s28). A fresh public catalogue read
`menu-admin.ru.core-041.published` (event 575) independently failed.
No reset, skip, retry, timeout reduction or substitution of an API
call for the UI check.

The [review](nd_collection_review.py) matched 660 steps, 139 click
fingerprints and 181 text call shapes including 59 bound text checks.
Each pair rejected 14 corrupted traces across the two attempts. Both
strict comparisons then exited **1** on seven changed API expectations.
The [ID diagnosis](../nextdish-role/check_ids.py) verified the fresh
identifiers and owner/public relationships and rejected four collateral
changes per pair. The exact reports remain red.

## Method and commands

Testence `05e1114` on Windows 11 build 26300, CPython 3.13.11,
Playwright 1.62.0 with headless Chromium 151.0.7922.34.
NextDish `d0405381`, local branch `codex/nextdish-testence-local`.
One worker, browser reuse within each process, no CI. The
[probe](nd_strict.py) records timings, step and assertion identifiers,
target kind, exactness and native wait counts on the loopback stand.
It does not collect page text, selector values or traffic. Only the
baseline selects the two-stage branch before the first read. Neither
mode replays failed actions. Each run has its own login gate, read-only
preflight, process, fresh data, local journal and temporary directory.

Use unused IDs and fresh shells in the isolated NextDish checkout.
The stand requires its local setup and cached dependencies. Confirm
there is no root .env, no active nd058-testence service and no listener
on the stand ports. Start from the root of the isolated checkout.

```powershell
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
pwsh -NoProfile -File tests_e2e/testence/stand/start.ps1 -AppPython D:/Projects/ai_rest_gid/.venv/Scripts/python.exe *> tests_e2e/testence/.local/nd058-221-start.log
```

From `tests_e2e/testence` with the same runner path, execute the
following block separately for each pair of ID and mode.

```powershell
Set-Location ../..
$env:TESTENCE_DEBUG_PORT='0'
. ./tests_e2e/testence/stand/local.ps1
$env:ND058_BANQUET_REUSE='0'
$id='nd058-221'
$mode='two'
# Remaining ID and mode pairs in chronological order:
# nd058-222 combined, nd058-223 combined, nd058-224 two.
$app=(Get-Location).Path
Set-Location tests_e2e/testence
$env:PYTHONUTF8='1'
$env:TEMP=(Resolve-Path .local/tmp).Path
$env:TMP=$env:TEMP
. ./stand/credentials.ps1 -AppRoot $app -RunnerPython $tv
$ErrorActionPreference='Stop'
$pfx=@('run','--no-project','--python',$tv)
$env:ND058_RUN_ID=$id
if((Test-Path "runs/$id") -or (Test-Path ".local/tmp/$id")){throw 'used ID'}
Get-Date -Format o
uv run --no-project --python $env:ND058_APP_PYTHON python -m stand.login_window *> ".local/$id-window.log"
if($LASTEXITCODE){throw 'login window'}
uv @pfx python registry.py --registry "$app/docs/testcases/suites" --prepare ".local/preflight/$id" --http-workers 1 --read-only *> ".local/$id-prep.log"
if($LASTEXITCODE){throw 'preflight'}
Get-Date -Format o
$env:PYTHONPATH='D:/Projects/testence-s873/docs/audits/2026-12-21/visibility-window'
$env:PYTEST_ADDOPTS='-p nd_strict'
$env:ND_TEXT_MODE=$mode
$env:ND_TEXT_TRACE=(Join-Path $env:TEMP "$id-text.jsonl")
if(Test-Path $env:ND_TEXT_TRACE){throw 'trace exists'}
uv @pfx testence run --project . --run-id $id -- test_menu_admin.py test_menu_tags.py --testence-headless --testence-browser-reuse --basetemp=".local/tmp/$id" -q --tb=short --durations=4 *> ".local/$id-replay.log"
$rc=$LASTEXITCODE
exit $rc
```

From Testence, preserve the strict exit status separately from the
ID diagnosis. Local receipts are under `runs/<id>`,
`.local/tmp/<id>-text.jsonl`, `.local/preflight/<id>` and
`.local/<id>-*.log` in the suite. No raw artifacts in source control.

```powershell
$z='D:/Projects/testence-s873/outputs/s8149-20261221'
$d='docs/audits/2026-12-21/visibility-window'
$s='D:/Projects/ai_rest_gid_nd058/tests_e2e/testence'
uv run --no-sync python "$d/nd_collection_review.py" "$s" nd058-221 nd058-222 *> "$z/nd149-review.log"
uv run --no-sync python docs/audits/2026-12-21/nextdish-role/check_ids.py "$s/runs/nd058-221" "$s/runs/nd058-222" *> "$z/nd149-ids.log"
uv run --no-sync python "$d/nd_collection_review.py" "$s" nd058-224 nd058-223 *> "$z/nd149b-review.log"
uv run --no-sync python docs/audits/2026-12-21/nextdish-role/check_ids.py "$s/runs/nd058-224" "$s/runs/nd058-223" *> "$z/nd149b-ids.log"
uv run --no-sync python "$d/menu_groups.py" "$s" 221 222 224 223 *> "$z/nd149-groups.log"
```

## S8-151 · Next measurement

Before changing polling, bracket the first rendered dish count in a
local isolated observer, recording only relative time and match state.
Check the observer against a late update, a hidden copy, replacement,
expiry, and an unchanged neighboring count. Verify the same 97 outcomes
and compare both orders. Reject a faster median that loses a short
signal, changes a binding or increases p95 beyond clock uncertainty.
Use the reproduction commands above with fresh IDs as the reference.
