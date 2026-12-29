# CORE-283 · Restore an assessment without a browser draft

21 December 2026. Windows, Testence 0.1.0 at e8a0fae, Python 3.13.11,
Chromium headless, Playwright 1.62.0, Node 22.22.0. NextDish
`codex/nextdish-testence-local` at 1917be18, frontend tree da400a5d.
All NextDish paths below are under tests_e2e/testence. Scenario and claim
`training-learner.ru.core-283` in specs/learner-assessment.md.
Digest `sha256:1f6f8d48182ed82e3f4b70664e8722ceda92da9ed00a4d1e96a19aeaeffb486f`.
All 87 assertions are required, 55 UI, four independent API checks and
28 custom comparisons. The new files in NextDish are the plan,
test_learner_assessment.py, learner_assessment.py, assessment_evidence.py
and stand/{assessment_seed,probe_assessment,check_assessment}.py.
The session, control registry, PLAN.md and LEARNER.md were updated.

## S8-184 · Separate persisted state from draft recovery

[assessment.py](assessment.py) creates 22 application tables with 38
foreign keys using the [local PGlite driver](README.md). It exercises
the seed, initial snapshot and production learner service on the stored
questions and options with in-memory repository and event doubles.
The service restored the first answer, rejected a late answer, refused a
new start after the limit or before the cooldown and made no new saves
during a repeated submit. Scores were 100%, 50% with critical failure,
and 0%. All three results hid explanations. Every result still returned
correctness for both questions with visibility set to never. Whether this
information should be disclosed is an open product decision. The controls
reject explicit keys and explanations. No assurance about the visibility
of per-question marks is claimed.

The browser test clears only that attempt's two draft keys after autosave
and verifies the fresh response, the radio state and both prompt positions.
The stand test adds independent reads of the shuffled order and stored
answers. A pre-expired fourth attempt avoids a minute-long timer wait.
The SQL and service rehearsal cannot prove HTTP behavior or live persistence.

## S8-185 · Returning from a result can carry over the previous grade

The learner returned from a failed test to the program and resumed an
existing attempt. The application loaded attempt 224 but showed the
previous result, 0%, with the new timer. The expired example first showed
0:00 in back-283-185.log. With time left, active-283-185.log and
active-283-186.log showed 9:52. The last run synthetic-283-active
in active-283-187.log showed 9:51 and failed on timeout.first,
the missing .question-card h1. The separate --active reproduction retains
its failing exit. Inspect attemptResult in stores/learning.js on loadAttempt
and the result branch in AssessmentPlayer.vue. This observation uses
the real Vue application on intercepted synthetic responses. Confirm on
the isolated stand. No application changes were made.

## S8-186 · Missing interactions on a copied receipt

[attempt_actions.py](attempt_actions.py) removes each click from a separate
copy of a full successful trace and checks all plan action windows. An
initial audit incorrectly expected 32 business clicks. There are eight
for passing, nine for each failure, and four for the expired attempt.
Each of 30 omissions affected one to eight bindings. The final base and
recovery receipts each matched 55 UI bindings and detected all 30 removals
in 23 and 28 ms respectively. These times cover only the in-memory removal
loop, excluding browser and build. This local tool uses the banquet
rehearsal checker, independent of production assurance. A next experiment
should remove document reloads and individual requests separately and
require a distinct missing-evidence result for each.

## S8-187 · A clean create response can precede a leaking read

Observe both the start POST and actual browser GET before the click,
matching the main frame. Inside the same program, two returns now use
the visible button. The expired case starts in a fresh document and the
separate active case keeps previous state. Timings are descriptive on a
loaded host. The fixture and action sequence changed between iterations.

| Run suffix for synthetic-283 | Time, s | Outcome |
| --- | ---: | --- |
| base | 7.021 | 55 UI matches |
| lost | 6.963 | checked |
| reverse | 2.069 | restore |
| leak | 1.188 | pass.issued on creation |
| read-leak | 1.181 | pass.issued on subsequent GET |
| repeat | 2.727 | duplicate |
| critical | 3.191 | limit.grade |
| early | 3.702 | wait.grade |
| recovery | 4.678 | 55 UI matches |

One Vite build took 2.705 s. The suite required exactly one expected
failure per injected defect. Keep all seven when moving observation
into a framework helper. Raw logs are local and ignored.

## Reproduction and follow-up

Use fresh temporary directories when repeating the commands. The
stand-only kitchen SQL audit is separate. Run the following sequentially
from D:/Projects/ai_rest_gid_nd058/tests_e2e/testence in a disposable shell.
The active reproduction and the unavailable stand each return nonzero.

```powershell
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
$ruff='D:/Projects/testence-s873/.venv/Scripts/ruff.exe'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1'
$app='D:/Projects/ai_rest_gid/.venv/Scripts/python.exe';$env:PYTHONPATH=(Resolve-Path ../..).Path+";$pwd";$env:PYTHONUTF8='1';uv run --no-project --python $app python D:/Projects/testence-s873/docs/audits/2026-12-21/learner-cycle/assessment.py "$z/pg179" *> "$z/assessment-187.log"
Remove-Item Env:PYTHONPATH
$env:PYTHONUTF8='1';$env:PYTHONPATH="D:/Projects/testence-s873/docs/audits/2026-12-21/banquet-cycle;$pwd";uv run --no-project --python $tv python D:/Projects/testence-s873/docs/audits/2026-12-21/learner-cycle/attempt_actions.py *> "$z/attempt-187.log"
Remove-Item Env:PYTHONPATH
$env:PYTHONUTF8='1';uv run --no-project --python $tv python -m stand.probe_assessment --active *> "$z/active-283-187.log"
$env:PYTHONUTF8='1';uv run --no-project --python $tv testence plan validate specs/learner-assessment.md --json > "$z/assessment-validate.json"
uv run --no-project --python $tv python registry.py --write
uv run --no-project --python $tv python registry.py
$files=@('learner_assessment.py','test_learner_assessment.py','assessment_evidence.py','stand/assessment_seed.py','stand/team_session.py','stand/team.py','stand/probe_assessment.py','stand/check_assessment.py')
& $ruff format --check @files; & $ruff check --no-fix @files --output-format=concise; git diff --check;Get-Date -Format o
$checks=@(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py'|Sort-Object Name|ForEach-Object {"stand/"+$_.Name})
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-187 --tb=short *> "$z/harness-187.log"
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
uv @prefix python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-187 *> "$z/collect187.log"
uv @prefix testence plan prepare "specs/learner-assessment.md" --http-workers 2 --json > "$z/assessment-185-prepare.json" 2> "$z/assessment-185-prepare.log"
```

All 1199 offline harness checks passed in 7.97 s. Collected 149 tests in
5.21 s. Plan, registry, lint and formatting passed. Docker ps returned 1.
Prepare returned 3 in 22.518 s. Six of 26 project checks succeeded.
For this scenario team-fixture passed and login blocked. No live run ID
for CORE-283. The last stand attempt nd058-257 stopped before testing.
The last full run nd058-214 predates this scenario.

After successful prepare on the isolated stand, pick fresh IDs. Check
87 outcomes, then run with `--control assessment-lost-answer` before
`--` and require failure at checked. Run recovery, verify cleanup,
reproduce the active attempt and check INTL separately.

```powershell
$id='nd058-283-'+[guid]::NewGuid().ToString('N').Substring(0,8)
uv @prefix testence run --project . --run-id $id -- test_learner_assessment.py::test_learner_assessment --testence-headless --testence-browser-reuse --basetemp=".local/tmp/$id" -q --tb=short
uv @prefix testence inspect "runs/$id" --json
uv @prefix python -m stand.review_ui "runs/$id" specs/learner-assessment.md
```

Testence audit changes are local. Formatting and lint passed across
456 files, mypy checked 136 source files and 14 documentation checks
passed in 0.21 s. From the Testence worktree with the same output root,
verify with the following commands.

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle docs/audits/2026-12-21/learner-cycle
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle docs/audits/2026-12-21/learner-cycle
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc187" --tb=short *> "$z/doc187.log"
```
