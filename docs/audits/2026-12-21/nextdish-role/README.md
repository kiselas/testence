# S8-139 · First and later role snapshots on the NextDish owner screen

Follow-up to the [synthetic click probe](../../2026-12-20/click-phases/README.md).
The local stand is the RU NextDish worktree at `105681f7` with app base
`04f436f9`. Testence `5c3328f`, Windows, CPython 3.13.11, pytest 9.1.1,
Playwright 1.62.0, headless Chromium. One worker, browser reuse, isolated
contexts. No release, CI run or product changes.

## Measurement boundary

Run both complete menu modules in the same order. Keep the known failure
in CORE-041. Use the existing owner flows, including login through the UI,
visible results, fresh reads, and cleanup. The [pytest probe](nd_role_probe.py)
runs only when explicitly loaded and requires the ND-058 loopback origin.
It opens a Chromium DevTools session for each tab opened by the
test and increments an independent counter on main-frame document commits. A client
route change by itself does not reset that counter. It does not collect
URLs, DOM content, form inputs or cookies.

For each click, measure wall time inside the DSL call and the nested
`element_fingerprint` call. Track earlier role fingerprints and all uses of
`Locator.evaluate_all` inside fingerprinting, including other operations
such as checks and fills. A prior evaluation is a proxy for earlier use
of this code path. It cannot prove Playwright's internal initialization state.
The setup, CDP session, instrumentation and host load may affect timings.
Neither run measures the effect of removing any work.

The [review](review.py) requires a clean diagnostic comparison of all
bound outcomes and expected values. It checks UI step binding, execution,
step targets, dispatch and post-click fingerprints separately. Join by
case, variant, attempt, proof and step within each serial ledger. Across
runs use case, variant and step, since attempt identities are run-specific.
A missing or repeated row, an observation from a different proof and
flipped fingerprint presence, a collapsed tab number and an unstable
document are negative controls. Failure to match
diagnostics must be investigated before accepting a speed claim.

## Results

The baseline nd058-215 and instrumented nd058-217 each ran 23 variants,
22 verified and one violated. Both exited 1. In both runs the first
failure was `menu-admin.ru.core-041.tag` (UI, event 569), followed by
`menu-admin.ru.core-041.published` (API, event 575) for the same claim
`menu-admin.ru.core-041`. Every required assertion was reached, including
67 bound UI checks, 19 API checks and 11 custom checks. Both runs had
660 steps with identical recorded targets, operations and statuses.
All 139 post-click fingerprints agreed, including 20 absent snapshots.

The initial single-tab probe **failed** in nd058-216. It stopped the
storefront interaction at CORE-041 step s27 (step end 568) and six
other variants. Only 128 click samples were recorded. Discard these
timings. The revised probe keeps independent document and evaluation
counters for every page and detaches on teardown. The review matches
tab ordinals against the storefront entry and exit steps independently.
129 clicks were on the owner page and 10 on secondary pages. It rejected
all six corrupted traces. No actions were retried within a test.

**Exact comparison still exits 1.** Seven recorded expectations differ.
The [separate ID audit](check_ids.py) checks that each of the seven fresh
API results equals its own expected value, then checks the specific fields
that changed. These are dish IDs in 043 and 063, category IDs in 053/054
and tag keys in 060/061. Both 063 observations refer to the same dish ID
within each run. Price, category, tag and public ID mutations were rejected.
No expectations were rewritten or excluded from the comparison. The pair
cannot support a speedup claim. Run duration was 71.043 s vs 80.911 s.

### Measurements within nd058-217

Times are milliseconds. p95 uses nearest rank. Click time includes the
nested fingerprint measurement. Engine and DSL intervals overlap.

| Click group | n | Fingerprint median | p95 | Sum | Total click time |
| --- | ---: | ---: | ---: | ---: | ---: |
| All | 139 | 7.109 | 11.457 | 991.27 | 10927.39 |
| CSS | 54 | 5.911 | 10.051 | 328.12 | 3047.73 |
| Role | 85 | 7.483 | 12.464 | 663.15 | 7879.66 |
| First role after another selector evaluation | 2 | 8.860 | 8.953 | 17.72 | 213.64 |
| Later role | 83 | 7.375 | 12.464 | 645.43 | 7666.01 |
| Role with no post-click match | 18 | 9.836 | 13.670 | 179.73 | 1357.63 |
| Secondary tab, all selectors | 10 | 5.898 | 10.978 | 67.94 | 515.78 |

No role click was the first fingerprint using evaluate_all in its document.
No main-frame document commit was observed during a click. The role
fingerprint share was 8.42% of measured role click time, far below the
synthetic fresh-page share of 41.44%. Keep the post-action snapshot.

The next experiment S8-140 should measure successful visibility waits.
The two runs recorded 115 successful expect_visible calls at 19323.5 and
21764.3 ms and 62 expect_hidden calls at 6770.5 and 7283.0 ms.
One failed expect_text accounted for 10002.1 and 10009.2 ms separately.
Distinguish time until the UI is ready from Playwright detection delay.
Check late rendering, a brief transient, duplicate matches, detachment,
blocked rendering and trace mode under the original deadline.

## Reproduction on a disposable stand

Only use the isolated NextDish checkout without a project .env and with
its local synthetic database. The setup command was run once from
`D:/Projects/ai_rest_gid_nd058` after finding its containers stopped.

```powershell
pwsh -NoProfile -File tests_e2e/testence/stand/start.ps1 -AppPython D:/Projects/ai_rest_gid/.venv/Scripts/python.exe
```

For each run, start a fresh PowerShell in that worktree and select
unused IDs and output directories. For the original pair use 215 then
217. The login gate waits for the real local rate limit. For new IDs also change the probe condition. Keep the captured
nonzero exit code of the known failure. Check the summaries before
running the comparison.

```powershell
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
$env:TESTENCE_DEBUG_PORT='0'
$id='nd058-215'
$app=(Get-Location).Path
Set-Location tests_e2e/testence
$env:PYTHONUTF8='1'
$env:TEMP=(Resolve-Path .local/tmp).Path
$env:TMP=$env:TEMP
. ./stand/credentials.ps1 -AppRoot $app -RunnerPython $tv
$ErrorActionPreference='Stop'
$pfx=@('run','--no-project','--python',$tv)
$env:ND058_RUN_ID=$id
if ((Test-Path "runs/$id") -or (Test-Path ".local/tmp/$id")) { throw 'used ID' }
uv run --no-project --python $env:ND058_APP_PYTHON python -m stand.login_window *> ".local/$id-window.log"
if ($LASTEXITCODE) {throw 'login window'}
uv @pfx python registry.py --registry "$app/docs/testcases/suites" --prepare ".local/preflight/$id" --http-workers 1 --read-only *> ".local/$id-prep.log"
if ($LASTEXITCODE) {throw 'preflight'}
if ($id -eq 'nd058-217') {
    $env:PYTHONPATH='D:/Projects/testence-s873/docs/audits/2026-12-21/nextdish-role'
    $env:PYTEST_ADDOPTS='-p nd_role_probe'
    $env:ND_ROLE_TRACE=(Join-Path $env:TEMP "$id-role.jsonl")
}
uv @pfx testence run --project . --run-id $id -- test_menu_admin.py test_menu_tags.py --testence-headless --testence-browser-reuse --basetemp=".local/tmp/$id" -q --tb=short --durations=4 *> ".local/$id-replay.log"
$rc=$LASTEXITCODE
Remove-Item -LiteralPath Env:PYTEST_ADDOPTS -ErrorAction SilentlyContinue
uv @pfx testence inspect "runs/$id" --json > ".local/$id-inspect.json"
exit $rc
```

From `tests_e2e/testence` with the same runner, after both processes exit, run the comparison.

```powershell
$review="D:/Projects/testence-s873/docs/audits/2026-12-21/nextdish-role/review.py"
uv run --no-project --python $tv python $review runs/nd058-215 runs/nd058-217 .local/tmp/nd058-217-role.jsonl *> .local/nd058-217-review.log
uv run --no-project --python $tv python D:/Projects/testence-s873/docs/audits/2026-12-21/nextdish-role/check_ids.py runs/nd058-215 runs/nd058-217 *> .local/nd058-217-id-check.log
```

The rejected first probe ran with ID 216 using the same two modules.
Raw artifacts stay in the local run directories and ignored .local tree.
After collecting both ledgers the new Vite and uvicorn processes were
stopped by verified PID. The three dedicated services were stopped with
`docker compose -f tests_e2e/testence/stand/compose.yaml stop`.
The application's checkout was left clean.

The probe and analysis scripts live outside the runtime. In the Testence
worktree, Ruff passed on 420 files, mypy on 136 and 14 documentation
tests passed in 0.42 s. The last full runtime suite is recorded in
[S8-138](../../2026-12-20/ledger-prefix/README.md).

```powershell
$z='D:/Projects/testence-s873/outputs/s8118-field-20261220'
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-20/ledger-prefix docs/audits/2026-12-20/click-phases docs/audits/2026-12-21/nextdish-role
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-20/ledger-prefix docs/audits/2026-12-20/click-phases docs/audits/2026-12-21/nextdish-role
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc139" --tb=short *> "$z/doc139.log"
```
