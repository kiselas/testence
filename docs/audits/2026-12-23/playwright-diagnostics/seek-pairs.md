# S8-508 · Is a faster menu search followed by a faster transition?

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `6daa284f1716347bd088e75c2a88e81576850788`.
NextDish `135437be8b459b826ef19cc776fbc177b5686580`, synthetic data,
one serial Chromium Headless Shell worker. Local experiment only. Installed
Playwright, runtime engine, CI, application, plans and release unchanged.

## Measure whole paths before tuning the timer

[The paired report](seek_pairs.py) aligns the same 24 cases in each
[archived module](step-sources.md). It checks the ordered outcomes,
actions, native calls, step owners, a single successful navigation,
the menu click, one input, no pointer retry and the enabled-button
fingerprint. The matching proof in CORE-463 must preserve its explicit
browser context across the click. Each run has 618 recorded DSL clicks
and 661 Frame.click events. Only the first menu entry per case qualifies.

Three disjoint pairs, unchanged scheduling. Values are right minus left
in ms. Each row sums the 23 later cases. The last column isolates the
first case, always CORE-460, with a different result button and wrapper.
The three steps sum exclusive navigation, click and enabled durations,
excluding inter-step gaps. The pre-attempt interval is inside the click.

| Pair | Pre-attempt | Navigation | Click | Enabled | Three steps | First case, three steps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| y → z | −116.807 | −91.919 | −86.236 | +38.174 | −139.981 | +380.086 |
| aa → ab | +101.213 | +49.015 | +94.103 | −9.382 | +133.736 | +385.766 |
| ac → ad | −21.595 | −16.976 | −13.572 | +84.815 | +54.268 | −548.755 |

Of 69 matched positions, 35 had a shorter pre-attempt interval. In 11
of those 35 the three-step path did not improve. Another 11 improved
without a shorter pre-attempt interval. The median absolute paired
difference for the three steps was 12.957, 24.946 and 16.131 ms.
The respective p95 values were 431.234 → 403.797, 448.476 → 501.704
and 430.452 → 437.870 ms. No new schedule ran. These comparisons
describe variation and cannot determine the moment the link appeared.

## What changes in the next field measurement

The [DOM observer](dashboard_watch.js) now timestamps the first sampled
match of the exact CSS link before reading geometry. It checks the same
node at visibility and trusted input, including removal, reinsertion and
href mutations during the observation. This reuses the query. The extra
timestamp and mutation observer may still cost time. A sample need not
coincide with insertion, and geometry cannot prove continuous readiness.

The [host](dashboard_clock.py) and [transition reader](transition_report.py)
require the ninth transition field in new captures. Old eight-field
transitions cannot supply this observation. The original dashboard row
and [strict search breakdown](selector-clock.md) keep their meanings.
The new paired reader requires the exact Playwright producer, dispatch,
context and unweakened edges. Its initial context-free expectation failed
on CORE-463. Inspection of all six archives established one UUID-bearing
menu action and 23 without a context per run. Both edges now have to agree.

Use the same [conditional clock bounds](click-intervals.md) for the first
match and geometry. Measure the overlap from click entry to the beginning
of the final strict lookup, gaps after each marker and the count of lookups
known to have completed before the first sampled match. These durations
overlap. Never add them. For two intervals subtract opposite endpoints,
retaining uncertainty when the range includes zero. Estimates remain
conditional on input delivery inside the observed driver interval.

The order is g, a, b, c, d, e, f, h. Compare b → c and e → d for the
denser schedule. Use g → a and h → f to assess DOM instrumentation,
then a → b and f → e to assess the driver observer. All arms retain
the basic click clocks. In DOM arms include the two extra synchronous
calls for installing and closing the init script in navigation. The
pinned sync binding uses `_sync` for both. The [clock](step_clock.py)
groups both under `other`. An unexpected count requires investigation.
Keep gains below 10% when reproducible across orderings and check
the three-step total, p95, first case, continuous click-to-button host
span, CPU, query count, module exit and failures together. Do not select
an arm from the shortest individual click or relax the one-input rule.

## Verification and next proving commands

Last ledger `s8295-chad-pairedcss` has 20 verified and four violated
attempts. Preserve CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464
s142. Read the six ignored ledgers in `$suite/runs` and the clock files
under `$z/s8295-ch*/<run>`. The archive CLI produced parseable JSON and
the same deltas as the direct reader. No new run ID or speedup claim.

Ruff passed on 591 project files and six local Python files. Mypy passed
on 162 source files and the six local files. Bundled Node 24.18.1 parsed
all three observers. Counted 49 [paired controls](test_seek_pairs.py)
and 56 [transition controls](test_transition_report.py), up from 40 across
those files. Added four [browser cases](transition_lab.py) for a hidden
link, replacement, reinsertion and restored href. These controls and the
new field arms have not run. Device rules preclude background pytest and
browser runs on the primary laptop. No independent review.

From the worktree root on the archive host, reproduce the saved-data analysis.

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
$file='.venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js'
if((Get-FileHash $file).Hash -ne '3258D1CF334C6AFC95F22AA9C292436CB976B391E0437F1359C83B84F0CB9D66'){throw 'driver changed'}
$src=Get-Content $file
$src[20344..20359]; $src[20492..20502]; $src[22044..22049]; $src[22930]; $src[23445..23535]
node --version
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from step_sources import read_capture,CAPTURES
from dashboard_report import targets
for tag in CAPTURES:
    name,events,*_=read_capture(suite,z,tag)
    heads=targets(events,name)
    print(tag,collections.Counter((tuple(sorted(e['operation'])),e['operation']['producer'],e['operation']['engine_type']) for e in events if heads.get(e["seq"]+1,(0,0))[1]==2))
    for seq,(case,kind) in heads.items():
        if kind==2:
            a,b=events[seq-2:seq]
            ctx=a["operation"].get("browser_context")
            assert (case==463)==(type(ctx) is str and len(ctx)==32)
            assert a["operation"]==dict(b["operation"],dispatch="not_called")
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
from seek_pairs import study
pairs=study(suite,z,"archive")
for name,report in pairs.items():
    print(name,report["shorter_seek_only"],report["shorter_path_only"])
    for k in ("goto","navigation","seek","action","button","three"):
        print(k,report["fields"][k])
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
import ast,math,subprocess
node=ast.parse(subprocess.check_output(["git","show","6daa284:"+str(p/"test_transition_report.py").replace(chr(92),"/")]))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$env:PYTHONPATH="$fw/src"
$json= & $tv -B -u "$p/seek_pairs.py" $suite $z archive
if($LASTEXITCODE){throw 'pair analysis'}
$reports=($json -join "`n")|ConvertFrom-Json
foreach($name in 'y-z','aa-ab','ac-ad'){
    $row=$reports.$name
    Write-Output @($name,$row.shorter_seek_only,$row.shorter_path_only,$row.fields.seek.delta,$row.fields.three.delta,$row.fields.three.first_delta)
}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
for name in ("test_transition_report","test_seek_pairs"):
    node=ast.parse((p/(name+".py")).read_text(encoding="utf-8"))
    print(name,sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("$p/seek_pairs.py","$p/test_seek_pairs.py","$p/dashboard_clock.py","$p/transition_lab.py","$p/transition_report.py","$p/test_transition_report.py")
$node=".venv/Lib/site-packages/playwright/driver/node.exe"
& $node --version
& $node --check "$p/dashboard_watch.js"
if($LASTEXITCODE){throw "dashboard syntax"}
& $node --check "$p/seek_watch.mjs"
if($LASTEXITCODE){throw 'seek syntax'}
& $node --check "$p/click_watch.mjs"
if($LASTEXITCODE){throw 'driver syntax'}
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'lint lab'}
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
$env:MYPYPATH="$suite;$fw/src"
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy lab'}
```

On an authorized stand, use a fresh shell and the serial lock. Inspect
`$lab/pairs.json`, `$lab/pairs.log`, the per-arm logs and the original
field output under `$z/s8295-chseek508*`. Stop on any control disagreement.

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
$lab="$z/s508-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q "$p/test_seek_pairs.py" "$p/test_transition_report.py" "$p/test_seek_report.py" "$p/test_poll_spans.py" --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'report controls'}
    & $tv -B -u "$p/seek_lab.py" "$lab/synthetic" *> "$lab/synthetic.log"
    if($LASTEXITCODE){throw 'synthetic clicks'}
    & $tv -B -u "$p/dashboard_lab.py" "$lab/dashboard" *> "$lab/dashboard.log"
    if($LASTEXITCODE){throw 'menu observer'}
    & $tv -B -u "$p/transition_lab.py" "$lab/transition" *> "$lab/transition.log"
    if($LASTEXITCODE){throw 'button observer'}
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
    foreach($side in 'g','a','b','c','d','e','f','h'){
        $watch=$side -notin 'g','h'
        $env:S8371_DASHBOARD=if($watch){'1'}else{$null}
        $env:S8464_TRANSITION=$env:S8371_DASHBOARD
        $tag="seek508$id$side"
        $out="$z/s8295-ch$tag"
        $run="s8295-ch$tag-pairedcss"
        if((Test-Path $out) -or (Test-Path "$suite/runs/$run")){throw 'choose unused tags'}
        $env:S8435_SEEK=switch($side){
            'g' {$null}
            'h' {$null}
            'a' {$null}
            'f' {$null}
            'b' {'native'}
            'e' {'native'}
            default {'denser'}
        }
        pwsh -NoProfile -File "$p/late_field.ps1" -Replay -ModuleMode pairedcss -ReadinessWorkers 2 -Suite $suite -RunnerPython $tv -Out $out *> "$lab/field-$side.log"
        $rc=$LASTEXITCODE
        if($rc -ne 1 -or !(Test-Path "$out/completed.json") -or (Get-Content "$out/completed.json" -Raw |ConvertFrom-Json).pairedcss -ne 1){throw "inspect $tag exit $rc"}
        & $tv -B -u "$p/channel_module.py" $suite $z "shell:$tag" *> "$lab/compare-$side.log"
        if($LASTEXITCODE){throw "module $tag"}
        if(!$watch){
            foreach($file in 'transition-clock.json','dashboard-clock.json','seek.json'){
                if(Test-Path "$out/$run/$file"){throw "unexpected $file"}
            }
            continue
        }
        & $tv -B -u "$p/transition_report.py" $suite "$out/$run" *> "$lab/transition-$side.log"
        if($LASTEXITCODE){throw "transition $tag"}
        & $tv -B -u "$p/dashboard_report.py" $suite "$out/$run" *> "$lab/dashboard-$side.log"
        if($LASTEXITCODE){throw "dashboard $tag"}
        if($env:S8435_SEEK){
            & $tv -B -u "$p/seek_report.py" $suite "$out/$run" $env:S8435_SEEK *> "$lab/seek-$side.log"
            if($LASTEXITCODE){throw "seek $tag"}
        } elseif(Test-Path "$out/$run/seek.json"){throw "unexpected traces $tag"}
    }
    & $tv -B -u "$p/seek_pairs.py" $suite $z "seek508$id" > "$lab/pairs.json" 2> "$lab/pairs.log"
    if($LASTEXITCODE){throw 'paired paths'}
} finally {
    $env:S8435_SEEK=$null
    $env:S8464_TRANSITION=$null
    $env:S8371_DASHBOARD=$null
    $lock.Dispose()
}
```
