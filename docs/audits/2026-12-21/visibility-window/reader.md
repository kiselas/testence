# S8-154 · One read helper per banquet fixture

The local NextDish test harness normally runs one application
interpreter per independent database read. Seven launches doing
only the import took 316, 304, 262, 294, 301, 304 and 320 ms
(median 304 ms). This is enough to matter when a single scenario
checks the draft, issued invitation and subsequent saved revisions.

With `ND058_BANQUET_READS=1`, one child serves a single fixture
UUID. Only read, history, invitation, edits and serving are accepted.
The reader checks the UUID, operation and reply sequence. A broken
read leaves the session unusable. There is no automatic retry.
Each operation opens a fresh PostgreSQL connection, checks the
database and user, takes a fresh repeatable-read read-only
transaction, reads the fixture and closes the connection before
replying. Seeding and failure containment keep separate processes.
The flag defaults to 0 and is independent of sharing the API servers.

## Falsification and cost

On a disposable fixture the same reader saw an empty catalog,
then all three newly committed dish IDs from another process.
A fresh interpreter confirmed the state. Each timed side ran three
pairs of catalog and invitation reads with identical expected data.
The shared child starts and stops inside each B measurement. No
browser or UI claim is made by this benchmark.

| Order | A separate interpreters (ms) | B one interpreter (ms) |
| --- | ---: | ---: |
| AB | 2033.203 | 603.568 |
| BA | 2185.973 | 618.374 |
| BA | 2055.533 | 639.860 |
| AB | 2320.429 | 681.518 |

Mean for six reads fell from 2148.78 to 635.83 ms (−70.41%).
All 833 standalone harness controls passed in 7.81 s. This includes
22 new checks covering owner and action scope, response ordering,
truncation, invalid payloads, stale or mismatched replies, refusal
to continue after failure, child exit and cleanup on interruption.
A fresh browser comparison is necessary for the workflow cost.

## Browser evidence and limits

Compare nd058-237 on NextDish `f93409d1` with 238 on `676dced2`,
both on the same development stand. Only two of 25 cases use the
new reader. Keep the two independent API processes, fresh fixtures,
per-case private Vite, form logins, UI actions and document cleanup.

| Case and run | setup (ms) | call (ms) | teardown (ms) | test.end (ms) |
| --- | ---: | ---: | ---: | ---: |
| 453 237 | 12259.6 | 15073.4 | 3866.5 | 31242.8 |
| 453 238 | 12492.3 | 12273.7 | 3865.7 | 28659.2 |
| 454 237 | 12001.5 | 10611.9 | 4075.9 | 26697.0 |
| 454 238 | 12962.9 | 9680.3 | 3895.9 | 26545.4 |

Calls including browser work and independent reads fell from 25.685
to 21.954 s (−14.53%). Including setup and teardown, the two cases
fell from 57.940 to 55.205 s (−4.72% using test.end). The phases
exclude some runner overhead. Setup alone increased by 1.194 s.
The 23 unaffected menu cases also got 1.637 s faster. Host variability
and a single pair limit attribution. Keep the flag opt-in. Repeat the
reverse order, inject a missing print note and an incorrect adjacent
table, and prove invitation cleanup after interruption before rollout.

Overall pytest took 122.62 and 118.23 s. The cycle through inspect took
337.708 and 355.497 s including 194.522 and 216.778 s of explicit login
sleep. The last run passed 24 cases, verified all 90 banquet checks,
reached all 187 checks and preserved both CORE-041 violations at s28
and event 575. Pytest and exact comparison exited 1. Seven fresh
record IDs were the only expected-value differences. All of the
[cycle controls](cycle.md#coverage-and-regression-criteria) passed.
All three local containers stopped cleanly and no stand port remained
open. No CI or release.

## Reproduce the reader measurement

NextDish suite `676dced2` on the same application, host and
versions as [S8-153](cycle.md). Code lives in the NextDish
worktree under `tests_e2e/testence/stand/`. The helper controls
are `check_banquet_reader.py`, the pairing tool is
`bench_banquet_reader.py`. Use the original local disposable
stand with its own PostgreSQL. Do not copy any credentials or
raw receipts. From the suite, run the following separately in
fresh PowerShell processes. Use fresh output paths.

```powershell
$z='D:/Projects/testence-s873/outputs/s8153-20261221'
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$ErrorActionPreference='Stop'
Set-Location ../..
if(Test-Path .env){throw 'not isolated'}
$app='D:/Projects/ai_rest_gid/.venv/Scripts/python.exe'
foreach ($i in 1..7){
 $t=[Diagnostics.Stopwatch]::StartNew()
 uv run --no-project --python $app python -c "import tests_e2e.testence.stand.banquet_data" *> "$z/import-$i.log"
 if($LASTEXITCODE){throw 'import failed'}
 "import $i $($t.ElapsedMilliseconds)"
}
Get-Date -Format o
```

The Python checks use a separate unused pytest directory.

```powershell
$z='D:/Projects/testence-s873/outputs/s8153-20261221'
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$files=@('stand/banquet_data.py','stand/banquet_session.py','stand/banquet_reader.py','stand/check_banquet_reader.py','stand/bench_banquet_reader.py')
& 'D:/Projects/testence-s873/.venv/Scripts/ruff.exe' format --check @files
& 'D:/Projects/testence-s873/.venv/Scripts/ruff.exe' check --no-fix @files --output-format concise
$checks = @(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py' | Sort-Object Name | ForEach-Object {"stand/"+$_.Name})
if(Test-Path .local/tmp/nd058-harness-154){throw 'used temp'}
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-154 --tb=short *> "$z/harness-154.log"
$rc=$LASTEXITCODE;Get-Content "$z/harness-154.log" -Tail 3|Where-Object {$_ -notmatch 'password|secret|token|key|\@|dsn|://'};Get-Date -Format o;exit $rc
```

Run the live read benchmark on the isolated stand.

```powershell
$z='D:/Projects/testence-s873/outputs/s8153-20261221'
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
if (Test-Path "$z/bench154.json"){throw 'used receipt'}
uv run --no-project --python $tv python -m stand.bench_banquet_reader > "$z/bench154.json" 2> "$z/bench154.err"
$rc=$LASTEXITCODE
if($rc){Get-Content "$z/bench154.err" |Where-Object {$_ -match '^(RuntimeError|ValueError|TypeError|AssertionError|AttributeError|ModuleNotFoundError): [a-zA-Z .]+$' -and $_ -notmatch 'password|secret|token|key|\@|dsn|://'} |Select-Object -Last 2}
else{Get-Content "$z/bench154.json" |Where-Object {$_ -match '^\{"fresh": true,'}}
Get-Date -Format o
exit $rc
```

For the 25-case replay use the same local stand as 237. In a fresh
PowerShell process use the [cycle command](cycle.md#reproduce) for
`nd058-238` with `$mode='dev'`, adding
`$env:ND058_BANQUET_READS='1'` after
`$env:ND058_BANQUET_REUSE='0'`. Only the read helper is switched
on. Use the same Testence environment and suite paths as in that
audit for the comparison.

```powershell
uv run --no-sync python "$d/cycle_review.py" "$s" 237 238 --candidate-mode dev *> "$z/reader-cycle.log"
$rc=$LASTEXITCODE
uv run --no-sync python "$d/../nextdish-role/check_ids.py" "$s/runs/nd058-237" "$s/runs/nd058-238" *> "$z/reader-237-ids.log"
exit $rc
```

Testence checks from the Testence worktree root follow.

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc153" --tb=short *> "$z/doc153.log"
```
