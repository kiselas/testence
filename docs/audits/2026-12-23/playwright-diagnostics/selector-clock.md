# S8-504 · Account for strict selector work before the first pointer attempt

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `c0702b03cd9b0fc7dca79eef44ddfa527e41ce8f`.
Archived NextDish `135437be8b459b826ef19cc776fbc177b5686580`, one
Chromium Headless Shell worker, synthetic data. This opt-in laboratory
change leaves the installed driver, Testence runtime, application, CI,
claims and UI plans unchanged. No release.

## Three steps on the critical path

Expanded the [repeated pairs](adjacent-costs.md) to include the preceding
dashboard navigation. Joined the [six pinned captures](step-sources.md)
to the serial click receipts by sequence, step, command ID and same
attempt. Each menu entry had one input, one pointer attempt and no retry.
The table uses exclusive step clocks. The driver intervals fit inside
click and are shown separately below. Sums omit gaps between steps.

| Position | n | goto sum ms | Click step sum ms | Enabled sum ms | Three steps sum ms | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CORE-460, first | 6 | 427.400 | 3892.639 | 610.962 | 4931.001 | 841.001 | 1055.036 |
| Subsequent cases | 138 | 7752.556 | 37729.130 | 9326.344 | 54808.030 | 390.674 | 448.476 |

The previous leaf for CORE-460 is s8, separated from s10 by the outer
step boundary. CORE-455 uses s9 and s10, other cases s7 and s8. Keep
CORE-460 separate because the button and position both differ.

| Inside driver | First sum ms | Later sum ms | Later p50 ms |
| --- | ---: | ---: | ---: |
| Before first attempt | 3698.618 | 32339.513 | 234.096 |
| Visible, enabled and stable | 111.702 | 3213.086 | 22.927 |
| Ready through point selection | 17.456 | 489.265 | 2.589 |
| Input through interception check | 33.732 | 915.650 | 5.688 |

Pre-attempt work accounts for 75.007% and 59.005% respectively of the
three step sums. That includes application load. The click host probe
measured 37234.097 ms on later cases, the nested native click timer
37224.437 ms. The two clocks have different boundaries. Old captures
cannot split individual queries or establish the savings from more polls.

## What the next comparison measures

The pinned coreBundle.js checks strict ambiguity before returning a
missing match (20345–20360). Each frame owns its selectors (22931).
`callOnSelectorHandle` (20493–20503) can return null before the caller
reads result metadata. When it returns a handle, the outer click callback
reads metadata and the element handle before invoking the pointer action
(23446–23536). Keep these operations and prechecks intact.

[The isolated observer](seek_watch.mjs) associates an async callback
with its frame using AsyncLocalStorage and observes the original lookup
promise. No extra DOM request, handle read, click, preflight or timeout
change. The added record contains only start/end offsets, outcome and
a Boolean for the literal strict selector with target marking. The
additional microtask and async context have a cost. Compare against
the uninstrumented and DOM-only arms in the [button study](button-clock.md).
Do not combine old and new instrumented timings.

[The report](seek_report.py) requires exactly one scoped lookup per
poll between precheck completion and poll end or the first attempt.
Earlier polls must return null. The final poll must return a handle.
A null does not prove that the target never existed. The existing
`resolution` total is partitioned into `empty_lookups`, `handle_lookup`,
`handoff` from receipt to first attempt and `callback_rest`. The timing
includes scheduling and browser exchanges. `lookup_after_min/max` bound
the overlap of the disjoint lookups with the interval after the observed
DOM marker using [the input bounds](click-intervals.md). These are subsets
of measured time. They must not be added to the total. Old poll rows
without lookups cannot be scored by this version.

In [the delayed duplicate control](seek_lab.py) a strict lookup must
fail after at least one earlier empty lookup with no pointer attempt.
[The underlying fixture](late_link.py) still requires the specific
strict-mode error, zero trusted or untrusted input, unchanged URL and
visible state for claim `banquets`, assertion `state`. Never classify a
missed UI change or a driver error as reduced latency.

## Checks and next decision

The latest archive `s8295-chad-pairedcss` has 20 verified and four
violated outcomes. Preserve CORE-455 s131, CORE-463 s45, CORE-458 s82
and CORE-464 s142. No fresh run ID. Read the six ignored run ledgers
under `$suite/runs` and lab clocks under `$z/s8295-ch*/<run>`.
Static checks passed for 588 project files and three local Python files,
mypy on 162 source files and the three local files, and both module
syntax checks under the bundled Node 24.18.1. The host Node is 22.22.0.
[105 controls](test_seek_report.py) include 31 new cases, counted from
source only. No background pytest, synthetic execution or Chromium run
on the primary laptop under its device rules. No independent review.

From the worktree root, repeat the archive analysis and checks.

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
from dashboard_report import targets
from transition_report import steps,OWNER
from click_compare import receipts
from step_sources import CAPTURES,read_capture,signature
from step_clock_check import validate
from testence.evidence import read_serial_ledger
from collections import Counter
from native_waits import distribution
seen=set()
totals=[]
for tag in CAPTURES:
    name,events,clocks,fingerprints,scans=read_capture(suite,z,tag)
    assert read_serial_ledger(suite/"runs"/name)==events
    seen.add(signature(name,events))
    records={e["seq"]:(e,own,ops) for e,own,ops,*_ in validate(events,clocks)}
    folder=z/name.removesuffix("-pairedcss")/name
    calls,actions=receipts(folder,events)
    matches={e["seq"]:r for e,r in zip(actions,calls,strict=True)}
    chosen=steps(events,targets(events,name))
    assert next(iter(chosen.values()))[0]==460 and len(chosen)==24
    for seq,(case,click,enabled) in chosen.items():
        cost,marks=matches[seq]
        assert marks["input"]==marks["attempt"]==1 and not marks["retry"]
        e,own,ops=records[seq]
        prev=[r for k,r in records.items() if k<seq and r[0]["proof_id"]==e["proof_id"] and not r[0]["children"]][-1]
        g,go,actions0=prev
        assert all(g[k]==e[k] for k in OWNER)
        assert tuple(actions0)==("goto",) and g["status"]=="ok"
        assert g["seq"]+ (4 if case==460 else 2) == seq
        assert ops["click"][0]==1 and ops["click"][2]==0
        assert cost["seek"] <= cost.total() <= own
        assert e["duration_ms"]==click and records[seq+2][0]["duration_ms"]==enabled
        totals.append(dict(case=case,prev=g["step"],before=g["seq"]-seq,prevops=tuple(sorted(actions0)),go=go,seek=cost["seek"],states=cost["states"],point=cost["point"],input=cost["input"],other=cost.total()-cost["seek"]-cost["states"]-cost["input"]-cost["point"],click=cost.total(),host=ops["click"][1],action=own,enabled=records[seq+2][1],all3=go+own+records[seq+2][1]))
assert len(seen)==1 and len(totals)==144
for first in (True,False):
    rows=[r for r in totals if (r["case"]==460)==first]
    print("seek share of three steps",round(100*sum(r["seek"] for r in rows)/sum(r["all3"] for r in rows),3))
    print(len(rows),Counter((r["prev"],r["before"],r["prevops"]) for r in rows))
    for k in ("go","seek","states","point","input","other","click","host","action","enabled","all3"):
        print(k,distribution(r[k] for r in rows))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse((p/"test_seek_report.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) if isinstance(d.args[1],ast.List) else len(range(*[ast.literal_eval(a) for a in d.args[1].args])) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("$p/seek_report.py","$p/seek_lab.py","$p/test_seek_report.py")
$node=".venv/Lib/site-packages/playwright/driver/node.exe"
& $node --version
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

On an authorized interactive host, run the original sequential experiment
with fresh tags. Keep logs under `$lab` and inspect `seek.json` in
`$out/$run` alongside the original click, transition and dashboard clocks.
Apply the [same gates](click-seek.md) to each arm. Compare the cost of
additional misses and CPU with the change in gaps after the marker.
Require improvement in full transition totals and p95 without increasing
first-case latency, sacrificing strictness or missing defects. Check
navigation time separately for cost shifts. Retain the single trusted
input, required enabled result, 1063 observations, 408 oracles and
1783 operations. No production switch based on this study alone.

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
$lab="$z/s504-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q "$p/test_transition_report.py" "$p/test_seek_report.py" "$p/test_poll_spans.py" --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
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
        $tag="seek504$id$side"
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
} finally {
    $env:S8435_SEEK=$null
    $env:S8464_TRANSITION=$null
    $env:S8371_DASHBOARD=$null
    $lock.Dispose()
}
```
