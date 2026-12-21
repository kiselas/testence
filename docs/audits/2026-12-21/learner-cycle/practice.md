# CORE-284 · Private evidence and review history

21 December 2026, Windows. Testence 0.1.0 at fcf43a8 on Python 3.13.11,
Chromium headless, Playwright 1.62.0, Node 22.22.0. NextDish
`codex/nextdish-testence-local` at b75e4b19 with frontend tree da400a5d.
All NextDish paths below are under tests_e2e/testence. Plan
specs/learner-practice.md, claim and scenario `training-learner.ru.core-284`.
Digest `sha256:038129fc753ad176a871d1d2040673c293f8587af37ce0dd4be1483e47d27886`.
All 74 checks are required. The 36 UI assertions, ten independent API checks
and 28 other observations are in test_learner_practice.py, learner_practice.py
and practice_evidence.py. Fixture and rehearsal files live in stand under
practice_seed, probe_practice, probe_practice_review, project_practice,
check_practice, probe_learner, team and team_session. Registration, local
control and handoff are in testence.json, PLAN.md and LEARNER.md.

## S8-188 · Check private records before testing the browser

[practice.py](practice.py) exercises the actual fixture and snapshot SQL
on 27 tables with 50 foreign keys using the [PGlite driver](README.md).
The first run failed on omitted user state flags. Explicit flags and role
timestamps fixed setup. The exercise creates distinct profiles for an
employee, a peer and the assigned mentor. It inserts synthetic submissions,
files, decisions and outbox records separately from the service. Reads
detect a duplicate approval and deletion of the first review. Rollback
restores the original state. Both extra employees are deactivated.

## S8-189–191 · Observe transmitted files beyond request metadata

The first synthetic replay timed out on the first valid submission.
Intercepted multipart data contained the expected file name, checklist
and comment. The 424-byte body exposed by Playwright omitted the file
content. This is a measurement on this transport, not proof of missing
bytes at a server. The isolated Vue probe now observes FormData when the
real XMLHttpRequest sends it and forwards the unchanged call. It compares
the name, MIME type and size, plus the content of small samples. It never
reads the entire oversized file into the page for a diagnostic. The live
test compares downloaded bytes separately and does not inject this observer.

The application service rejected an unsupported MIME type, the inert
test marker and a file one byte over 50 MiB. It stored two accepted files
in a temporary LocalPrivateTrainingStorage. After both decisions the
original bytes could still be read. The duplicate approval was rejected
and the completion method called once. Repository, access, event publisher
and learner completion are doubles. Actual authorization, HTTP limits,
outbox persistence and account cleanup still need the isolated stand.

The service returns attempts_used=2 and only latest_submission with
the second decision. In Chromium, the first decision is absent after
acceptance. The final history assertion failed on synthetic-284-base
and synthetic-284-recovery. Both reach all 36 UI bindings. No green
end-to-end result is claimed. The other employee controls fail exactly
at mime.denied, first.sent, reason and final.attempt. The mentor UI
separately opens the work drawer, checks the link and comment, selects
a decision, submits and verifies that the queue clears. Altering the work
or decision failed at first.drawer or first.review. The reviewer probe
uses a distinct synthetic browser session and cannot prove live role grants.

## S8-192–193 · Does removing an upload invalidate its visible result?

The current UI action policy accepts click and fill. Its index has no
upload operation. Removing each of five uploads separately from a copy
of a complete employee trace left all the existing action windows valid.
This describes a missing check in the policy. The application test still
requires a real upload, selected file, browser response and external reads.

[practice_actions.py](practice_actions.py) compares unmodified Testence
with a local prototype on synthetic receipts. The prototype calls the
actual engine once with normal capability checks and a distinct producer.
It records dispatch state without passing paths or file bytes into operation
metadata. It pairs successful spans by worker, test and attempt, then
requires one upload between the relevant earlier UI observation and each
file name. The actual engine, target, successful return and unweakened
start are mandatory. These observations cannot attest server persistence.
This prototype never rewrites an existing run or changes CI policy.

Five deletions and 40 independent changes to the worker, test, attempt,
target, operation, weakening, end status and dispatch were detected on
each of two receipts. The loops took 18.38 and 18.03 ms. Those values
measure in-memory control checks only. The history defect remained visible
in all four replays. Next validate authenticated downloads, filenames with
private data, a failed chooser and canceled selections before considering
a production action rule. In particular, keep the visible result and fresh
download proof mandatory even when an upload returns successfully.

## S8-194 · Share one build between two isolated role rehearsals

Four sequential CLI launches on a loaded host, in ABBA order. Each
launch created a new application service projection, passed a separate
deep copy to each role and checked for changes afterwards. Each role
started a separate engine. The shared variant built Vite once inside
the command and passed the resulting assets to both engines. No asset
cache survives the command. Timing starts before projection and ends
after both engine shutdowns, excluding initial Python imports.

| Order | Mode | Builds, s | Ten trials, s |
| --- | --- | --- | ---: |
| 1 | split | 2.813 + 2.480 | 38.710 |
| 2 | shared | 2.359 | 35.894 |
| 3 | shared | 2.546 | 35.643 |
| 4 | split | 2.510 + 2.724 | 38.601 |

The two pairs saved 7.27% and 7.66%, or 2.887 seconds on average
(7.47%). All six controlled failures and the missing history on initial
and recovery paths remained detectable in every series. The command
returned 1 on each missing history result. These are local authoring
measurements, with no speed estimate for live pytest replay. Keep the
separate build mode as a control. Next measure the same lifecycle on
more pairs of roles and reject any leaked state or changed outcome.

## Commands, local evidence and handoff

From D:/Projects/ai_rest_gid_nd058/tests_e2e/testence in a disposable
shell. Use a fresh pytest temp directory on repeat. The local kitchen
SQL check is a separate stand audit. Employee, upload audit and paired
commands intentionally propagate the history failure. The first
observation of missing file bytes is in probe-284-190.log.

```powershell
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
$ruff='D:/Projects/testence-s873/.venv/Scripts/ruff.exe'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$app='D:/Projects/ai_rest_gid/.venv/Scripts/python.exe';$env:PYTHONPATH=(Resolve-Path ../..).Path+";$pwd";$env:PYTHONUTF8='1';uv run --no-project --python $app python D:/Projects/testence-s873/docs/audits/2026-12-21/learner-cycle/practice.py "$z/pg179" *> "$z/practice-193.log"
$app='D:/Projects/ai_rest_gid/.venv/Scripts/python.exe';$env:PYTHONPATH=(Resolve-Path ../..).Path+";$pwd";$env:PYTHONUTF8='1';uv run --no-project --python $app python -m stand.project_practice > "$z/project-284-192.json" 2> "$z/project-284-192.log"
Remove-Item Env:PYTHONPATH
$env:PYTHONUTF8='1';$env:PYTHONPATH="D:/Projects/testence-s873/docs/audits/2026-12-21/banquet-cycle;$pwd";uv run --no-project --python $tv python D:/Projects/testence-s873/docs/audits/2026-12-21/learner-cycle/practice_actions.py "$z/project-284-192.json" *> "$z/practice-uploads-192.log"
Remove-Item Env:PYTHONPATH
$env:PYTHONUTF8='1';uv run --no-project --python $tv python -m stand.probe_practice --app-python D:/Projects/ai_rest_gid/.venv/Scripts/python.exe *> "$z/probe-284-193.log"
$env:PYTHONUTF8='1';uv run --no-project --python $tv python -m stand.probe_practice_review --app-python D:/Projects/ai_rest_gid/.venv/Scripts/python.exe *> "$z/mentor-284-192.log"
$env:PYTHONUTF8='1';uv run --no-project --python $tv python -m stand.probe_practice_review --app-python D:/Projects/ai_rest_gid/.venv/Scripts/python.exe --pair split *> "$z/pair-284-194-1-split.log"
$env:PYTHONUTF8='1';uv run --no-project --python $tv python -m stand.probe_practice_review --app-python D:/Projects/ai_rest_gid/.venv/Scripts/python.exe --pair shared *> "$z/pair-284-194-2-shared.log"
$env:PYTHONUTF8='1';uv run --no-project --python $tv python -m stand.probe_practice_review --app-python D:/Projects/ai_rest_gid/.venv/Scripts/python.exe --pair shared *> "$z/pair-284-194-3-shared.log"
$env:PYTHONUTF8='1';uv run --no-project --python $tv python -m stand.probe_practice_review --app-python D:/Projects/ai_rest_gid/.venv/Scripts/python.exe --pair split *> "$z/pair-284-194-4-split.log"
$env:PYTHONUTF8='1';uv run --no-project --python $tv testence plan validate specs/learner-practice.md --json > "$z/practice-validate.json"
uv run --no-project --python $tv python registry.py --write
uv run --no-project --python $tv python registry.py
$files=@('learner_practice.py','test_learner_practice.py','practice_evidence.py','stand/practice_seed.py','stand/team_session.py','stand/team.py','stand/probe_practice.py','stand/probe_practice_review.py','stand/probe_learner.py','stand/project_practice.py','stand/check_practice.py')
& $ruff format --check @files; & $ruff check --no-fix @files --output-format=concise; git diff --check;Get-Date -Format o
$checks=@(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py'|Sort-Object Name|ForEach-Object {"stand/"+$_.Name})
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-194 --tb=short *> "$z/harness-194.log"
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
uv @prefix python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-194 *> "$z/collect194.log"
uv @prefix testence plan prepare "specs/learner-practice.md" --http-workers 2 --json > "$z/practice-192-prepare.json" 2> "$z/practice-192-prepare.log"
```

All 1252 offline harness checks passed in 8.39 s, 150 browser tests
collected in 4.98 s. Registry, plan, format and lint passed.
Docker ps returned 1 and prepare returned 3 after 22.531 s.
Six of 26 project checks succeeded. For this scenario team-fixture
succeeded and login blocked. The last full run nd058-214 predates the
scenario. No live ID for CORE-284. Last stand attempt nd058-257 stopped
before running any tests.

After successful prepare on the isolated stand, pick fresh IDs and
inspect all 74 outcomes. Verify the four roles, assignment, storage
and cleanup. Run again with `--control practice-wrong-review` before
`--` and check for the new reason failure, even when history is already
red. Report unreached assertions, then run recovery and check INTL.

```powershell
$id='nd058-284-'+[guid]::NewGuid().ToString('N').Substring(0,8)
uv @prefix testence run --project . --run-id $id -- test_learner_practice.py::test_learner_practice --testence-headless --testence-browser-reuse --basetemp=".local/tmp/$id" -q --tb=short
uv @prefix testence inspect "runs/$id" --json
uv @prefix python -m stand.review_ui "runs/$id" specs/learner-practice.md
```

The upload prototype is an audit experiment in a separate process.
No core package, public API or release changed. Format and lint passed
for 459 files, mypy checked 136 source files and the 14 documentation
tests passed in 0.26 s. Testence verification from its own worktree
uses the same output root.

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle docs/audits/2026-12-21/learner-cycle
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle docs/audits/2026-12-21/learner-cycle
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc194" --tb=short *> "$z/doc194.log"
```
