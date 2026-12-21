# CORE-248 · Preserving learner history after module expiry

2026-12-21. Windows, Python 3.13.11 for Testence 0.1.0 at 6b28886,
Playwright 1.62.0, Chromium headless, Node 22.22.0. NextDish
`codex/nextdish-testence-local` at 24d9e9e7, frontend tree da400a5d.
All application changes are in tests_e2e/testence. See LEARNER.md for the
fixture and stand procedure. Claim and scenario `training-learner.ru.core-248`
have plan digest `sha256:a83e72c47eb9676c229cf9a03b29062673cf91c19b7a5d28456b4c7cdf84949c`.

## S8-179 · Test the historical fixture without a running stand

[seed.py](seed.py) compiles 15 PostgreSQL tables from the application model.
It includes all 24 foreign keys whose targets are in this subset, supplies
serial IDs for the audit base and creates synthetic parent records. It calls
the actual stand/learner_seed.py setup and history queries through
[memory.mjs](memory.mjs). No listener, persistent database or application
credentials. The employee has one completed program with an acknowledgement
recorded before expiry. The fixture takes three SQL calls after team setup.

Each mutation starts from a verified independent read. Move expiry forward
or before the completion, archive the employee profile, change or remove
the acknowledgement, change the item status, shift the timestamp one second,
or insert another assignment. Require the precise changed facts and restore
the original snapshot after rolling back each mutation. Distinct ID ranges
across tables make swapped keys detectable. Rebuilding the schema resets
the enrollment sequence every time. Rolling back data retains increasing
IDs, so the shared schema trial requires eight distinct enrollment IDs and
zero remaining enrollment rows after each rollback.

Compare rebuilding all tables and parent rows for each example (A) with
creating them once per group (B). Both modes run the same eight mutations
on one SQL connection. Each process warms up with one extra-assignment
example before measuring. Wall seconds include schema setup, fixture,
checks and rollback, excluding imports and engine startup.

| Run | A first | B first | B second | A second | Reduction in mean |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.9044 | 0.2561 | 0.2562 | 0.7934 | 69.8% |
| 2 | 0.7991 | 0.2562 | 0.2366 | 0.7298 | 67.8% |

All 64 measured examples and their recoveries met expectations. The second
run after formatting is retained in seed-179.log. The first receipt is the
table above. This result is limited to authoring on a single connection.
A live service using independent connections must see committed fixtures.
It also needs a dedicated cleanup check. This audit does not test the actual
migrations, team creation, authentication, browser-to-API integration or
database cleanup of the running service.

PGlite 0.3.15 in the ignored output directory, Apache-2.0. License SHA-256
`A6CBA85BC92E0CFF7A450B1D873C0EAA2E9FC96BF472DF0247A26BEC77BF3FF9`.
npm integrity `sha512-Cj++n1Mekf9ETfdc16TlDi+cDDQF0W7EcbyRHYOAeZdsAe8M/FJg18itDTSwyHfar2WIezawM9o0EKaRGVKygQ==`.

## S8-180 · Empty lists and a repeated dashboard

The local Vue rehearsal uses real UI actions and isolated synthetic
transport. The initial and recovery trials matched all 18 UI bindings.
The application test also requires four API and seven custom checks.
No live assurance is inferred from this rehearsal.

| Fault | Failed assertion only | Seconds |
| --- | --- | ---: |
| Unexpected learner link | absent | 0.728 |
| Extra assignment beside the zero count and empty message | cards | 1.032 |
| Completion count lost | completed | 5.492 |
| Wrong statement with unchanged 100% progress | statement | 5.885 |
| Enabled confirmation with unchanged accepted text | readonly | 5.818 |

Total 25.316 s including 2.501 s build, clean trial 3.906 s including build,
recovery 1.502 s. Three wrong positive expectations consumed most of their
4.5 s wait windows. Keep the full wait contract for live runs. Measure
shared deadlines only across independent expectations on the same screen.

[return_step.py](return_step.py) repeated the seven trials. Removing the
return click in a synthetic event copy invalidated exactly returned and
still. Removing the login invalidated all 18 bindings. Replacing the return
proofs with API data or failed outcomes rejected all four substitutions
on both clean trials. CORE-249 retained all eight bindings and rejected
the omitted document visit and transient link via route and denied.

## Commands and receipts

From D:/Projects/ai_rest_gid_nd058/tests_e2e/testence, using separate
PowerShell processes for the SQL and Testence sections. Choose fresh pytest
temp paths on repeat. All logs and local dependencies stay under the ignored
output directory. No CI/CD job or release.

```powershell
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$p="$z/pg179"
if(!(Test-Path $p)){New-Item -ItemType Directory -Path $p|Out-Null}
Push-Location $p
try {
    npm install --prefix $p --no-audit --no-fund --ignore-scripts --fetch-retries=1 --fetch-timeout=18000 --save-exact @electric-sql/pglite@0.3.15
} finally {Pop-Location}
$app='D:/Projects/ai_rest_gid/.venv/Scripts/python.exe';$env:PYTHONPATH=(Resolve-Path ../..).Path+";$pwd";$env:PYTHONUTF8='1';
uv run --no-project --python $app python D:/Projects/testence-s873/docs/audits/2026-12-21/learner-cycle/seed.py "$z/pg179" *> "$z/seed-179.log"
```

```powershell
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
$ruff='D:/Projects/testence-s873/.venv/Scripts/ruff.exe'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1';uv run --no-project --python $tv testence plan validate specs/learner-history.md --json > "$z/history-validate.json"
uv run --no-project --python $tv python -m stand.probe_history *> "$z/probe-248-179.log"
uv run --no-project --python $tv python registry.py --write; if($LASTEXITCODE){throw "registry"}
uv run --no-project --python $tv python registry.py; if($LASTEXITCODE){throw 'registry'}
$files=@('learner_history.py','test_learner_history.py','stand/learner_seed.py','stand/team.py','stand/team_session.py','owner.py','learner_access.py','stand/probe_learner.py','stand/probe_history.py','stand/check_learner_history.py')
& $ruff format --check @files; & $ruff check --no-fix @files --output-format=concise; git diff --check;Get-Date -Format o
$checks=@(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py'|Sort-Object Name|ForEach-Object {"stand/"+$_.Name})
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-179 --tb=short *> "$z/harness-179.log"
$ErrorActionPreference='Stop'
$q=(Get-Location).Path
. ./stand/local.ps1
Set-Location $q
$env:PYTHONUTF8='1'
$env:TEMP=(Resolve-Path .local/tmp).Path
$env:TMP=$env:TEMP
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$prefix=@("run","--no-project","--python",$tv)
uv @prefix python -c "from stand.readiness_scope import validate; from testence.config import Settings;from pathlib import Path; s=Settings.load(Path.cwd());validate(s.base_url,tuple(s.extra['readiness']['checks']))"
if($LASTEXITCODE){throw 'readiness scope'}
uv @prefix python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-179 *> "$z/collect179.log"
uv @prefix testence plan prepare "specs/learner-history.md" --http-workers 2 --json > "$z/history-179-prepare.json" 2> "$z/history-179-prepare.log"
```

Run the following separately in the suite with the same z, tv, TEMP, TMP
and TESTENCE_DEBUG_PORT, without loading the local stand environment.

```powershell
$env:PYTHONUTF8='1';$env:PYTHONPATH="D:/Projects/testence-s873/docs/audits/2026-12-21/banquet-cycle;$pwd";uv run --no-project --python $tv python D:/Projects/testence-s873/docs/audits/2026-12-21/learner-cycle/return_step.py *> "$z/learner-180.log"
uv run --no-project --python $tv python -m learner *> "$z/learner-179-regression.log"
```

Registry and plan validated. All 1093 offline harness checks passed in 7.70 s,
including 47 new negative cases. Collected 147 scenarios in 4.77 s.
check_kitchen.py requires a live database. Prepare returned 3 after
22.474 s, login blocked among 26 checks. Docker ps returned 1. No live
CORE-248 ID. Last stand attempt nd058-257 stopped before testing, last
full run nd058-214 predates this claim. Next run after restoring the stand
and preparing the plan, using a fresh ID from the suite with the local
environment loaded, then review and repeat with learner-phantom and recovery.

```powershell
$id='nd058-258'
uv @prefix testence run --project . --run-id $id -- test_learner_history.py::test_learner_history --testence-headless --testence-browser-reuse --basetemp=".local/tmp/$id" -q --tb=short
uv @prefix testence inspect "runs/$id" --json
uv @prefix python -m stand.review_ui "runs/$id" specs/learner-history.md
```

In the Testence worktree, Ruff format and lint passed on 449 files.
Mypy checked 136 source files. Documentation regression passed 14 checks
in 0.23 s. The changes here are limited to the audit and roadmaps.

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle docs/audits/2026-12-21/learner-cycle
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle docs/audits/2026-12-21/learner-cycle
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc180" --tb=short *> "$z/doc180.log"
```
