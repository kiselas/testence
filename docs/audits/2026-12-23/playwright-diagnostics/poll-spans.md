# S8-432 · Where Playwright spends a text wait

27 December 2026. Parent `986db7049596da08ebbeeff5180d8f5041538364`
on `codex/outcome-scopes`. Windows 11, Python 3.13.11, Node 22.22.0,
Playwright 1.62.0. Archived NextDish `135437be8b459b826ef19cc776fbc177b5686580`,
Chromium Headless Shell, one worker. Lab and documentation only.
No new pytest or browser run, engine change, CI change or release.

## Focus the next comparison on 64 waits

Read six [archived runs](text-sync.md) with 24 cases each, IDs
`s8295-ch{y,z,aa,ab,ac,ad}-pairedcss`. Joined 14,700 timers from
`$z/<run without -pairedcss>/<run>/step-clock.json` with
`$suite/runs/<run>/run.jsonl`. Preserve case, variant, step, context,
claim_id, assertion_id, source and the expected value digest. 475 bound
checks per run, three unbound synchronizations reported separately.

101 bound positions required multiple sends in all six runs. Of those,
89 followed a click when looking through wrappers to the nearest action
([context rules](poll_context.py)). This differs from counting only
immediately preceding DSL clicks. These 89 accounted for 39,801.811 ms
inside send. Restricting [three CSS shapes](descendant-cost.md) to
those positions keeps 400 of 560 extra sends and 29,565.364 ms (74.28%).
The table sums all sends of each selected position, including the final one.

| Shape | Positions per run | Repeated after click | Extra sends over six | Send ms over six | Median ms per step in send | Last run ms in send |
|---|---:|---:|---:|---:|---:|---:|
| Summary total | 65 | 29 | 177 | 11,787.003 | 63.156 | 1,927.208 |
| Section row | 23 | 23 | 140 | 11,217.852 | 79.540 | 1,833.931 |
| First metric | 14 | 12 | 83 | 6,560.509 | 87.769 | 1,099.188 |

The 4,927.561 ms per module includes application latency. The archive
cannot reveal how many polls occurred within a send, the instant the UI
changed or how much time can be saved. No projection to 1,000 cases.

## New measurement

* [The observer](poll_watch.mjs) only records Frame.waitForSelector
  with omitReturnValue enabled on the pinned driver. Python's ordinary
  locator wait omits this flag. The [host](poll_probe.py) records the
  call IDs and outer duration. No DOM reads, selectors or error bodies
  are added to receipts. A side listener observes settlement while
  returning the original promise. The listener adds a microtask and
  clock reads. Compare plain with split first to measure that cost.
* For every command [the report](poll_report.py) partitions host wall
  time into driver setup, callbacks, gaps between callbacks, driver tail
  and time outside the driver (including transport). Durations use local
  monotonic clocks. No alignment of absolute timestamps between processes.
  A callback includes action prechecks and browser exchanges. Gaps include
  scheduling. The tail may include a timer interrupted before the next
  poll. CPU, expired call durations, gaps without timers and breakdowns by
  callback result are overlapping counters. Never sum them into elapsed time.
* A pending poll is clipped on the controller's abort signal and marked
  `cut`. Record `after_abort_ns` as a subset of the tail. A later settlement cannot extend it. Reject late starts,
  overlaps, unmatched IDs, incomplete intervals, a successful command
  without a final return and any conflict between a returned result
  and the command outcome. Older instrumented logs without spans require
  fresh collection. Older plain logs remain readable.
* [Lab](poll_lab.py) adds five corruption checks to the previous ten.
  [Report controls](test_poll_spans.py) cover phase totals, clipped
  intervals, command identity and complete CSS shapes. Family labels
  never print a heading or expected text. The archived groups are fixed
  before either arm runs, even if a candidate eliminates every retry.

SwarmLift text review 40 caught the interval between a timeout and
onAfterCall. Checked ProgressController.run in the pinned bundle. It
rejects the race and signals cancellation synchronously in the timer,
before the dispatcher finishes handling the error. A timeout must now
carry a signal marker. An abort between callbacks has no pending poll
to clip. Added controls for that distinction, missing or misordered
markers, late starts and changed schedules. The marker timestamps actual
cancellation, which may lag the nominal budget. Review preceded the fix.

The independent host prefix counter includes time between calls. It
only bounds the sum of expired calls from above. Equality would reject
valid samples. The command durations themselves must each cover their
driver intervals. Discard a clock disagreement even if caused by clock
resolution. Never clamp a negative difference to zero.

## Executed from D:/Projects/testence-s873

The installed coreBundle.js SHA-256 was
`3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66`.
Read waitForSelector and retryWithProgressAndTimeouts at lines
23187 and 23446–23480. The second action argument is the retry symbol.
Also reviewed the injected CSS implementation for S8-431. Node syntax,
Ruff formatting and lint (514 project files and four lab files), mypy
(155 project files and four lab files) and both archive commands passed.
The stricter lab type check initially found ambiguous container types
in poll_context and poll_report. Added explicit annotations. The count
of 53 new examples is from the AST only.

```powershell
$ErrorActionPreference='Stop'
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-23/collection-guard'
$nd="D:/Projects/ai_rest_gid_nd058"
$suite="$nd/tests_e2e/testence"
$p='docs/audits/2026-12-23/playwright-diagnostics'
$files=@("$p/poll_report.py","$p/poll_lab.py","$p/poll_context.py","$p/test_poll_spans.py")
node --check "$p/poll_watch.mjs"
if($LASTEXITCODE){throw 'driver syntax'}
& .venv/Scripts/ruff.exe format --no-cache @files
if($LASTEXITCODE){throw 'format'}
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'ruff'}
git diff --check
if($LASTEXITCODE){throw 'diff'}
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'format all'}
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'lint all'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
if($LASTEXITCODE){throw 'mypy'}
git diff --check
if($LASTEXITCODE){throw 'diff'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy changed'}
& $tv -B "$p/poll_context.py" $suite $z
if($LASTEXITCODE){throw 'history'}
& $tv -B "$p/poll_report.py" $suite "$z/s8295-chad/s8295-chad-pairedcss" plain
if($LASTEXITCODE){throw 'plain ad'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,hashlib,math
path=Path(".venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js")
print(hashlib.sha256(path.read_bytes()).hexdigest())
tree=ast.parse((p/"test_poll_spans.py").read_text())
print(sum(math.prod(len(d.args[1].elts) for d in n.decorator_list)
          for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$bundle=Get-Content -Raw .venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js
foreach($lit in @('function parentElementOrShadowHost(', 'function parentElementOrShadowHostInContext(', 'this._matchesParents(parent,', 'this._matchesParents(element,', '_queryCSS(context, css) {')){
    $at=$bundle.IndexOf($lit)
    if($at -ge 0){$bundle.Substring($at,720)}
}
$bundle=Get-Content -Raw .venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js
$bundle.Substring($bundle.IndexOf("ProgressController = class")+3120,1220)
$bundle.Substring($bundle.IndexOf("onAfterCall(sdkObject, callMetadata)")-2460,2510)
Select-String -Path .venv/Lib/site-packages/playwright/_impl/_locator.py -SimpleMatch -Pattern 'async def wait_for(' -Context 0,13
```

## Next proof on an available test host

No live evidence for these intervals yet. Keep the three browser
arms serial. Preserve ready, delayed, hidden, wrong and duplicate
outcomes and every assertion ID. Inspect `$out/lab/<arm>/poll/run.jsonl`
and, for split and paced, the two poll JSON files in that arm.

```powershell
$ErrorActionPreference='Stop'
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-23/collection-guard'
$nd="D:/Projects/ai_rest_gid_nd058"
$suite="$nd/tests_e2e/testence"
$p='docs/audits/2026-12-23/playwright-diagnostics'
$out="$z/s432-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
$prev=$env:PYTHONPATH
try {
 $env:PYTHONPATH="$fw/src"
 & $tv -B -m pytest -q "$p/test_poll_context.py" "$p/test_poll_spans.py" --basetemp="$out/controls" --tb=short *> "$out/controls.log"
 if($LASTEXITCODE){throw 'report controls'}
 & $tv -B -m pytest -q --testence-headless tests/test_collection_text.py tests/test_text_probes.py tests/test_rendered_fragments.py tests/test_unique_text.py tests/test_ui_together.py tests/test_expect_text.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
 if($LASTEXITCODE){throw 'regression'}
 & $tv -B -u "$p/poll_lab.py" "$out/lab" *> "$out/lab.log"
 if($LASTEXITCODE){throw 'driver'}
} finally { $env:PYTHONPATH=$prev; $lock.Dispose() }
```

Follow the [paired field protocol](text-polls.md) on the same fixtures.
The 15 and 85 ms windows have no separate retry timer in this version.
The experimental 100 ms window retains a 20 ms pause. Compare callback
time and count, driver CPU, gaps, full module duration and step p95 in
both orders. Check fast single sends separately for regressions. A brief
visible state can be missed during a pause. Require transient controls
before changing the schedule. Keep the 1,063 observations, 1,783
operations, 408 independent oracles and first violations CORE-455 s131,
CORE-463 s45, CORE-458 s82 and CORE-464 s142. Any lost violation or
missing observation blocks promotion regardless of timing.
