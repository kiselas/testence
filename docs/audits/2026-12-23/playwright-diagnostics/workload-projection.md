# S8-437 · Cost of identifying repeated work in timing reports

27 December 2026. Parent `b731d049de42f0c1a1869ea8798775c4a6693281`
on `codex/outcome-scopes`. Windows 11, CPython 3.13.11. Reused the
[eight sanitized S8-436 archives](timing-bindings.md). NextDish
`135437be8b459b826ef19cc776fbc177b5686580`, Chromium Headless Shell,
Playwright 1.62.0, one worker. The two 1,000-case archives used four
workers. This is report processing only. No live engine or application,
plan, CI or release changes.

## Rejected shortcut

The 1,000-case run had six inventories including starts and ends.
NextDish had three. Tried a per-report lookup by an unsorted JSON digest
of the projected fields. Each group in a single report had only one
distinct lookup key, so all but the first lookup could reuse the
canonical digest. Even in that favorable case both groups took longer.
Milliseconds summed for two reads per archive, isolated binding digests.

| Group | Direct | With lookup |
|---|---:|---:|
| Four workers | 220.452 | 223.616 |
| NextDish | 156.963 | 187.371 |

Kept [canonical encoding](../../../../src/testence/timing_bindings.py)
on every input. This preserves independent snapshots, numeric types and
the order of arrays. No reliance on equality of mutable Python objects.

## Changes retained

[Workload summary](../../../../src/testence/timing_workload.py) now
reuses the project, case and variant tuple of a valid active attempt
only after the eight-field scope check on the operation. For malformed
scopes, preserve the original event's diagnostic values even when
`True == 1`. Reuse the operation ordinal. Read the fixed declaration
and observation fields directly, keeping defaults and tuple order.
Record every worker, including a worker whose only event is a note.
Handle page creation notes before branching on other event types.

Use direct list equality first for starts and completions, retaining the
multiset comparison when finish order differs. Compare multiplicities
once per distinct ordered node list. Worker counts and every individual
worker's bindings are still checked. Steps, assertion evidence and
API calls are read separately. No digest or report schema changes.

The first scale archive contained 12,024 notes and 3,000 phase events
out of 27,047 rows. NextDish ad had 4,900 step boundaries, 1,063
assertion events and 24 API events out of 7,149 rows.

## Results

Compared the complete workload dictionaries for equality over already
decoded and reconciled events. Three blocks per archive, two reads
per version in each block. Alternated ABBA and BAAB. Wall times exclude
reading, reconciliation and comparison of the output. A block counts
as faster when its two candidate reads sum to less than the two parent reads.

| Group | Reads per version | Parent sum ms | New sum ms | Median read ms, old → new | Faster blocks | Total reduction |
|---|---:|---:|---:|---:|---:|---:|
| Four workers | 12 | 2,273.739 | 2,045.490 | 193.035 → 168.067 | 5/6 | 10.04% |
| NextDish | 36 | 2,195.257 | 1,987.464 | 60.210 → 53.889 | 14/18 | 9.47% |

One earlier development pass without the early note and phase branches
showed 2.09% and 9.30% respectively. Load varied. Avoid attributing the
difference between passes to one branch.

Separately measured `timing.compare_runs(..., profile_limit=5)` from disk,
including parsing, reconciliation and step matching, excluding final CLI
rendering. Each pass used a fresh process, with opposite starting orders.
Compared serialized report strings for every pair in each pass.

| Group and order for first pair | Parent ms | Candidate ms | Change in summed time |
|---|---|---|---:|
| Four workers ABBA | 3310.90, 3755.09 | 2640.06, 3114.37 | −18.56% |
| Four workers BAAB | 3840.45, 3776.15 | 3659.18, 3611.13 | −4.55% |
| NextDish ABBA | 799.36, 869.99, 853.44, 953.50, 911.98, 848.87 | 812.70, 746.45, 839.76, 984.81, 857.01, 896.14 | −1.91% |
| NextDish BAAB | 705.96, 981.47, 889.76, 1125.78, 978.36, 1066.43 | 752.10, 765.97, 1036.45, 945.17, 1094.19, 1013.11 | −2.45% |

The second pass used 7453.12 → 7046.88 ms of process CPU in the large
group and 5468.75 → 5390.62 ms on NextDish. Load, imports, file cache
and allocator state are uncontrolled. The largest apparent reduction
exceeds the isolated savings by a wide margin. Do not extrapolate it
to other archives, a six-hour suite or replay time.

| Pair | Verified on each side | Matched successful steps | Suite percentage |
|---|---:|---:|---|
| r-20261225-202752-a55b62 → r-20261225-202943-b3043e | 996 | 3,996 | withheld |
| s8295-ch{y,z}, {aa,ab}, {ac,ad} with -pairedcss | 20 | 2,432 | withheld |

All serialized comparisons matched the parent. Last input
`s8295-chad-pairedcss`. The [existing failures](../collection-guard/ledger-pool.md)
in CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142 remain.
The S8-436 reasons for withholding percentages are unchanged.

## Reproduce from D:/Projects/testence-s873

Inputs under the selected run directories are the original manifests
and run*.jsonl files. No raw evidence saved here. Ruff passed on 519
files, mypy on 157. [16 regression cases](../../../../tests/test_workload_projection.py)
counted by AST. SwarmLift returned HTTP 429 on delegation. No external
review or new pytest or browser run under the background rules.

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
from testence.metrics import read_raw_run
for folder in [next((z/"scale306/0-full/runs").iterdir()),suite/'runs'/ARCHIVES[-1]]:
    raw=read_raw_run(folder)
    print(folder.name,collections.Counter(e.get("kind") for e in raw))
    print("by worker",collections.Counter(e['worker'] for e in raw), "nodes",len(set(e.get('nodeid') for e in raw)))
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
from testence import timing_bindings as b
from time import perf_counter_ns
from statistics import median
stable=b._encode
plain=json.JSONEncoder(allow_nan=False,sort_keys=False,ensure_ascii=False,separators=(",",":")).encode
for folders in ([next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]):
    totals=[[],[]]
    for folder in folders:
        raw=read_raw_run(folder)
        events=reconcile_events(raw)
        parts=[e['cases'] for e in raw if e['kind']=='collection.end']
        parts += [[e for e in events if e['kind']==k] for k in ('test.start','test.end')]
        def take(i):
            b._encode=plain if i else stable
            start=perf_counter_ns()
            if i:
                # One-entry cache per report. Different raw order requires canonicalization.
                cache={}
                def stamp(rows):
                    key=b.binding_digest(rows)
                    if key not in cache:
                        b._encode=stable
                        cache[key]=b.binding_digest(rows)
                        b._encode=plain
                    return cache[key]
            else:
                stamp=b.binding_digest
            out=[stamp(rows) for rows in parts]
            totals[i].append((perf_counter_ns()-start)/1e6)
            return out, len(cache) if i else 0
        for a in (0,1):
            first,count=take(a)
            other,count2=take(1-a)
            if first!=other: raise ValueError(folder.name)
        print(folder.name,len(parts),count+count2)
        b._encode=stable
    for ts in totals:
        print("sum and median",round(sum(ts),3),round(median(ts),3))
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
from testence import timing_workload as current
from time import perf_counter_ns
from types import ModuleType
import subprocess
base=ModuleType("testence.before")
base.__package__="testence"
exec(compile(subprocess.check_output(["git","show","b731d04:src/testence/timing_workload.py"]),"before.py","exec"),base.__dict__)
from statistics import median
for folders in ([next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]):
    totals=[[],[]]
    ratios=[]
    for i,folder in enumerate(folders):
        raw=read_raw_run(folder)
        logical=reconcile_events(raw)
        expected=None
        for rep in range(3):
            order=[(i+rep)%2,1-(i+rep)%2]
            pair=[0,0]
            for j in (*order,*reversed(order)):
                proj=(base,current)[j]
                t=perf_counter_ns()
                report=proj.describe(raw,logical)
                elapsed=perf_counter_ns()-t
                totals[j].append(elapsed/1e6)
                pair[j]+=elapsed
                if expected is None: expected=report
                if report!=expected: raise ValueError([k for k in expected if expected[k]!=report[k]])
            ratios.append(1-pair[1]/pair[0])
        print(folder.name,len(raw),report["verified"],report["confirmed"],report["bindings"][:12])
    print("ms before/after",[[len(ts),round(sum(ts),3),round(median(ts),3)] for ts in totals])
    print("pair median, faster, pairs, total %",round(100*median(ratios),2),sum(r>0 for r in ratios),len(ratios),round(100*(1-sum(totals[1])/sum(totals[0])),2))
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
from testence import timing_workload as current
from time import perf_counter_ns
from types import ModuleType
import subprocess
base=ModuleType("testence.before")
base.__package__="testence"
exec(compile(subprocess.check_output(["git","show","b731d04:src/testence/timing_workload.py"]),"before.py","exec"),base.__dict__)
import testence
from statistics import median
from contextlib import contextmanager
@contextmanager
def version(module):
    saved=testence.timing_workload
    key="testence.timing_workload"
    try:
        sys.modules[key]=testence.timing_workload=module
        yield
    finally:
        sys.modules[key]=testence.timing_workload=saved
for pairs in ([[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")]],
             [[suite/"runs"/a,suite/"runs"/b] for a,b in zip(ARCHIVES[::2],ARCHIVES[1::2],strict=True)]):
    totals=[[],[]]
    for i,pair in enumerate(pairs):
        expected=None
        for j in (i%2,1-i%2,1-i%2,i%2):
            with version([base,current][j]):
                if sys.modules["testence.timing_workload"] is not [base,current][j]: raise ValueError()
                t=perf_counter_ns()
                doc=timing.compare_runs(*pair,profile_limit=5)
                totals[j].append((perf_counter_ns()-t)/1e6)
            data=json.dumps(doc,ensure_ascii=False,allow_nan=False)
            if expected is None: expected=data
            if data!=expected: raise ValueError("report changed")
        print(pair[-1].name,doc["workload"]["wall_change_pct"],doc["step_changes"]["matched"])
    print([[round(n,2) for n in group] for group in totals])
    print("sum change %",round(100*(sum(totals[1])/sum(totals[0])-1),2))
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
from testence import timing_workload as current
from time import perf_counter_ns,process_time_ns
from types import ModuleType
import subprocess
base=ModuleType("testence.before")
base.__package__="testence"
exec(compile(subprocess.check_output(["git","show","b731d04:src/testence/timing_workload.py"]),"before.py","exec"),base.__dict__)
import testence
from statistics import median
from contextlib import contextmanager
@contextmanager
def version(module):
    saved=testence.timing_workload
    key="testence.timing_workload"
    try:
        sys.modules[key]=testence.timing_workload=module
        yield
    finally:
        sys.modules[key]=testence.timing_workload=saved
for pairs in ([[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")]],
             [[suite/"runs"/a,suite/"runs"/b] for a,b in zip(ARCHIVES[::2],ARCHIVES[1::2],strict=True)]):
    totals=[[],[]]
    cpu=[[],[]]
    for i,pair in enumerate(pairs):
        expected=None
        for j in (1-i%2,i%2,i%2,1-i%2):
            with version([base,current][j]):
                if sys.modules["testence.timing_workload"] is not [base,current][j]: raise ValueError()
                c=process_time_ns()
                t=perf_counter_ns()
                doc=timing.compare_runs(*pair,profile_limit=5)
                totals[j].append((perf_counter_ns()-t)/1e6)
                cpu[j].append((process_time_ns()-c)/1e6)
            data=json.dumps(doc,ensure_ascii=False,allow_nan=False)
            if expected is None: expected=data
            if data!=expected: raise ValueError("report changed")
        print(pair[-1].name,doc["workload"]["wall_change_pct"],doc["step_changes"]["matched"])
    print([[round(n,2) for n in group] for group in totals])
    print("sum change %",round(100*(sum(totals[1])/sum(totals[0])-1),2))
    print("CPU ms", [round(sum(group),2) for group in cpu])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/timing_workload.py","tests/test_workload_projection.py")
& .venv/Scripts/ruff.exe format --no-cache @files
if($LASTEXITCODE){throw 'format'}
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'format all'}
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'lint all'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
if($LASTEXITCODE){throw 'mypy'}
git diff --check
if($LASTEXITCODE){throw 'diff'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,math
tree=ast.parse(Path("tests/test_workload_projection.py").read_text())
print(sum(math.prod(len(d.args[1].elts) for d in n.decorator_list)
          for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proving commands

Run sequentially in an authorized interactive session. Preserve the
first failure and logs in the fresh folder. Check the original timing
tests alongside the new worker, order, digest and malformed scope cases.
For the next latency investigation, return to the
[menu lookup experiment](click-seek.md). This change cannot resolve
the question of lost time before the first pointer attempt.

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
$lab="$z/s437-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_workload_projection.py tests/test_timing_bindings.py tests/test_collection_counts.py tests/test_owned_ledger.py tests/test_timing_workload.py tests/test_timing_changes.py tests/test_timing_network.py --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'binding comparison'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
