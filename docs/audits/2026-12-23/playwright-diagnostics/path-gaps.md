# S8-519 · Time from the beginning of navigation through button confirmation

28 December 2026 on Windows 11, CPython 3.13.11 and Playwright 1.62.0.
Testence `codex/outcome-scopes`, parent
`7670c1dddba87c7721e8048c67a5aa884d722e2f`. Read-only NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. Six [saved synthetic
captures](step-sources.md), one Chromium Headless Shell worker. No
application, CI, Playwright, runtime, plan, claim, assertion or release changes.

## Where the gaps matter

The [earlier paired comparison](seek-pairs.md) measures three exclusive
durations with a monotonic timer. That omits time outside the leaf steps.
[CORE-460](route-dispatch.md) enters a native wrapper between navigation
and input. The first six visits also differ in setup and result button.
Other visits have no such wrapper. Keep the two groups separate.

| Visits | Count | Wall duration of leaves | Gap before click | Gap before enabled check | Full path |
|---|---:|---:|---:|---:|---:|
| CORE-460 | 6 | 4,934 | 1,161 | 5 | 6,100 |
| Subsequent cases | 138 | 54,938 | 54 | 48 | 55,040 |

All values in ms come from the same ledger UTC clock. Gaps account for
19.1% and 0.19% respectively. The 1,153.6 ms of accumulated render waits
likely fall inside the first gap. Do not add them. The 54,808.030 ms
monotonic three-step sum for later visits has different boundaries.
Subtracting it from the UTC total would incorrectly count 231.970 ms as
gaps. Preserve both measurements.

| Pair | CORE-460 full paths | Later totals | Later full p95 | Full delta | Three-step delta |
|---|---:|---:|---:|---:|---:|
| y → z | 825 → 1,205 | 9,112 → 8,966 | 433 → 406 | −146 | −139.981 |
| aa → ab | 853 → 1,255 | 9,314 → 9,450 | 452 → 504 | +136 | +133.736 |
| ac → ad | 1,292 → 670 | 9,070 → 9,128 | 432 → 440 | +58 | +54.268 |

Each row compares 23 later positions in unchanged runs, right minus
left. Percentiles use nearest rank. Assuming no wall clock adjustment,
two millisecond stamps give up to one ms of quantization per interval.
Treat paired differences within two ms as unresolved. This bound does
not describe machine noise, clock jumps or statistical significance.

Of the 69 later pairs, 33 complete paths got shorter, 32 longer and
four remained unresolved. No resolved pair reversed direction versus
the sum of three steps. In ten pairs a shorter pre-attempt interval
coincided with a longer path. In nine the full path got shorter without
a shorter search. None of these differences measures a new schedule.
The [pre-attempt interval](selector-clock.md) still includes application
work. No speedup is attributed to the change.

## Future captures

* [The detailed clock](step_clock.py) writes `step-offsets.json`
  beside `step-clock.json`, with the run name, digest of the step
  file and relative start nanoseconds keyed by end sequence. It reuses
  existing perf_counter samples, without a new browser call. A list
  append and the extra file still have a cost.
* [The reader](path_clock.py) verifies the run, exact step file digest,
  completion order, offsets, frame pairing and chronological nesting.
  A digest binds files for consistency and does not authenticate a run.
  Matching owners, navigation, native wrapper and both gaps are required.
  Pinned archives use only their existing UTC stamps. New runs must have
  the offsets. There is no fallback to UTC on a missing file.
* [The paired report](seek_pairs.py) separates `wall_path` for archives
  and `host_path` for new runs. `host_path` spans the recorded navigation
  start after its start write through entry to the enabled end write.
  It includes intervening writes and observer setup. The two gaps plus
  the three durations must equal the path. The earlier `host` field
  covers only click through enabled at the transition probe boundaries.
  Never add these overlapping timers. The full summary separates the
  first absolute pair, the resolution margin and direction counts.
* Compare both launch orders of the native and denser schedules, the
  plain and observed runs, and the lookup observer overhead. Keep all
  actions, one input, original outcomes, proofs and independent reads.
  Require the full path and p95 alongside CPU and lookup costs before
  adopting a schedule. The default click is unchanged.

## Verification and outstanding work

The archive comparison took 5.72 s including loading and validation in
one process. A separate direct timestamp tally agreed on the six sets
of totals. Each capture had 618 DSL clicks, 661 frame clicks and 2,450
completed steps. Existing failures remain CORE-455 s131, CORE-463 s45,
CORE-458 s82 and CORE-464 s142. No new run ID or browser evidence.

Ruff passed on six lab files and 602 repository files. Mypy passed on
163 source files and separately on the six lab files after checking
the optional Browser in [the nested lab](step_clock_lab.py).
[53 new cases](test_path_clock.py) were counted statically. The
[existing observer controls](test_native_waits.py) also check that the
extra file appears only in detailed mode. The primary laptop excludes
background tests. Pytest, the nested browser check and the eight new
runs remain unexecuted. In particular the monotonic file writer and
its reader have not yet been exercised together.

### Repeat archive and static checks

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
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from step_sources import read_capture,CAPTURES
from dashboard_report import targets
from datetime import datetime
from collections import Counter
cases=Counter()
for tag in CAPTURES:
    name,events,*_=read_capture(suite,z,tag)
    heads=targets(events,name)
    stamps=[]
    for seq,(case,kind) in heads.items():
        if kind!=2:continue
        nav=seq-(4 if case==460 else 2)
        edges=events[nav-2:seq+2]
        stamp=[datetime.fromisoformat(r['ts']) for r in edges]
        if tag=='y' and case==460:print(edges[0]["ts"],[(r['seq'],r['kind'],r.get("step"),r.get("depth")) for r in edges])
        cases[tuple((s['kind'],s.get("step"),s.get('depth'),s.get('target') is None) for s in edges[:len(edges)-4])]+=1
        stamps.append([round((stamp[j]-stamp[i]).total_seconds()*1000,3) for i,j in [(0,-1),(1,-4),(-3,-2)]])
    print(tag,stamps[0],list(map(sum,zip(*stamps[1:]))))
print(cases.most_common(4))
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
for k,info in pairs.items():
    print(k,info["full"])
    print("path",info["fields"]["wall_path"])
    for field in ("wall_before_click","wall_before_button","wall_leaves","three"):
        value=info["fields"][field]
        print(field,value["totals"],value["delta"],value["first_delta"])
for field in ("faster","slower","unresolved","shorter_seek_slower_path","other_seek_faster_path","reversed_vs_three"):
    print(field,sum(r["full"][field] for r in pairs.values()))
print("first",sum(sum(r["full"]["first"]) for r in pairs.values()))
for field in ("wall_path","wall_before_click","wall_before_button","wall_leaves","three"):
    print(field,round(sum(sum(r["fields"][field]["totals"]) for r in pairs.values()),3))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse((p/"test_path_clock.py").read_text(encoding="utf-8"))
sets={s.targets[0].id:s.value.elts for s in node.body if isinstance(s,ast.Assign) and isinstance(s.value,(ast.List,ast.Tuple))}
print(sum(math.prod(len(sets[d.args[1].id] if isinstance(d.args[1],ast.Name) else d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("$p/path_clock.py","$p/step_clock.py","$p/step_clock_lab.py","$p/seek_pairs.py","$p/test_path_clock.py","$p/test_native_waits.py")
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

### Next proof on an authorized interactive host

Run sequentially from the worktree root. Keep the first failure and logs
under `outputs/s8155-20261221/s519-<id>`. The tag prefix stays
`seek508` for the established series. Detailed captures and step offsets
are under `s8295-ch<tag>/s8295-ch<tag>-pairedcss` in the output root,
with the ledger in the local suite's runs folder. Inspect the first
failing step, individual receipts and `pairs.json` before drawing conclusions.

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
$lab="$z/s519-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q "$p/test_path_clock.py" "$p/test_native_waits.py" "$p/test_event_clock.py" "$p/test_seek_pairs.py" "$p/test_transition_report.py" "$p/test_seek_report.py" "$p/test_poll_spans.py" --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'report controls'}
    & $tv -B -u "$p/step_clock_lab.py" "$lab/nested" *> "$lab/nested.log"
    if($LASTEXITCODE){throw 'nested clocks'}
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
        if(!(Test-Path "$out/$run/step-offsets.json")){throw "missing offsets $tag"}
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
