# S8-152 · Fresh frontend build on the local NextDish menu

Use the optional build for repeated menu runs on a fixed revision.
Keep development mode as the default. No runner, polling, selector,
context sharing or application change. The speedup belongs to this
stand and this slice of 23 scenarios. We have no measured improvement
for the whole 134-case suite, the four-worker customer run or CI.

| nd058 | mode | login wait (s) | gate including wait (s) | pytest (s) | navigation or click plus heading (ms) | p95 (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 230 | dev | 141.434 | 171.04 | 63.37 | 22078.0 | 934.9 |
| 231 | built | 147.915 | 177.03 | 53.27 | 13298.6 | 503.8 |
| 232 | built | 236.337 | 266.06 | 52.52 | 12979.5 | 496.3 |
| 233 | dev | 168.601 | 198.09 | 71.15 | 25888.3 | 1241.3 |

Pytest saved 10.10 s and 18.63 s in opposite orders. Mean 67.260 to
52.895 s (−21.36%). The measured build cost 6.115 s from Node launch
through index validation. Charging it once for the two runs gives
134.520 to 111.905 s (−16.81%). Charging it on every run gives
59.010 s per built run (−12.27%), a model with a single build sample.

**Including the gate**, development took 503.65 s and preview took
555.00 s including one build. The login waits alone differed by 74.217 s.
These totals exclude service restarts and shutdown. Prior login activity,
variable host load and fresh service processes confound end-to-end timing.
The last development run was slower than the first. Two pairs on one
host do not establish the size of the effect elsewhere.

## Where the time went

All 31 matched two-step intervals improved in each order. Total ledger
time fell from 47,966.3 to 26,278.1 ms (−45.22%), pooled p95 from
1,004.6 to 502.7 ms. The 42 direct entries account for 34,876.1 to
18,407.6 ms, four form logins for 2,820.3 to 1,781.6 ms and 16 guest
tabs for 10,269.9 to 6,088.9 ms. These are parts of pytest time.

| Direct entry medians | dev | built |
| --- | ---: | ---: |
| Navigation step, ms | 233.45 | 92.40 |
| Navigation response end, ms since document start | 10.35 | 8.60 |
| DOMContentLoaded end, ms since document start | 225.15 | 82.35 |
| Heading call start to eligible H1, ms | 430.37 | 215.39 |
| Eligible H1 to engine return, ms | 103.37 | 100.17 |
| Script entries | 230 | 32 |
| Resource entries | 246 | 59 |
| Sum of observed transferSize, bytes | 17,212,857 | 1,844,817 |

An isolated-world observer on the local synthetic pages marks the
specific H1 when the DOM and layout meet the diagnostic conditions.
This is a proxy for readiness. Only the original Playwright role
check can confirm the UI claim. Sampled resource entries cover the
observation window, not all network traffic. No resource names are
exported. Document and tab must match. Maximum clock half-width was
2.29 ms across four post-call clock samples per observation.

In 232/233 only, the median next animation frame callback after the
direct heading mark took 0.8 ms in dev and 0.9 ms in preview. A
zero-delay timer took 87.7 and 78.0 ms. Median paired confirmation
minus timer was 31.78 and 25.89 ms. The long task spanning the mark
had only 0.25 ms left on 12/21 dev pages and 0.1 ms on 7/21 built
pages by median. The frame, task and timer measure different browser
work. Assigning the entire 100 ms to Playwright would be premature.

## Evidence and failed controls

- Discovery run nd058-229 (dev, gate 30.79 s, pytest 65.65 s) kept
  its original failure. Exclude its timing from both pairs. The
  diagnostic included the action wrapper outside the login step
  and failed to identify eight guest headings. Two read-only probes
  found a visible H1 and a collapsed H3 with the same name even
  after 450 ms. Time the engine click and retain both layer counts.
  The guest mark requires the exact restaurant header H1 and one
  zero-layout H3. A visible duplicate or hidden H1 invalidates it.
- [Browser controls](heading_controls.py) cover stale and replaced
  content, duplicates, hiding, opacity, tab and document changes.
  The first 85 ms blocking fixture driven directly by CDP delayed
  both callbacks but emitted no Long Task entry. Scheduling the block
  in a page timer produced an overlapping entry with 84.6 ms remaining,
  frame 85.2 ms and timer 85.8 ms. Both instrumented and plain controls
  passed, as did the 16 earlier dish controls.
- [Receipt checks](heading_review.py) rejected 12 corruptions per
  measured run. Each pair matched 660 steps, 139 click fingerprints
  and 115 visible checks including 84 unrelated checks. Across 229–233
  and reference 221, each case retained its source counts and failing
  steps. Every run reached all 97 claims (67 UI, 19 API, 11 custom).
  All five pytest exits were 1 with 22 verified and one violation.
  CORE-041 persists after the owner's save. The guest pastry lacks the
  seasonal tag at `menu-admin.ru.core-041.tag` (s28) and the fresh
  public read fails `menu-admin.ru.core-041.published` (event 575).
- Strict comparison also exits 1 in both pairs, with seven
  `expected_changed` records each. The independent ID check found
  only freshly allocated record IDs, including linked owner and
  public expectations, and rejected four unrelated changes per pair.
  Keep the original differences visible. No normalization or retry.
- The initial combined stop/start operation was refused by the host.
  Use separate stand lifecycles. All local listeners were closed and
  the three disposable containers exited cleanly after 233.

## Next decision

S8-153 should measure the gate separately and repeat the comparison
without the observer on a wider slice including mobile floor plans,
printing and an independent read. Keep CORE-454 zoom operability and
dimensions as separate observations. Require every original variant,
failure and assertion source in both orders, lower combined time
including one build, and no material p95 regression. Keep worker-specific
ports and development workflows outside this single-port preview
until separately checked. Start with the controls below.

## Reproduce

Testence base `d4f9cc4` plus this directory's [heading clock](nd_heading.py)
and shared clock support in [dish_clock.py](dish_clock.py). NextDish
branch `codex/nextdish-testence-local`, `5681f360` with the
frontend switch in `tests_e2e/testence/stand/{start,frontend}.ps1`.
Application `04f436f9`. Windows 11 build 26300, CPython 3.13.11,
Chromium 151.0.7922.34 headless, Playwright 1.62.0, Node 22.22.0,
Vite 8.4.2. One worker, port allocation 0 for CDP. Fresh browser context
per case, same local RU fixtures, API proxy, origin and browser reuse
policy in each process. No CI or release.

Use an isolated checkout with no root .env, local dependencies and the
stand's cached QR and report packages. Set up and stop services as in
the suite README. Require the previous stand to be down before starting
the next one. Use fresh run IDs and temporary directories. The two
branches of each pair used the same login gate and read-only registry
preparation. Keep the two original form logins, separate tabs, fresh
owner contexts, all roles and the public API reading.

From the NextDish root, run the appropriate start command once per
stand. The first stand served 229 and 230, the second 231 and 232,
the last 233. No frontend or backend edit between starts.

```powershell
$app='D:/Projects/ai_rest_gid/.venv/Scripts/python.exe'
$q='tests_e2e/testence'
pwsh -NoProfile -File "$q/stand/start.ps1" -AppPython $app *> "$q/.local/nd058-229-start.log"
# After shutdown
pwsh -NoProfile -File "$q/stand/start.ps1" -BuiltFrontend -AppPython $app *> "$q/.local/nd058-231-start.log"
# After shutdown
pwsh -NoProfile -File "$q/stand/start.ps1" -AppPython $app *> "$q/.local/nd058-233-start.log"
```

From `tests_e2e/testence`, each in its own PowerShell process. The
thread option defaults to 1 after the second pair's instrumentation
was added. Set it explicitly for the first pair to reproduce the
earlier probe. The warmup 229 predates the layer and timing corrections.

```powershell
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
Set-Location ../..
$env:TESTENCE_DEBUG_PORT='0'
. ./tests_e2e/testence/stand/local.ps1
$env:ND058_BANQUET_REUSE='0'
$id='nd058-230'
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
$env:PYTEST_ADDOPTS='-p nd_heading'
# 230 dev 0, 231 built 0, 232 built 1, 233 dev 1
$env:ND_HEAD_MODE='dev'
$env:ND_HEAD_THREAD='0'
$env:ND_HEAD_TRACE=(Join-Path $env:TEMP "$id-head.jsonl")
if(Test-Path $env:ND_HEAD_TRACE){throw 'trace exists'}
uv @pfx testence run --project . --run-id $id -- test_menu_admin.py test_menu_tags.py --testence-headless --testence-browser-reuse --basetemp=".local/tmp/$id" -q --tb=short --durations=4 *> ".local/$id-replay.log"
$rc=$LASTEXITCODE
exit $rc
```

Proof journals remain under `runs/<id>`, heading data under
`.local/tmp/<id>-head.jsonl`, preflight under `.local/preflight/<id>`,
and logs under `.local/<id>-*.log`. The built files are under an ignored
fresh `.local/vite-<GUID>`. Keep the raw artifacts local.

In Testence, record both strict exit statuses and the ID diagnoses
independently. The revised controls run with and without thread timing.

```powershell
$z='D:/Projects/testence-s873/outputs/s8152-20261221'
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-21/visibility-window'
$s='D:/Projects/ai_rest_gid_nd058/tests_e2e/testence'
$env:ND_HEAD_THREAD='1'
uv run --no-sync python "$d/heading_controls.py" *> "$z/heading4.log"
$env:ND_HEAD_THREAD='0'
uv run --no-sync python "$d/heading_controls.py" *> "$z/heading5.log"
uv run --no-sync python "$d/dish_controls.py" *> "$z/dish152.log"
uv run --no-sync python "$d/heading_review.py" "$s" 230 231 *> "$z/nd152a-review.log"
uv run --no-sync python docs/audits/2026-12-21/nextdish-role/check_ids.py "$s/runs/nd058-230" "$s/runs/nd058-231" *> "$z/nd152a-ids.log"
uv run --no-sync python "$d/heading_review.py" "$s" 233 232 *> "$z/nd152b-review.log"
uv run --no-sync python docs/audits/2026-12-21/nextdish-role/check_ids.py "$s/runs/nd058-233" "$s/runs/nd058-232" *> "$z/nd152b-ids.log"
uv run --no-sync python "$d/heading_review.py" "$s" 230 231 233 232 *> "$z/nd152-review.log"
```

From the NextDish suite, check the launcher and standalone Python
controls without running the live kitchen module.

```powershell
pwsh -NoProfile -File ./stand/check_frontend.ps1 *> "$z/pscontrol1.log"
$checks = @(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py' | Sort-Object Name | ForEach-Object {"stand/"+$_.Name})
if(Test-Path .local/tmp/nd058-harness-152){throw 'used temp'}
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-152 --tb=short *> "$z/harness-152.log"
$rc=$LASTEXITCODE;Get-Content "$z/harness-152.log" -Tail 3|Where-Object {$_ -notmatch 'password|secret|token|key|\@|dsn|://'};Get-Date -Format o;exit $rc
```

The development command, two separate output directories including
spaces and five invalid builds/configurations passed their controls.
The standalone suite passed 811 tests in 7.58 s. Testence checks
from the worktree root follow. Use a fresh pytest temporary directory.

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc152" --tb=short *> "$z/doc152.log"
```
