# S8-525 · Compare both ends of a recorded call before reporting a speedup

28 December 2026. Windows 11, CPython 3.13.11. Testence
`codex/outcome-scopes`, parent `a695f4731564e0d2f915177975de266ada0e2b04`.
Pinned synthetic NextDish `135437be8b459b826ef19cc776fbc177b5686580`,
Playwright 1.62.0, Chromium Headless Shell. Offline report change only.
No application, replay, assurance, plan, CI/CD or release changes.

## Finding and change

The [context check](timing-contexts.md) and selection check already
covered two kinds of boundary disagreement. A step starting as click
and ending as fill could otherwise look identical to a normal fill in
the overall comparison. The position reader was stricter about method,
producer and engine. Neither comparison kept all clock settings.

[Both readers](../../../../src/testence/timing_bindings.py) now compare
the complete paired operations with only the legal dispatch transition.
Successful calls must go from not_called to returned. A failed step can
also end at not_called or raised. Reject malformed or unknown metadata
and validate both clock payloads separately to distinguish true from 1.
The signature includes producer, engine, method, selection mode, assertion
group or clock detail and outcome. Clock ticks keep their type. Browser
context numbering remains per attempt. A bounded cache holds up to 64
copies of successful string-only pairs per reader. Both dictionaries must
match the saved copies on each hit. Clock and context records bypass reuse.

The [workload](../../../../src/testence/timing_workload.py) groups typed
steps by signature, sorting all their variant positions with the original
ordinal, target and normalized context. Ordinals count intervening API and
untyped operations. Legacy end-only method and dispatch keep their
[original wire order](../../../../tests/test_workload_projection.py).
A legacy pair and a fully recorded pair cannot match. A record without
operations on either boundary remains untyped. Full declarations still
use their own encoder and validation. Only private, acyclic projections
built from scalar fields use the encoder without circular checks.

Recompute both workload summaries from the ledgers after upgrading.
Old summary pairs cannot reconstruct absent fields. The report emits
digest comparisons, with no producer, engine, target, group, clock
argument or context ID. This is a guard on recorded work. A driver return
alone cannot verify an action, a visible result or an independent read.

## Archive findings

Used 181 saved synthetic ledgers. In the boundary inventory, 14,824 typed
steps succeeded. On 12 failures the method returned and on eight it raised.
8,282 successful and 289 failed steps lacked operation fields. After
rebuilding, 106 workloads changed only their operations digest and 75
remained identical. All 16,290 pairwise decisions about matching this
digest stayed the same. No new invalid_operations flags in these archives.
There was no known inconsistent typed pair here. The proposed negative
controls still need execution.

The earlier and current position reports matched in full for six adjacent
comparisons (top 200). On the two 1,000-case four-worker archives
`r-20261225-202752-a55b62` and `r-20261225-202943-b3043e` this includes
3,996 positions and 2,996 adjacent pairs. Each of the five comparisons
of [NextDish y through ad](step-sources.md) retained 2,432 positions,
1,927 adjacent pairs and 46 repeated click groups. All six wall percentages
were withheld. The latest stored `s8295-chad-pairedcss` has 20 verified
cases and violations at CORE-455 s131, CORE-463 s45, CORE-458 s82 and
CORE-464 s142. The scale archives have 996 verified and four violated.

## Cost of building the comparison

The first draft took 274.513 vs 254.937 ms on NextDish. After adding
bounded reuse, the private row encoder and cheaper ordinal updates, a
preliminary sample gave 271.180 vs 284.473 ms. Final sample below.
Five ABBA cycles per archive group, median of ten calls per side.
Each call processes the whole group with describe on preloaded raw
and reconciled events. GC disabled during paired measurements.
The last two columns are medians of new/parent ratios by order.

| Group | Input bytes to operations digest, old → new | Parent ms | New ms | Old first | New first |
|---|---:|---:|---:|---:|---:|
| Two scale runs | 1,049,986 → 930,872 | 301.889 | 293.824 | 0.982 | 1.019 |
| Six NextDish modules | 2,448,810 → 2,130,024 | 303.922 | 285.350 | 0.967 | 0.903 |

The NextDish median fell 6.1%. Scale timings changed direction by order.
The serialized operations shrank 11.3% and 13.0% respectively. These
are in-memory comparison costs under variable load. No wall-time savings
for browser runs can be calculated from these data.

## Reproduce from the worktree

Ruff checked 606 files. Mypy passed on 163 source files and four changed
files with body checks. The [56 controls](../../../../tests/test_timing_dispatch.py)
are counted statically. Pytest and the latency gate are pending under
the device policy. No new run ID. Keep inputs in their ignored locations.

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
from testence.evidence.writer import EvidenceWriter,ledger_paths
from testence.evidence.sanitize import recorded_policy,sanitize
from collections import Counter
import hashlib
base=z/'pytest-full365'
names=['test_export_and_report_redact_0','test_export_masks_email_next_t0',
 'test_export_applies_the_policy0/with-policy','test_export_applies_the_policy0/plain',
 'test_fragment_policy_is_reappl0']
legacy=[base/name/"runs/r-legacy" for name in names]


paths=[p for group in groups for p in group]
for f in sorted(z.glob('pytest-full*/rerun-consumer*/runs/*/run.jsonl')):
    if any(s.endswith("current") for s in f.parts):continue
    if 'pytest-full155' <= f.parents[3].name <= 'pytest-full365':paths.append(f.parent)
for tag in ("negative-proof0","test_demo_run_accepts_green_an0","test_serial_input_requires_ver*","test_torn_tail_counts_towards_*"):
    paths+=sorted({p.parent for base in (z/"pytest-full365").glob(tag) for p in base.rglob("run*.jsonl")})
assert len(set(paths))==len(paths)==85
base=z/'pytest-full365'
roots=sorted({f.parent for f in base.rglob("run-gw*.jsonl") if not any(s.endswith("current") for s in f.parts)})
from testence.evidence import reader
all_roots=list(dict.fromkeys(paths+legacy+roots))
print("folders",len(all_roots))
from testence.evidence.reconcile import _reconcile
from testence import timing_workload as new, timing_changes as current
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
old=prior("timing_workload","a695f47")
former=prior("timing_changes","a695f47")
groups_changed=Counter()
data={}
edges=Counter()
stamps=Counter()
for root in all_roots:
    raw=reader.read_run_ledgers(root)
    events,_=_reconcile(raw,copy_events=True)
    before,after=old.describe(raw,events),new.describe(raw,events)
    diff=[k for k in before if before[k]!=after[k]]
    groups_changed[tuple(diff)]+=1
    assert diff in ([],["operations"])
    compare(dict(before,operations=after["operations"]),after,"workload")
    data[root]=before,after
    starts={}
    for e in events:
        if e['kind'] not in ("step.start","step.end"): continue
        key=(e.get("worker"),e.get("proof_id"),e.get("step"))
        if e["kind"]=="step.start":
            starts[key]=e
            continue
        s=starts.pop(key,None)
        if not s:continue
        a,b=s.get("operation",{}),e.get("operation",{})
        if not isinstance(a,dict) or not isinstance(b,dict):edges["malformed"]+=1;continue
        edges[e.get("status"),a.get("dispatch"),b.get("dispatch"),a==dict(b,dispatch="not_called") if a else None]+=1
        stamps[tuple(sorted(a)),tuple(sorted(b))]+=1
print(edges,groups_changed)
drift=0
for i,(before,after) in enumerate(data.values()):
    for left,right in list(data.values())[:i]:
        drift+=int((before["operations"]==left["operations"])!=(after["operations"]==right["operations"]))
print("pair comparison changes",drift)
assert drift==0
from testence.profiling import summarize
for group in groups:
    loaded=[]
    for root in group:
        idx=current.ComparedSteps()
        doc=timing.load(root,include_workload=True,_repeated=idx)
        legacy=former.ComparedSteps()
        summarize(_reconcile(reader.read_run_ledgers(root),copy_events=False)[0],repeated=legacy)
        loaded.append((doc,idx,legacy))
    for (a,x,x0),(b,y,y0) in zip(loaded,loaded[1:]):
        report=timing.compare(a,b)
        work=report["workload"]
        result=current.changes(x,y,report,200)
        prior_result=former.changes(x0,y0,report,200)
        compare(result,prior_result,"positions")
        print(work["wall_change_pct"],work["differences"],result["matched"],result.get("adjacent"),result.get("click_pairs",{}).get("groups"))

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
from testence.evidence import reader
from testence.evidence.reconcile import _reconcile
from testence import timing_workload as new, timing_changes as current
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
old=prior("timing_workload","a695f47")
former=prior("timing_changes","a695f47")

from time import perf_counter_ns
from statistics import median
import gc
for group in groups:
    jobs=[]
    totals=collections.Counter()
    for root in group:
        raw=reader.read_run_ledgers(root)
        events,_=_reconcile(raw,copy_events=True)
        for mod in (old,new):
            digest=mod._digest
            def size(rows):
                if isinstance(rows,list) and any("step.end" in row or "paired" in row for row in rows):
                    totals[mod.__name__]+=len(json.dumps(sorted(rows),separators=(",",":")))
                return digest(rows)
            mod._digest=size
            mod.describe(raw,events)
            mod._digest=digest
        jobs.append((raw,events))
    print("operation bytes",totals)
    times=[[],[]]
    gc.collect()
    gc.disable()
    try:
        for i in range(5):
            for j in (0,1,1,0):
                mod=(old,new)[j]
                t=perf_counter_ns()
                for raw,events in jobs: mod.describe(raw,events)
                times[j].append((perf_counter_ns()-t)/1e6)
    finally:
        gc.enable()
    print("ms",*[round(median(t),3) for t in times])
    print("pairs",*[round(median([a/b for a,b in zip(times[1][k::2],times[0][k::2])]),3) for k in (0,1)])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_timing_dispatch.py").read_text(encoding="utf-8"))
sets={s.targets[0].id:s.value.elts for s in node.body if isinstance(s,ast.Assign) and isinstance(s.value,(ast.List,ast.Tuple))}
print(sum(math.prod(len(sets[d.args[1].id] if isinstance(d.args[1],ast.Name) else d.args[1].elts) for d in f.decorator_list if isinstance(d,ast.Call)) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/timing_bindings.py","src/testence/timing_workload.py","src/testence/timing_changes.py","tests/test_timing_dispatch.py")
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
$env:MYPYPATH="$fw/src"
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs --explicit-package-bases @files
if($LASTEXITCODE){throw 'mypy changed'}
```

## Next serial proof on an authorized interactive host

Confirm all dispatch controls, legacy digest order, typed operation
positions, polling attribution, grouped reads and browser context reuse.
Then check SPA latency, full regression and examples with fresh processes.
Logs go in outputs/s8155-20261221/s525-<id>. Next audit whether a moved
or orphaned non-network test.waits summary can leave workload attribution
unchanged when the variant totals happen to match.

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
$lab="$z/s525-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_timing_dispatch.py tests/test_workload_projection.py tests/test_timing_contexts.py tests/test_timing_pairs.py tests/test_timing_aggregate.py tests/test_timing_identities.py tests/test_timing_workload.py tests/test_timing_groups.py tests/test_timing_changes.py tests/test_timing_selection.py tests/test_profiling.py --durations=40 --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -u bench/spa_latency.py *> "$lab/spa.log"
    if($LASTEXITCODE){throw 'SPA latency'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
