# S8-177 and S8-178 · CORE-249

2026-12-21, Windows, Python 3.13.11, Testence 0.1.0 at 66af6c2,
Playwright 1.62.0, headless Chromium, Node 22.22.0. NextDish branch
`codex/nextdish-testence-local` at 1a2f57c2, frontend tree da400a5d.
All NextDish paths below are relative to tests_e2e/testence.
The scenario and claim share the ID `training-learner.ru.core-249`.
The plan digest is `sha256:7b77c1e56761ad21b2f015592145ea1425631bbefea8b2a4f306aa94034f25a8`.

## S8-177 · One application build for five authoring trials

Run the real RU entry point, stores, router and views with synthetic network
responses. Use a fresh Testence session for each trial, with a new permission
fixture, HTTP handler, WebSocket handler and document observer. Share only
the static in-memory bundle within one invocation. Compare the same sequence
with one build per variant. Both modes reuse one browser process per series.
Serial order ABBA includes build time, engine startup, trials and shutdown
inside the module. It excludes Python startup and imports.

| Series | Builds | Build seconds | Total seconds | Expected variants |
| --- | ---: | ---: | ---: | ---: |
| 1 A | 5 | 15.565 | 23.442 | 5/5 |
| 2 B | 1 | 2.545 | 10.441 | 5/5 |
| 3 B | 1 | 2.666 | 10.539 | 5/5 |
| 4 A | 5 | 12.875 | 20.674 | 5/5 |

Mean 22.058 to 10.490 seconds, down 52.4%. With build time removed,
7.838 and 7.885 seconds remain on average. This measures a local authoring
loop. It supplies no estimate for a deployed application or a six-hour suite.
Only two observations per mode. Reject reuse on any change of source,
dependencies, locale or build options, or any crossover of role or DOM state.

## S8-178 · A matching dashboard can hide an omitted visit

[learner.py](learner.py) uses the action matcher from [rehearsal.py](rehearsal.py)
and the actual in-memory steps from stand/probe_learner.py. No stored runs
are edited. The test signs in via the form. The existing click rule for login
governs eight UI bindings. Removing that click from a copy invalidates all eight.
Removing the direct visit from a copy invalidates zero. As a second check,
suppress the actual goto for one trial. The browser never requests /learning.

| Trial | Expected result | Observed |
| --- | --- | --- |
| Reader | Route returns to /dashboard | 8 UI bindings matched, route and absence checks passed |
| Granted training:learn | Link appears and opens the learner UI by direct URL | Link and empty program list present |
| Omitted goto | Reject unchanged dashboard | 8 UI bindings matched, only .route failed |
| Insert then remove learner link | Reject transient DOM exposure | 8 UI bindings matched, only .denied failed, zero remaining links |
| Recovery | New clean reader | 8 UI bindings matched, both custom checks passed |

Keep the independent checks in learner_access.py. Use navigation timing for
the original document and location for the final route. Observe added nodes
from document start. DOM insertion alone cannot prove a frame was painted.
Repeated attribute changes before observer delivery require further coverage.
The live test also checks the effective role and active module independently
with reader.py. The offline probe does not supply these API proofs.

A framework extension should declare a hard document visit between the
first and second dashboard groups. Require an engine observation tied to
the same attempt, tab, frame and new document. Never derive it from intent
text. An omitted or substituted visit should break exactly the four return
bindings even with identical visible text. Challenge with a soft transition,
a stale visit, a different path and a second tab. Retain the visible result,
the independent API checks and the transient-link control. Store only an
approved route identifier and safe comparison results. Measure overhead on
enabled and unrelated tests. This is a proposed extension for the separate
implementation branch.

## Reproduction and handoff

The local results directory is `outputs/s8155-20261221` under the Testence
worktree. Each command below runs serially. Use fresh pytest temp paths on
repeat. The following PowerShell was run from the NextDish suite.

```powershell
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
$ruff='D:/Projects/testence-s873/.venv/Scripts/ruff.exe'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1';uv run --no-project --python $tv testence plan validate specs/learner-access.md --json > "$z/learner-validate.json"
$env:PYTHONUTF8='1'
$i=0
foreach ($mode in @("A","B","B","A")){
    $i++
    $options=@()
    if($mode -eq "A"){$options=@("--rebuild")}
    $log="$z/learner-177-$i-$mode.log"
    uv run --no-project --python $tv python -m stand.probe_learner @options *> $log
    if($LASTEXITCODE){throw 'probe'}
}
$initialPath=$env:PYTHONPATH
try {
    $env:PYTHONPATH="D:/Projects/testence-s873/docs/audits/2026-12-21/banquet-cycle;$pwd"
    uv run --no-project --python $tv python -m learner *> "$z/learner-178.log"
    if($LASTEXITCODE){throw 'action review'}
} finally {
    $env:PYTHONPATH=$initialPath
}
uv run --no-project --python $tv python registry.py --write; if($LASTEXITCODE){throw "registry"}
uv run --no-project --python $tv python registry.py; if($LASTEXITCODE){throw 'registry'}
$files=@('stand/check_reader.py','stand/probe_learner.py','reader.py','learner_access.py','test_academy_reader.py','test_learner_access.py')
& $ruff format --check @files; & $ruff check --no-fix @files --output-format=concise; git diff --check;Get-Date -Format o
$checks=@(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py'|Sort-Object Name|ForEach-Object {"stand/"+$_.Name})
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-177 --tb=short *> "$z/harness-177.log"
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
uv @prefix python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-177 *> "$z/collect177.log"
uv @prefix testence plan prepare "specs/learner-access.md" --http-workers 2 --json > "$z/access-177-prepare.json" 2> "$z/access-177-prepare.log"
```

The registry and plan validated. All 1046 harness checks passed in 9.06 s,
146 tests collected in 5.44 s. The separate database audit check_kitchen.py
requires a running stand. Preparation returned 3 in 22.486 s with two
blockers among 26 checks, login and kitchen. Docker ps returned 1.
No live run ID for CORE-249. Last stand attempt nd058-257 stopped before
execution. Last full live baseline nd058-214 predates this claim. Follow
LEARNER.md for the next fresh run, learner-flash control, recovery, UI
review and CORE-244 regression. Verify all 15 assertions on the real stand.
No release, CI job or product change.

Testence documentation checks from the Testence worktree, using the same
output directory. Ruff requested formatting for learner.py on the first
pass. Formatted it and repeated the checks. All 446 files passed format and
lint, 136 source files passed mypy and 14 documentation checks passed in 0.41 s.

```powershell
uv run --no-sync ruff format docs/audits/2026-12-21/banquet-cycle/learner.py
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc177" --tb=short
```
