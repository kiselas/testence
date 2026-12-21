# S8-142 · Replaying the five long waits on NextDish

Testence `efb5001296f1fb4260feb0f80f892c899175ebc4`, NextDish
`105681f7d0de7f1d502ac613d685366e0a273570`, app base `04f436f9`.
Windows 11 build 26300, CPython 3.13.11, pytest 9.1.1, Playwright
1.62.0, headless Chromium, single worker with browser reuse and isolated
contexts. No release, CI, application or scenario changes.

## Execution

* **nd058-218** exited 1. Both fixtures broke before UI execution.
  The shell had credentials for the main stand but lacked the local
  service environment for its children. The reports worker stopped at
  `stand/report_session.py:111` and the banquet process failed to answer
  at `stand/banquet_session.py:58`. The two teardown errors were also
  recorded. No product verdicts. The same cases with the full stand
  environment were run from scratch with a new ID.
* **nd058-219** exited 0 in 387.85 s, two passed, two verified, zero
  reruns. CORE-266 passed 37 checks and CORE-443 passed 18. All 21 UI
  checks remained bound. There were also 14 API and 20 custom checks.
  The 300009.1 ms wait for real signed link expiry (CORE-266 s48) was
  retained. Download and access checks ran in full. The invitation used
  separate Chromium guests and independent session checks. The stand
  returned to its prior stopped state after checking process identities.

## Step durations

The earlier nd058-214 full run failed overall. Both selected cases were
verified there. Compare public step intervals, which include more than
the engine wait in [S8-140](README.md). These samples include product
polling, queue work and other timing differences between runs.

| Case | Step | Bound result | nd058-214 ms | nd058-219 ms |
| --- | --- | --- | ---: | ---: |
| CORE-266 | s23 | xlsxready | 3235.8 | 2975.4 |
| CORE-266 | s33 | csvready | 3235.2 | 3080.8 |
| CORE-266 | s42 | pdfready | 3226.5 | 3075.2 |
| CORE-443 | s47 | first | 8365.8 | 7148.0 |
| CORE-443 | s50 | both | 8377.3 | 9094.7 |
| Total | | | 26440.6 | 25374.1 |

The difference is 1066.5 ms. The second invitation wait grew by 717.4 ms.
Do not infer a speedup from this one comparison. The reproducible
paired measurement is the [synthetic experiment](long-waits.md).

## Strict comparison is still red

[review_nextdish.py](review_nextdish.py) validates distinct attempts
and proofs, verified outcomes, plan, test and policy digests, variant,
step sequence and UI bindings. It compares all 55 claim and assertion
identities, oracle kinds, steps, outcomes and encoded expectations.
It rejects six synthetic changes including an API substitution for a
UI check. All 105 steps completed in each selection. **The exact comparison
returns 1** because 15 expectations differ in CORE-266. All 18 in
CORE-443 are identical.

[explain_nextdish.py](explain_nextdish.py) is a separate audit specific
to 214 and 219. It does not update ledgers, ignore generic digits or
change a verdict. The 55 bindings and outcomes agree. The differences
are accounted for as follows.

* Nine UI expectations tie a new report ID to a format, row selector
  and exact label or state. The three filenames and one live history
  check agree with the corresponding fresh report IDs and formats.
* Two five-row snapshots match the fixture before and after the export.
  The per-column profile, cohort, position and venue ID maps are
  one-to-one. All non-null submission and completion dates move forward
  exactly one day. The remaining fields agree.
* Seven negative controls catch changes to text, filenames, history,
  fixture snapshots, a date changed on both sides of both snapshots,
  and merged profiles. These diagnostics cannot establish equivalence
  for arbitrary future fixtures.

Next measure the extra selector work seen in the 8 s synthetic case on
a larger DOM and during unsuccessful waits. Keep failed observations,
exact expectations and control cases. For the stand, detect missing
local environment settings before starting dedicated processes, without
printing their values.

## Reproduce

Use the isolated Windows stand at `D:/Projects/ai_rest_gid_nd058`, with
no root .env, only its own synthetic services, disposable seed and free
ports 15158, 18058, 15166, 18066, 15167, 18067. The local QR and report
reader caches were verified offline. Start once in the application root.

```powershell
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
uv run --no-project --python $tv --offline --with openpyxl==3.1.5 --with pypdf==7.4.2 python -c "import openpyxl,pypdf"
uv run --no-project --python $tv --offline --with zxing-cpp==3.2.2 --with pillow==13.0.0 python -c "import zxingcpp,PIL"
pwsh -NoProfile -File tests_e2e/testence/stand/start.ps1 -AppPython D:/Projects/ai_rest_gid/.venv/Scripts/python.exe *> "tests_e2e/testence/.local/nd058-218-start.log"
```

From the same root use a fresh PowerShell and unused ID. Preserve both
failed and successful runs. The dedicated processes inherit the local
environment. The main stand running in another shell does not supply it.

```powershell
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
$env:TESTENCE_DEBUG_PORT='0'
. ./tests_e2e/testence/stand/local.ps1
if(!$env:DB_DSN -or !$env:RABBITMQ_HOST -or !$env:REDIS_HOST){throw 'missing stand environment'}
$env:ND058_BANQUET_REUSE='0'
$id='nd058-219'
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
uv run --no-project --python $env:ND058_APP_PYTHON python -m stand.login_window *> ".local/$id-window.log"
if($LASTEXITCODE){throw 'login window'}
uv @pfx python registry.py --registry "$app/docs/testcases/suites" --prepare ".local/preflight/$id" --http-workers 1 --read-only *> ".local/$id-prep.log"
if($LASTEXITCODE){throw 'preflight'}
uv @pfx testence run --project . --run-id $id -- test_academy_reports.py test_banquet_template.py::test_banquet_invitation --testence-headless --testence-fixture-timing --testence-browser-reuse --basetemp=".local/tmp/$id" -q --tb=short --durations=4 *> ".local/$id-replay.log"
$rc=$LASTEXITCODE
uv @pfx testence inspect "runs/$id" --json > ".local/$id-inspect.json"
exit $rc
```

From the Testence worktree run the [focused comparison](review_nextdish.py).
The script with just the baseline argument runs the controls alone.

```powershell
$runs='D:/Projects/ai_rest_gid_nd058/tests_e2e/testence/runs'
uv run --no-sync python docs/audits/2026-12-21/visibility-window/review_nextdish.py "$runs/nd058-214" "$runs/nd058-219"
```

Logs are under the ignored `tests_e2e/testence/.local/nd058-<id>-*`
and run evidence under `tests_e2e/testence/runs/nd058-<id>/`. Keep raw
artifacts local. Stop only the verified Vite and uvicorn PIDs created
for this run and use `docker compose -f tests_e2e/testence/stand/compose.yaml stop`
after loading `stand/local.ps1` for the dedicated services.

Local QA from the Testence worktree used the output directory from S8-140.
Ruff passed on 420 files, mypy on 136 source files and the 14 documentation
tests passed in 0.20 s. The last full suite is recorded in [S8-141](long-waits.md).
The [next experiment](../../../ru/nextdish-observations.md#s8-143--стоимость-длинного-опроса-p0)
targets the cost of polling when a page has many rows.

```powershell
$z='D:/Projects/testence-s873/outputs/s8140-20261221'
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc142" --tb=short *> "$z/doc142.log"
```
