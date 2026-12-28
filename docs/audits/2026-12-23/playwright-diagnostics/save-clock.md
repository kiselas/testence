# S8-523 · Bound the gap between a dialog mutation and the hidden reply

28 December 2026 on Windows 11, CPython 3.13.11 and Playwright 1.62.0.
Testence `codex/outcome-scopes`, parent
`996cf9d131e97ff74e4eb2d96324278230bea5c5`. Local synthetic NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. No application, runtime,
driver, plan, assertion, CI/CD or release changes. Keep the lab isolated.

## Concentration of the cost

[Six pinned archives](step-sources.md) have 300 successful hidden steps.
The original reference `s8295-i-pairedcss` has the same 50 positions
as each capture. In the archived module, 49 of 50 follow clicks. This
includes all 44 [save paths](hidden-probes.md). Match by case and step.
Event numbers differ between the reference and the later captures.

| Portion of the six runs | Steps | Sum of wait_for ms | Median | p95 |
|---|---:|---:|---:|---:|
| Save, one native call | 260 | 20,154.908 | 75.596 | 97.198 |
| Save, two native calls | 4 | 413.865 | 103.189 | 105.692 |
| Other hidden checks, one call | 36 | 74.469 | 1.912 | 3.604 |

Every save spent over 50 ms inside native waits. All other hidden checks
spent at most 25 ms there. Three repeats belong to CORE-465 s102, s125
and s136, one to CORE-455 s88. Durations include the application's work.
The old clock has no mutation mark or intermediate exception class.
Even the 413.865 ms includes the first call and the server response.

In the installed coreBundle.js, lines 23187–23224 and 23446–23480,
waitForSelector rechecks the selector and visibility. At a 100 ms timeout
the driver keeps 20 ms from its backoff list and repeats the last delay.
Thus a single Python call may cover several probes. File hash matches
[the earlier driver inspection](poll-spans.md). No conclusion on actual
timer overshoot follows from the count. Keep the production schedule.

## Measuring the interval

The pinned frontend's BanquetServingForm.vue awaits saveCommand before
emitting saved and close, lines 120–138. The [local listener](save_watch.js)
starts only on a trusted submit-button click in the open serving dialog
on the loopback manager origin. It observes a disconnected dialog or
removal of its open attribute. This is the first matching observer
callback. It can lag a mutation, and the element could become invisible
earlier for another reason. No page mark can supply an assertion.

[SaveClock](save_clock.py) installs the observer before dashboard navigation.
It reads two elapsed page times and a reason once after the bound text
step is committed. There is no new browser command between click, hidden
and text confirmation. This post-step read still costs time and may affect
later steps. Invalid or missing marks invalidate the watched arm. No retry.
The lab flag `S8523_SAVE=1` is exclusive with the other timing experiments.

[The report](save_report.py) uses the [step offsets](path_clock.py) and
[raw native waits](native_waits.py). Take the host bracket around the page
read and subtract the page age of the close callback from both ends.
Widen each end by 1 ms for clock resolution and short-term drift. This
allowance is an experimental assumption. The inferred click interval must
overlap its measured step. Subtract the latest and earliest callback times
from the actual last native reply to produce lag_min and lag_max. Preserve
negative bounds. A range crossing zero cannot establish positive lag.
A broad or delayed read gives weak evidence. The two clocks never share
an assumed origin. Times in paths.json are ms, counts are integers.

The four fresh modules use plain, watched, watched, plain in that order.
Compare b−a and c−d. Keep p95 of matched path differences separate from
the difference of the two path p95s. Compare total calls and post-read
duration as well. Load snapshots describe the host before and after the
run. They cannot establish driver CPU usage. Before tuning the interval,
join the page marks to driver timer and lookup spans and measure load
during the interaction. The first aim is to find time after closure that
falls inside a driver timer in both orders.

## Guarding the workload

The [historical operation count](module_compare.py) stays at 1,783.
A new run after S8-522 requires 1,833 operations, with 148 context edges
instead of 142. [The contract](hidden_contract.py) checks exactly 50 pairs,
including three on CORE-463's original engine, successful per-case waits,
the fingerprint read and complete hidden probe counts. A [typed comparison](channel_module.py)
derives expected labels from the old reference in memory only. Neither
ledger is rewritten. Actual steps cannot use the reference projection.
The reference and all six archives agree on the projected transcript
digest `5687c07a4a86ae7666083849b2c27cdce64982c38f3940cc3a5da4951b468302`.
This agreement validates the expected labels only. The fresh transcript
and the actual probe counts are outstanding.

For fresh [S8-519 navigation runs](path-gaps.md) pass `--typed-hidden`
after the two path arguments to channel_module.py. [The paired reader](seek_pairs.py)
requires typed hidden checks on new runs and keeps archive mode unchanged.
The new save report also requires 44 visible results and 17 independent
checkpoints per module. The entire module must preserve 1,063 observed
assertions, 408 oracle events, the full operation tree, traffic, and all
four known violations. The latest stored run is `s8295-chad-pairedcss`
with 20 verified cases and violations at CORE-455 s131, CORE-463 s45,
CORE-458 s82 and CORE-464 s142. A changed product outcome needs review.

## Reproduce from the worktree

Ruff checked the ten lab files and 605 project files. Mypy passed on
163 source files and ten lab files, with function bodies checked separately
for the four new Python files. Node accepted the script syntax. The
archive analysis below uses only existing captures. No live result or
speed improvement is claimed.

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
$driver='.venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js'
Get-FileHash $driver|Select-Object -ExpandProperty Hash
Get-Content $driver |Select-Object -Skip 23186 -First 38
Get-Content $driver |Select-Object -Skip 23444 -First 34
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from testence.evidence import read_serial_ledger
from hidden_contract import expected_view
from channel_module import transcript
from module_compare import operations
from step_sources import CAPTURES, read_capture,signature
import hashlib
def view(events):
    projected=expected_view(events)
    assert all(not e.get("operation") or e["operation"]["method"]!="expect_hidden" for e in events)
    return (operations(projected,typed_hidden=True),transcript(projected))
from save_report import paths,TREE
base=read_serial_ledger(suite/"runs"/"s8295-i-pairedcss")
expected=view(base)
assert hashlib.sha256(expected[1].encode()).hexdigest()==TREE and len(paths(base))==44
print(len(operations(base)),len(expected[0]),hashlib.sha256(expected[1].encode()).hexdigest())
sig=None
for tag in CAPTURES:
    name,events,clocks,*_=read_capture(suite,z,tag)
    key=signature(name,events)
    if sig is None:sig=key
    assert sig==key
    current=view(events)
    print(tag,current[0]==expected[0],current[1]==expected[1])
    assert current==expected and len(paths(events))==44
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from collections import Counter,defaultdict
from statistics import median
from math import ceil
from save_report import paths
from step_sources import CAPTURES, read_capture
from step_clock_check import validate
from hidden_contract import HIDDEN
dist=defaultdict(list)
per_run=[]
all_calls=Counter()
for tag in CAPTURES:
    name,events,clocks,*_=read_capture(suite,z,tag)
    indices={end-3 for end in paths(events)}
    times=[]
    for e,own,cmd,rest,_ in validate(events,clocks):
        if (e["case_id"],e["step"]) not in HIDDEN:continue
        n=e["seq"]
        calls,ns,raised=cmd["wait_for"]
        assert calls==raised+1 and e["status"]=="ok"
        group="save" if n in indices else "other"
        all_calls[group,calls]+=1
        dist[group].append(ns/1e6)
        if group=="save":
            dist["repeated" if raised else "single"].append(ns/1e6)
            times.append(ns/1e6)
            if raised:print(tag,e["case_id"],e["step"],round(ns/1e6,2))
    assert len(times)==44
    per_run.append((tag,round(median(times),2),round(sorted(times)[41],2)))
print(all_calls,per_run)
for k,v in dist.items():
    print(k,len(v),round(sum(v),3),round(median(v),3),round(sorted(v)[ceil(.95*len(v))-1],3),
          [sum(x<=b for x in v) for b in (25,50,75,90,100)])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse((p/"test_save_clock.py").read_text(encoding="utf-8"))
sets={s.targets[0].id:s.value.elts for s in node.body if isinstance(s,ast.Assign) and isinstance(s.value,(ast.List,ast.Tuple))}
print(sum(math.prod(len(sets[d.args[1].id] if isinstance(d.args[1],ast.Name) else d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("$p/hidden_contract.py","$p/save_report.py","$p/save_clock.py","$p/module_compare.py","$p/channel_module.py","$p/bundle_plugin.py","$p/step_clock.py","$p/step_sources.py","$p/seek_pairs.py","$p/test_save_clock.py")
Get-Content "$p/save_watch.js" -Raw | node --check -
if($LASTEXITCODE){throw 'js'}
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'lab lint'}
& .venv/Scripts/ruff.exe format --check --no-cache @files
if($LASTEXITCODE){throw 'format'}
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'format all'}
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'lint all'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
if($LASTEXITCODE){throw 'mypy'}
git diff --check
if($LASTEXITCODE){throw 'diff'}
$env:MYPYPATH="$fw/src;$fw/$p;$suite"
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --explicit-package-bases @files
if($LASTEXITCODE){throw 'mypy changed'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs --explicit-package-bases "$p/save_clock.py" "$p/save_report.py" "$p/hidden_contract.py" "$p/test_save_clock.py"
if($LASTEXITCODE){throw 'mypy changed'}
```

## Next serial proof on an authorized lab host

The [53 controls](test_save_clock.py), including the loopback-only browser
fixture, are written and unexecuted. Use a fresh PowerShell and unused
directories. Check controls before starting the isolated stand. Return
code 1 on a module is expected only if the independent comparison also
confirms the original four failures. Inspect `$lab/paths.json`, the logs,
`$suite/runs/<run>/run.jsonl` and
`$z/s8295-ch<tag>/<run>/{save-clock,step-clock,step-offsets,native-waits}.json`.
Plain arms must omit save-clock.json.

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
$id=[guid]::NewGuid().ToString("N").Substring(0,8)
$lab="$z/s523-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q "$p/test_save_clock.py" "$p/test_path_clock.py" "$p/test_native_waits.py" "$p/test_event_clock.py" "$p/test_seek_pairs.py" "$p/test_transition_report.py" "$p/test_seek_report.py" "$p/test_poll_spans.py" --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'report controls'}
    & $tv -B -u "$p/step_clock_lab.py" "$lab/nested" *> "$lab/nested.log"
    if($LASTEXITCODE){throw 'nested clocks'}
    & $tv -B -m pytest -q tests/test_hidden_probes.py tests/test_timing_contexts.py tests/test_state_deadline.py tests/test_visibility_probes.py tests/test_text_probes.py tests/test_secondary_waits.py --testence-headless --basetemp="$lab/runtime" --tb=short *> "$lab/runtime.log"
    if($LASTEXITCODE){throw 'runtime controls'}
    if((git -C $nd rev-parse HEAD) -ne '135437be8b459b826ef19cc776fbc177b5686580'){throw 'NextDish revision'}
    foreach($key in 'S8435_SEEK','S8464_TRANSITION','S8371_DASHBOARD','S8375_POLL','S8422_CATALOG','S8386_VISIBILITY','S8523_SAVE'){
        if(Test-Path "Env:$key"){throw 'use a fresh shell'}
    }
    $env:S8348_EARLY='1'
    $env:S8344_PORT='normal'
    $env:S8345_READER='session'
    $env:S8339_DETAIL='1'
    $env:S8335_CLOCK='1'
    $env:S8307_CHANNEL='1'
    $env:S8301_CHANNELS='1'
    $env:S8310_CLICK='1'
    $env:S8315_FINGERPRINT='1'
    $env:S8316_SCAN='1'
    $env:S8305_ARM='shell-port'
    $env:TESTENCE_BROWSER_CHANNEL='chromium-headless-shell'
    $series="save523$id"
    $tags=@()
    foreach($side in 'a','b','c','d'){
        $tag="$series$side"
        $tags+="shell:$tag"
        $env:S8523_SAVE=if($side -in 'b','c'){'1'}else{$null}
        $out="$z/s8295-ch$tag"
        $run="s8295-ch$tag-pairedcss"
        if((Test-Path $out) -or (Test-Path "$suite/runs/$run")){throw 'choose unused tags'}
        Get-CimInstance Win32_Processor | Select-Object LoadPercentage > "$lab/load-before-$side.txt"
        pwsh -NoProfile -File "$p/late_field.ps1" -Replay -ModuleMode pairedcss -ReadinessWorkers 2 -Suite $suite -RunnerPython $tv -Out $out *> "$lab/field-$side.log"
        $rc=$LASTEXITCODE
        Get-CimInstance Win32_Processor | Select-Object LoadPercentage > "$lab/load-after-$side.txt"
        if($rc -ne 1 -or !(Test-Path "$out/completed.json") -or (Get-Content "$out/completed.json" -Raw |ConvertFrom-Json).pairedcss -ne 1){throw "inspect $tag exit $rc"}
        if(!(Test-Path "$out/$run/step-offsets.json")){throw "missing offsets $tag"}
        & $tv -B -u "$p/channel_module.py" $suite $z --typed-hidden "shell:$tag" *> "$lab/compare-$side.log"
        if($LASTEXITCODE){throw "module $tag"}
    }
    & $tv -B -u "$p/channel_module.py" $suite $z --typed-hidden @tags *> "$lab/modules.log"
    if($LASTEXITCODE){throw 'module comparison'}
    & $tv -B -u "$p/save_report.py" $suite $z $series > "$lab/paths.json" 2> "$lab/paths.log"
    if($LASTEXITCODE){throw 'save paths'}
} finally {
    $env:S8523_SAVE=$null
    $lock.Dispose()
}
```
