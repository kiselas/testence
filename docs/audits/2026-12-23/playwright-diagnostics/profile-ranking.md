# S8-440 · Faster step ranking and conflicting display labels

27 December 2026. Windows 11 and Python 3.13.11. Testence
`codex/outcome-scopes` after `f5d0414480ca3ccc5ea12540b5cba85558747841`.
NextDish synthetic checkout `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the driver, application, scenario claims, oracle, timeouts
or CI. No browser speedup inferred from archive processing.

## Where the waits are

In `s8295-chad-pairedcss`, CORE-443 s48 and s52 were successful visible
checks at line 406, with 12 and 13 calls in wait_for. They consumed
8,740.058 and 9,706.829 ms there. In contrast, the two long failed leaves
in CORE-463 were expect_together at s45 and s92. They took 10,008
and 10,009 ms including diagnostics, rounded to the nearest millisecond.
These steps have different product conditions. The [presence study](presence.md)
measured 99.22% before the relevant WebSocket notification in four
earlier observations. The [repeated steps](repeated-steps.md) report
helps find the more frequent dashboard and menu costs behind these outliers.

## Ranking rules

* [Profiler](../../../../src/testence/profiling.py) pairs full string
  step IDs within each worker, test and attempt. Trim and truncate for
  display only. Matching IDs no longer need formatting on every event.
  For a mismatch only, check whether the display strings would have been
  identical. Count this as `id_collisions`, pop the conflicting entry and
  invalidate any direct parent whose child duration is unknown. A distinct
  unmatched label continues through normal invalid timing accounting.
  Absent, blank and non-string IDs and invalid depth or child counts cannot
  supply a ranked duration.
* A collision has its own counter, preserving the existing split between
  missing durations and excluded observations in test_profiling.py.
  It cannot displace a valid slow step, contribute a fresh read, or supply
  a time delta. The [fingerprint report](../../../../src/testence/timing.py)
  becomes partial and [step changes](../../../../src/testence/timing_changes.py)
  are withheld. An omitted successful observation still counts in repeats.
  No conflicting label is emitted. Legacy profiles have no new required field.
* Insert a qualifying step after ties with binary search instead of sorting
  the entire retained list on every admission. Moving list entries remains
  linear. Keep the first observed examples and retain at most the limit.
  Use slotted step and group records. Compare fixed identity fields directly
  in [repeat groups](../../../../src/testence/_repeated_steps.py) and
  [fingerprint timing](../../../../src/testence/timing_fingerprints.py).
* Repeated dropdown operations now distinguish label and value, as in
  [step comparison](select-value.md). Require both boundaries to agree.
  Count the mode towards the 1,024-character cap. Do not retain the choice.
  Missing or contradictory modes count as omissions in the repeat report.
  Anonymous grouping is a performance diagnostic only.

## Archive comparisons

One process for each table. Two four-worker 1,000-case archives
`r-20261225-202752-a55b62` and `r-20261225-202943-b3043e` with
27,043 reconciled events, 4,000 steps and three repeat groups each.
Six one-worker NextDish runs y, z, aa, ab, ac, ad in [archive order](poll_context.py)
with 7,149 events, 2,450 steps and 259 repeat groups each.
Zero unpaired or omitted steps in these inputs. Original failures
CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142 remain.
No new replay ID. No new proof of any application state.

Three ABBA or BAAB blocks per archive, alternating order. Times sum
12 reads per version on the scale data and 36 on NextDish. The live
observer code was fed already reconciled events, with no live browser
or writer. The saved path also collects repeats and fingerprint timings.
Only profiling is timed. All corresponding result dictionaries matched.

| Inputs | Path | Limit | Parent ms | Candidate ms | Time saved | Faster blocks |
|---|---|---:|---:|---:|---:|---:|
| Four workers | Observer | 15 | 1121.520 | 1052.061 | 6.19% | 6/6 |
| Four workers | Saved | 15 | 1598.493 | 1348.118 | 15.66% | 6/6 |
| Four workers | Saved | 250 | 1987.503 | 1427.326 | 28.18% | 6/6 |
| NextDish | Observer | 15 | 1214.235 | 1035.426 | 14.73% | 18/18 |
| NextDish | Saved | 15 | 2297.483 | 1795.127 | 21.87% | 18/18 |
| NextDish | Saved | 250 | 3837.188 | 2089.580 | 45.54% | 18/18 |

An earlier draft with binary insertion and fixed comparisons, before
the ID guard, saved 11.73% and 18.89% at saved limit 15 over four blocks
per archive. Machine load varied. Do not attribute the difference between
passes to a specific edit.

Separate disk-to-report measurement of timing.load, limit 15, one ABBA
or BAAB block per archive. Includes reading, reconciliation and the full
single-run summary. Excludes comparison-only workload checks, terminal
rendering and JSON serialization. Verified equality of serialized reports
after each read. Four and twelve reads per version respectively.

| Inputs | Parent ms | Candidate ms | Time saved | Faster archives | Process CPU ms |
|---|---:|---:|---:|---:|---:|
| Four workers | 6900.06 | 6866.06 | 0.49% | 1/2 | 6500.00 → 6500.00 |
| NextDish | 5635.19 | 5386.64 | 4.41% | 5/6 | 5140.62 → 4859.38 |

On the four-worker group one archive regressed from 3976.28 to
4053.19 ms across its two reads. There is no consistent full-report
saving on those data. File caches, imports, process scheduling and load
were uncontrolled. Do not project these numbers onto test execution.

## Checks and commands

Ruff format and lint passed across 524 files. Mypy passed on 157 source
and script files and separately on six changed files. Python 3.10 syntax
and 56 parametrized [cases](../../../../tests/test_profile_ranking.py)
counted by AST. No pytest collection or execution, release or independent
review. Commands from the worktree root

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
from poll_context import ARCHIVES
for name in ARCHIVES[-1:]:
    clock=json.loads((z/name.removesuffix("-pairedcss")/name/"step-clock.json").read_text())
    with (suite/"runs"/name/"run.jsonl").open("rb") as stream:
        events=list(map(json.loads,stream))
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    ends=[e for e in events if e["kind"]=="step.end"]
    for e,r in zip(ends,clock,strict=True):
        assert r[0]==e["seq"]
        op=(e.get("operation") or {}).get("method")
        if not e["children"] and (e["status"]!="ok" or op=="expect_visible" and e["duration_ms"]>350):
            a=starts[e["proof_id"],e["step"]]
            print(e["case_id"],e["step"],op,e["status"],round(e["duration_ms"]),a.get("source_line"),r[-1].get("wait_for"),r[-1].get("get_attribute"))
    for e in events:
        if e["kind"]=="test.waits":
            v=e["by_op"].get("expect_visible",{})
            if v.get("ms",0)>1000: print('long',e['case_id'],str(v)[:380])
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
from testence.metrics import read_raw_run
from testence.evidence.reconcile import reconcile_events
from testence import profiling, _repeated_steps, timing_fingerprints
from time import perf_counter_ns
from types import ModuleType
import subprocess, statistics
def prior(name):
    key="testence.old_"+name
    m=sys.modules[key]=ModuleType(key)
    m.__package__="testence"
    data=subprocess.check_output(["git","show","f5d0414:src/testence/"+name+".py"])
    exec(compile(data,"before_"+name+".py","exec"),m.__dict__)
    return m
pair=[tuple(prior(name) for name in ("profiling","_repeated_steps","timing_fingerprints")),
      (profiling,_repeated_steps,timing_fingerprints)]
def project(mods,events,offline,limit):
    p,r,f=mods
    if not offline:
        return p.summarize(events,limit=limit)
    rep,fp=r.RepeatedSteps(),f.FingerprintReads()
    profile=p.summarize(events,repeated=rep,fingerprints=fp,limit=limit)
    return profile,rep.result(limit),fp.result(complete=True)
for folders in ([next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]):
    inputs=[]
    for folder in folders:
        events=reconcile_events(read_raw_run(folder))
        doc=project(pair[0],events,True,15)
        assert doc==project(pair[1],events,True,15)
        print(folder.name,len(events),doc[0]["steps"],doc[0]["unpaired_or_invalid"],doc[1]["groups"],doc[1]["omitted_steps"])
        inputs.append(events)
    for offline,limit in [(False,15),(True,15),(True,250)]:
        totals=[0,0]
        ratios=[]
        for i,events in enumerate(inputs):
            expected=None
            for b in range(3):
                first=(b+i)%2
                block=[0,0]
                for j in (first,1-first,1-first,first):
                    t=perf_counter_ns()
                    report=project(pair[j],events,offline,limit)
                    elapsed=perf_counter_ns()-t
                    block[j]+=elapsed
                    totals[j]+=elapsed
                    if expected is None: expected=report
                    assert report==expected
                ratios.append(1-block[1]/block[0])
        print("saved" if offline else "live path",limit,[round(n/1e6,3) for n in totals],
              round(100*(1-totals[1]/totals[0]),2),round(statistics.median(ratios)*100,2),
              sum(r>0 for r in ratios),len(ratios))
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
from testence.metrics import read_raw_run
from testence.evidence.reconcile import reconcile_events
from testence import profiling, _repeated_steps, timing_fingerprints
from time import perf_counter_ns
from types import ModuleType
import subprocess, statistics
def prior(name):
    key="testence.old_"+name
    m=sys.modules[key]=ModuleType(key)
    m.__package__="testence"
    data=subprocess.check_output(["git","show","f5d0414:src/testence/"+name+".py"])
    exec(compile(data,"before_"+name+".py","exec"),m.__dict__)
    return m
pair=[tuple(prior(name) for name in ("profiling","_repeated_steps","timing_fingerprints")),
      (profiling,_repeated_steps,timing_fingerprints)]
import time
from unittest.mock import patch
baseline=prior("timing")
baseline.RepeatedSteps=pair[0][1].RepeatedSteps
baseline.FingerprintReads=pair[0][2].FingerprintReads
for folders in ([next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]):
    wall=[0,0]
    cpu=[0,0]
    ratios=[]
    for i,folder in enumerate(folders):
        first=i%2
        expected=None
        block=[0,0]
        for j in (first,1-first,1-first,first):
            implementation=pair[j][0].Profiler
            with patch.object(profiling,"Profiler",implementation):
                c=time.process_time_ns()
                t=perf_counter_ns()
                value=(baseline,timing)[j].load(folder,profile_limit=15)
                elapsed=perf_counter_ns()-t
                cpu[j]+=time.process_time_ns()-c
            wall[j]+=elapsed
            block[j]+=elapsed
            data=json.dumps(value,ensure_ascii=False,allow_nan=False)
            if expected is None: expected=data
            assert data==expected
        ratios.append(1-block[1]/block[0])
        print(folder.name,[round(t/1e6,2) for t in block],flush=True)
    for sums in (wall,cpu):
        print([round(n/1e6,2) for n in sums],round(100*(1-sums[1]/sums[0]),2),flush=True)
    print("faster",sum(r>0 for r in ratios),len(ratios),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/profiling.py","src/testence/_repeated_steps.py","src/testence/timing_fingerprints.py","src/testence/timing_changes.py","src/testence/timing.py","tests/test_profile_ranking.py")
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
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy changed'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
for f in ["src/testence/profiling.py","src/testence/_repeated_steps.py","src/testence/timing_fingerprints.py","src/testence/timing_changes.py","src/testence/timing.py","tests/test_profile_ranking.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proof on an authorized interactive host

Confirm collision isolation on both sides of a comparison and at nested
depth, omission counts, repeated dropdown separation, stable ties and
full observer parity. Keep the [menu click study](click-seek.md) as the
next live path to investigate for NextDish.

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
$id=[guid]::NewGuid().ToString("N")
$lab="$z/s440-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_profile_ranking.py tests/test_profiling.py tests/test_repeated_steps.py tests/test_timing_selection.py tests/test_timing_fingerprints.py tests/test_timing_changes.py tests/test_timing_workload.py tests/test_reference_and_timing.py tests/test_release_corpus.py --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'profile checks'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
