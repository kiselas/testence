# S8-433 · Can a slower Playwright poll miss a short state?

Parent `304afe47d2c17490e39ed7de87bbab5ee9412e20` on
`codex/outcome-scopes`. 27 December 2026. Windows 11, Python 3.13.11,
Node 22.22.0, Playwright 1.62.0. Archived NextDish
`135437be8b459b826ef19cc776fbc177b5686580`, Chromium Headless Shell,
one worker. Local experiment only. No engine, application, plan or CI
changes. No release.

## What the archive tells us

Reused the [S8-432 positions and artifact paths](poll-spans.md) in
`s8295-ch{y,z,aa,ab,ac,ad}-pairedcss`. Counted summed send time per
step with right-closed bins in ms and nearest-rank p95. The first row
is a subset of the second. These are elapsed times including application
latency. They do not measure how long text remained visible.

| Cohort | Steps | ≤20 | 20–40 | 40–60 | 60–80 | 80–100 | >100 | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Three CSS shapes after click, repeated | 384 | 0 | 4 | 52 | 170 | 135 | 23 | 102.028 |
| All repeated after click | 534 | 2 | 32 | 78 | 206 | 184 | 32 | 103.751 |
| Consistently single sends | 2,232 | 2,232 | 0 | 0 | 0 | 0 | 0 | 5.791 |

At the three shapes 368 steps needed two sends and 16 needed three.
305/384 spent over 60 and at most 100 ms inside send. Measure the first
100 ms separately. Keep the 2,232 fast reads as a regression group.

One outlier outside these shapes merits a separate trace. CORE-442
default s37, end seq 293, needed five sends and 415.515 ms in y,
then two sends and 62.296, 61.871, 67.864, 64.706 and 69.229 ms in
z through ad. It completed successfully. No per-poll timestamps exist
for this archive. Keep the outlier in totals and inspect the same step
in the paired run before assigning a cause.

## New control and rejection criteria

* [The synthetic page](pulse_page.js) starts with one Old paragraph.
  A trusted button click schedules an update after 31, 44, 58 or 72 ms,
  on the next animation frame. Keep the update for one frame or, at
  44 ms, three frames. Record the actual opening, samples and closing
  in renderer time. Check text, geometry, viewport and visibility.
  This witnesses layout at frame callbacks. It cannot certify display
  hardware presentation.
* [The lab](pulse_lab.py) issues one normal click and one exact UI
  assertion on all p elements per case. Claim `state`, assertion IDs
  `single-{delay}-{frames}` and `duplicate-{delay}-{frames}`.
  For a single Ready reverting to Old, require passed. For two Ready
  paragraphs settling to one, require Playwright's strictness error
  for two matches, reported as inconclusive. A pass there is a missed
  duplicate. Preserve the actual outcome. A timeout cannot substitute
  for ambiguity. This is a deliberately stronger lab criterion than
  observing the current text at one instant.
* Four serial arms in split, paced, paced, split order give 40 independent
  clicks. Each arm has a fresh driver and unique session. The session
  links host, driver, renderer receipt and DSL ledger. The [observer](poll_probe.py)
  can now retain host starts by command ID using its existing clock read.
  No extra Playwright commands during the assertion. [The scorer](pulse_report.py)
  checks all ten IDs in order, rejects malformed or uncertain timing and
  fails the comparison on any missed state, even in the current schedule.
  Collect all arms before scoring. Inspect each miss independently.
* Use three [clock brackets](../../../../bench/outcome_timeline.py)
  before and three after. Expand the event envelope by clock resolution.
  Bound each callback by the earliest possible driver entry and latest
  possible exit within its Python call. A detection requires possible
  overlap with the terminal callback of the right kind. Overlap alone
  never establishes detection. The UI evidence and wire result must agree.
* SwarmLift text review 41 raised an important issue with clipping.
  A pending read may survive driver cancellation. Even host return gives
  no safe bound on renderer work. Suppress the between-polls attribution
  if an earlier callback was cut. Require the entire expanded state
  interval to be strictly bracketed by callbacks with no possible overlap.
  Unknown cause still counts as a miss. [Control examples](test_pulse_report.py)
  include that case, uncertain endpoints, changed schedules, missing
  positions, a copied session and a premature success.

## Executed from D:/Projects/testence-s873

Reprocessed six synthetic archives without importing the app. Node
parsed the page function. Ruff formatting and lint passed for 514 project
files and four lab files. Mypy passed for 155 project and four lab files
after adding three missing type annotations to the observer. The 54
control examples were counted by AST. Background pytest and browser
work is disabled on this host. No live run ID, synthetic defect detection
rate, measured speedup or new assurance verdict.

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
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from poll_context import history,cohorts,ARCHIVES
from math import ceil
runs,stable=history(suite,z)
groups=cohorts(runs[0],stable)
selected=[]
for label,keys in groups.items():
    if label.startswith("CSS repeated after click / "):
        selected.extend(keys)
assert len(set(selected)) == len(selected) == 64
for label,keys in [("three shapes",selected),("all after click",groups["repeated / click"]),("single",groups["single"])]:
    rows=[run[k] for run in runs for k in keys]
    times=sorted(r.send_ns for r in rows)
    # Right closed bins up to 100 ms, then the upper tail.
    bins=[sum(a*10**6<t<=b*10**6 for t in times) for a,b in zip(range(0,100,20),range(20,101,20))]
    print(label,len(rows),bins,sum(t>100_000_000 for t in times),round(times[ceil(.95*len(times))-1]/1e6,3))
    print("send counts",sorted(collections.Counter(r.calls for r in rows).items()))
    print("positions over 100ms",sorted(collections.Counter(sum(run[k].send_ns>100_000_000 for run in runs) for k in keys).items()))
for k in groups["repeated / click"]:
    if max(run[k].calls for run in runs)>3:
        print(k)
        for tag,run in zip(ARCHIVES,runs,strict=True):
            r=run[k]
            print(tag,r.seq,r.calls,round(r.send_ns/1e6,3),round(r.own_ns/1e6,3))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,hashlib,math
path=Path(".venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js")
print(hashlib.sha256(path.read_bytes()).hexdigest())
tree=ast.parse((p/"test_pulse_report.py").read_text())
print(sum(math.prod(len(d.args[1].elts) for d in n.decorator_list)
          for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("$p/pulse_report.py","$p/pulse_lab.py","$p/poll_probe.py","$p/test_pulse_report.py")
node --check "$p/pulse_page.js"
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
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --explicit-package-bases --follow-imports=silent --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy changed'}
```

## Next proving command on a test host

Use a fresh directory. On failure retain `$out/pulses.log` and
`$out/pulses/pulse-<index>-<mode>/` with pulses.json, poll-host.json,
poll-driver.json and `<arm>-<session>/run.jsonl`. The replay command
reads those receipts without launching a browser. Do not retry clicks.
Compare observation overhead and preserve the [field checks](text-polls.md)
including the four known violations before considering any production
change. A clean series would only cover the sampled timings.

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
$out="$z/s433-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
$prev=$env:PYTHONPATH
try {
 $env:PYTHONPATH="$fw/src;$fw"
 & $tv -B -m pytest -q "$p/test_pulse_report.py" "$p/test_poll_context.py" "$p/test_poll_spans.py" --basetemp="$out/controls" --tb=short *> "$out/controls.log"
 if($LASTEXITCODE){throw 'report controls'}
 & $tv -B -m pytest -q --testence-headless tests/test_collection_text.py tests/test_text_probes.py tests/test_rendered_fragments.py tests/test_unique_text.py tests/test_ui_together.py tests/test_expect_text.py tests/test_release_corpus.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
 if($LASTEXITCODE){throw 'regression'}
 & $tv -B -u "$p/poll_lab.py" "$out/lab" *> "$out/lab.log"
 if($LASTEXITCODE){throw 'driver'}
 & $tv -B -u "$p/pulse_lab.py" "$out/pulses" *> "$out/pulses.log"
 if($LASTEXITCODE){throw 'read the per-case evidence before continuing'}
 & $tv -B -u "$p/pulse_lab.py" "$out/pulses" --replay *> "$out/replay.log"
 if($LASTEXITCODE){throw 'replay'}
 if((Get-FileHash "$out/pulses.log").Hash -ne (Get-FileHash "$out/replay.log").Hash){throw 'replay mismatch'}
} finally { $env:PYTHONPATH=$prev; $lock.Dispose() }
```
