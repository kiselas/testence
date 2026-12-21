# CORE-282 · Follow the required step through a reload

21 December 2026. Windows, Testence 0.1.0 at fa20ace on Python 3.13.11,
Chromium headless, Playwright 1.62.0, Node 22.22.0. NextDish
`codex/nextdish-testence-local` at 02644710. Application frontend tree
da400a5d. All NextDish paths below are under tests_e2e/testence.
The scenario and claim share `training-learner.ru.core-282`.
Final plan digest
`sha256:7a0014e1f11bfb2cc45bae501472a36dcdb6c7d521d4bc1b53a2a1d8b416a2b0`.
All 82 checks are required, with 56 UI, 10 API and 16 custom observations.

## S8-181 · Validate the seed and separate credit from a click

[course.py](course.py) uses the [same PGlite driver](README.md) on 22
model tables with 36 foreign keys. A first pass found a missing timestamp
in the course version INSERT. The corrected SQL creates one completed item,
an in-progress course and one completed introductory lesson. The second lesson
requires reading, checking both entries and a correct inline answer. The
optional reference must remain outside the set of credited blocks.

Using the stored payloads, the production block validator accepted three
valid actions and rejected six invalid ones. The learner projection removed
the answer key and explanation without changing their source. A separate
call sequence used the production service with in-memory repository and
publisher doubles. It rejected the wrong answer and early finish, preserved
accepted blocks and completion timestamps, and published one lesson and one
program completion across two final submissions. This tests the service
logic independently of HTTP, SQLAlchemy persistence and outbox delivery.

The live test uses an independent read of the server plus DB snapshots.
It watches only the browser's progress writes on the main frame. Compare
five ordered bodies in memory, retaining comparison flags and response
statuses 200, 200, 422, 200, 200. Separate API contract checks cannot supply
page events. UI action and result bindings remain necessary. Page events
alone cannot distinguish every script-generated request from a user action.

## S8-182 · Variant and evidence checks

The [action audit](actions.py) runs the actual Vue components against a
strict synthetic transport. The correct runs matched 56 UI results before
and after three negative controls. The answer key leak failed payload,
the absent checklist label after reload failed reload.list and a false
remaining count failed uncredited. The five trials took 4.899 s including
the 2.568 s build, 0.947 s, 6.301 s, 5.913 s and 2.314 s respectively.

In copies of both clean traces, removing the menu click invalidated the
six menu-bound observations. Removing only the first submission invalidated
24 observations including the error, reload and mobile state. Removing
only the second invalidated answered, skipped and ready. Group cascades
by the missing action in reports and preserve all individual outcomes.
The application harness added 43 focused checks including omitted,
extra, reordered and wrong-frame writes, mixed types, stale progress,
missing events and substituted IDs.

The separate stand/probe_next_step.py command exits **1**. On the real
Vue application with TrainingLearnerService projections from synthetic
repository rows, the service recommends course 87 in all four cases.
The default and recovery cases opened 87, as did a case with optional
item 89 after the course. With optional item 85 before the required
course, the click opened 85 and showed the optional heading. Reproduced
both before and after the menu change. MyLearning.vue passes the enrollment
to the player. LearningPlayer.vue uses the first available or in-progress
item if there is no explicit selection. See LEARNER.md for the strict
reproduction. This finding still needs a live stand check.

## S8-183 · Menu visit cost

[menu.py](menu.py) compares a full document visit (A) with the actual
employee menu link (B). Each trial uses a new browser session and the same
synthetic Vue bundle. Exclude one warm-up. Measure from the visible dashboard
through the same seven observations. Require the /learning route, both
fresh reads and the expected navigation type. The count excludes bundle
assets. No timeouts or observations were removed.

| Order | A ms | B ms |
| --- | ---: | ---: |
| AB | 354.99 | 178.10 |
| BA | 359.94 | 178.37 |
| BA | 340.46 | 171.24 |
| AB | 315.09 | 157.45 |
| Mean | 342.62 | 171.29 |

Mean saving 171.33 ms, 50.0% for this local operation. Non-bundle requests
dropped from ten to two. The complete entry trial including session reset
and sign-in averaged 1.017 s and 0.838 s. This sample covers synthetic
transport in a single process. Do not extrapolate it to a deployed suite.
The final plan requires the actual menu click. Keep the explicit reload
and new mobile document. Do not use the shortcut for direct-link claims.

## Reproduce

From D:/Projects/ai_rest_gid_nd058/tests_e2e/testence. Run the sections
sequentially in separate PowerShell processes. Use the local PGlite
installation documented in [the history audit](README.md).
Reuse the following preamble for each section.

```powershell
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
$ruff='D:/Projects/testence-s873/.venv/Scripts/ruff.exe'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1'
```

```powershell
$app='D:/Projects/ai_rest_gid/.venv/Scripts/python.exe';$env:PYTHONPATH=(Resolve-Path ../..).Path+";$pwd";$env:PYTHONUTF8='1';
uv run --no-project --python $app python D:/Projects/testence-s873/docs/audits/2026-12-21/learner-cycle/course.py "$z/pg179" *> "$z/course-181.log"
uv run --no-project --python $app python D:/Projects/testence-s873/docs/audits/2026-12-21/learner-cycle/seed.py "$z/pg179" *> "$z/seed-183-regression.log"
```

```powershell
$env:PYTHONUTF8='1';$env:PYTHONPATH="D:/Projects/testence-s873/docs/audits/2026-12-21/banquet-cycle;$pwd";uv run --no-project --python $tv python D:/Projects/testence-s873/docs/audits/2026-12-21/learner-cycle/actions.py *> "$z/learner-182.log"
uv run --no-project --python $tv python D:/Projects/testence-s873/docs/audits/2026-12-21/learner-cycle/menu.py *> "$z/learner-183.log"
```

```powershell
uv run --no-project --python $tv python -m stand.probe_next_step --app-python D:/Projects/ai_rest_gid/.venv/Scripts/python.exe *> "$z/probe-next-183-service.log"
```

```powershell
$env:PYTHONUTF8='1';uv run --no-project --python $tv testence plan validate specs/learner-resume.md --json > "$z/resume-validate.json"
uv run --no-project --python $tv python registry.py --write; if($LASTEXITCODE){throw "registry"}
uv run --no-project --python $tv python registry.py; if($LASTEXITCODE){throw 'registry'}
$files=@('learner_resume.py','test_learner_resume.py','resume_evidence.py','stand/resume_seed.py','stand/team_session.py','stand/team.py','stand/probe_resume.py','stand/check_resume.py','stand/project_step.py','stand/probe_next_step.py')
& $ruff format --check @files; & $ruff check --no-fix @files --output-format=concise; git diff --check;Get-Date -Format o
$checks=@(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py'|Sort-Object Name|ForEach-Object {"stand/"+$_.Name})
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-183 --tb=short *> "$z/harness-183.log"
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
uv @prefix python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-183 *> "$z/collect183.log"
uv @prefix testence plan prepare "specs/learner-resume.md" --http-workers 2 --json > "$z/resume-183-prepare.json" 2> "$z/resume-183-prepare.log"
```

Use new temp directories on repeat. All 1136 offline harness checks passed
in 7.77 s. The separate kitchen SQL audit requires the stand. Collected
148 tests in 5.23 s. The CORE-248 SQL regression passed all four groups of
eight mutations. Registry and plan validated after shortening a scenario
title to the schema limit. Docker ps returned 1 and prepare returned 3
after 22.532 s with login blocked among 26 checks. Last stand attempt
nd058-257 stopped before testing. The last full run nd058-214 predates
this scenario. No live run ID for CORE-282.

Next on the isolated stand after successful prepare, choose fresh IDs,
check all 82 outcomes including the real outbox, then repeat with
`--control resume-missing-mark` before `--` and expect only reload.list
to fail. Follow with recovery, cleanup verification and the optional-first
variant. INTL remains open.

```powershell
$id='nd058-258'
uv @prefix testence run --project . --run-id $id -- test_learner_resume.py::test_learner_resume --testence-headless --testence-browser-reuse --basetemp=".local/tmp/$id" -q --tb=short
uv @prefix testence inspect "runs/$id" --json
uv @prefix python -m stand.review_ui "runs/$id" specs/learner-resume.md
```

In the Testence worktree the changes are limited to audit tools and
documentation. Format and lint passed for 453 files, mypy for 136 source
files and the documentation regression passed 14 checks in 0.24 s.

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle docs/audits/2026-12-21/learner-cycle
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle docs/audits/2026-12-21/learner-cycle
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc183" --tb=short *> "$z/doc183.log"
```
