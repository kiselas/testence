# S8-528 · Lower peak memory for timing reports

28 December 2026. Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes`, parent `7c4a86a5455d5763364b2a88f58446ea2f987f47`.
NextDish `135437be8b459b826ef19cc776fbc177b5686580`. Only offline reporting
changed. The browser, UI actions, evidence rules, plans, CI and release
remain unchanged.

## Why this change

[Outcome comparison](timing-outcomes.md) transfers validated summaries to
the timing report. Of 2,439 summaries from 181 sanitized archives, 2,433
needed no diagnostics beyond outcomes and deadlines. The [reader](../../../../src/testence/timing_waits.py)
now creates the extra counters only for grouped checks or diagnostic keys.
It checks even misplaced metrics. An invalid metric stays suppressed on merge.
Totals and ordered operation buckets share one pass in integer tenths.
After computing the global metrics, the [report](../../../../src/testence/timing.py)
releases each test's intermediate counters as the final row is produced.
Reversing the sorted list before popping keeps ties stable.

All 181 complete report objects matched the parent, including workload and
profiling, as did 2,439 individual wait rows and their aggregate in both
orders. The comparison checks types, values and serialized field order.
All archived wait partitions were valid. Damaged optional groups and late
invalid partitions need the [new controls](../../../../tests/test_wait_storage.py).
Last NextDish archive `s8295-chad-pairedcss` still has CORE-455 s131,
CORE-463 s45, CORE-458 s82 and CORE-464 s142 violated. No new run ID.

## Measurements

Warm modules first. Start tracemalloc after loading and reconciling events.
Peak Python bytes include the returned objects, excluding previously loaded
events, disk reads, browsers and other processes. Two observations each in
parent, current, current, parent order. Table uses larger peaks.

| Archive | Stage | Parent | Current | Reduction |
|---|---|---:|---:|---:|
| r-20261225-202752-a55b62, 1,000 tests | Decoded waits | 1,831,128 | 1,335,064 | 27.1% |
| Same | Report with workload | 12,712,637 | 9,410,801 | 26.0% |
| s8295-chad-pairedcss, 24 tests | Decoded waits | 87,976 | 76,536 | 13.0% |
| Same | Report with workload | 1,761,230 | 1,749,790 | 0.6% |

Timing measured separately with GC disabled inside timed loops. Each cell
shows parent → current median ms for the [whole archive group](timing-dispatch.md).
The scale group also includes r-20261225-202943-b3043e. Four ABBA cycles
for reports, six for isolated decoding and rendering of wait rows including
totals. The isolated NextDish block averages four passes per observation.
The isolated measurement omits rerun handling and unrelated report work.

| Group | Process | Wait rows | Report with workload |
|---|---:|---:|---:|
| Two four-worker archives of 1,000 tests | 1 | 156.689 → 125.449 | 658.656 → 650.858 |
| Same | 2 | 147.375 → 119.473 | 767.059 → 729.314 |
| Six NextDish archives y through ad | 1 | 22.723 → 18.791 | 571.382 → 560.496 |
| Same | 2 | 22.020 → 16.971 | 576.737 → 633.916 |

Keep for lower peak memory and 17–23% lower isolated wait cost. The full
NextDish report ranged from 1.9% faster to 9.9% slower. In the slower
process both orderings regressed. The scale group had lower medians but
one paired ordering rose 0.4%. Do not claim a consistent full-report gain
or extrapolate these milliseconds to browser runtime. Next split workload
and profiling CPU cost on the same archives and retain strict parity.
Prioritize the outstanding serial browser checks before a release decision.

## Reproduce from the worktree

Ruff checked 609 files. Mypy passed on 163 source files and three changed
files with body checks. The 19 additional controls were counted by AST.
No background pytest, browser or SPA runs on the primary laptop under
device policy. Archive reads are local. Repeat the third and fourth Python
blocks in fresh processes for the second timing observations.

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
from testence.evidence import reader
from testence.evidence.reconcile import _reconcile
from testence import timing_workload as new, timing_waits as waits
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
rev="7c4a86a"
old_waits=prior("timing_waits",rev)
previous=sys.modules["testence.timing_waits"]
try:
    sys.modules["testence.timing_waits"]=old_waits
    old=prior("timing_workload",rev)
    old.NetworkWorkload=prior("timing_network",rev).NetworkWorkload
    baseline=prior("timing",rev)
finally:sys.modules["testence.timing_waits"]=previous
def project(root,events,ends,shards,j):
    decoded={}
    workload,report=[(old,baseline),(new,timing)][j]
    work=workload.describe_shards(shards,events,_decoded=decoded)
    return report._from_reconciled(root,events,ends,workload=work,_decoded=decoded)
def job(root):
    shards=new.ShardSummary()
    ev,ends=_reconcile(reader.read_run_ledgers(root),copy_events=False,observe=shards.observe)
    return root,ev,ends,shards
def identical(a,b):
    compare(a,b,"report")
    assert json.dumps(a)==json.dumps(b)
samples=[[],[]]
for root in all_roots:
    inputs=job(root)
    identical(project(*inputs,0),project(*inputs,1))
    for e in inputs[1]:
        if e['kind']!='test.waits':continue
        reports=[]
        for i,module in enumerate((old_waits,waits)):
            sample=module.WaitOutcomes()
            sample.observe(e)
            samples[i].append(sample)
            reports.append(module.wait_row([sample],complete=True))
        identical(*reports)
print("rows",len(samples[0]),"sparse",sum(x.details is None for x in samples[1]),"invalid",sum(x.invalid for x in samples[1]))
for seq in (samples,[list(reversed(s)) for s in samples]):
    identical(old_waits.wait_row((x for x in seq[0] if not x.invalid),complete=True),waits.wait_row((x for x in seq[1] if not x.invalid),complete=True))
print("identical")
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
from testence import timing_workload as new, timing_waits as waits
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
rev="7c4a86a"
old_waits=prior("timing_waits",rev)
previous=sys.modules["testence.timing_waits"]
try:
    sys.modules["testence.timing_waits"]=old_waits
    old=prior("timing_workload",rev)
    old.NetworkWorkload=prior("timing_network",rev).NetworkWorkload
    baseline=prior("timing",rev)
finally:sys.modules["testence.timing_waits"]=previous
def project(root,events,ends,shards,j):
    decoded={}
    workload,report=[(old,baseline),(new,timing)][j]
    work=workload.describe_shards(shards,events,_decoded=decoded)
    return report._from_reconciled(root,events,ends,workload=work,_decoded=decoded)
def job(root):
    shards=new.ShardSummary()
    ev,ends=_reconcile(reader.read_run_ledgers(root),copy_events=False,observe=shards.observe)
    return root,ev,ends,shards
import gc,tracemalloc
def decode(records,j):
    cls=(old_waits,waits)[j].WaitOutcomes
    result={}
    for e in records:
        x=cls()
        x.observe(e)
        result[id(e)]=x
    return result
for root in (groups[0][0],groups[1][-1]):
    inputs=job(root)
    records=[e for e in inputs[1] if e["kind"]=="test.waits"]
    print(root.name,len(records))
    for label,fn in (('decoded',lambda j:decode(records,j)),('project',lambda j:project(*inputs,j))):
        for j in (0,1): fn(j)
        for j in (0,1,1,0):
            gc.collect()
            tracemalloc.start()
            result=fn(j)
            memory=tracemalloc.get_traced_memory()
            tracemalloc.stop()
            del result
            print(label,j,*memory)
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
from testence import timing_workload as new, timing_waits as waits
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
rev="7c4a86a"
old_waits=prior("timing_waits",rev)
previous=sys.modules["testence.timing_waits"]
try:
    sys.modules["testence.timing_waits"]=old_waits
    old=prior("timing_workload",rev)
    old.NetworkWorkload=prior("timing_network",rev).NetworkWorkload
    baseline=prior("timing",rev)
finally:sys.modules["testence.timing_waits"]=previous
def project(root,events,ends,shards,j):
    decoded={}
    workload,report=[(old,baseline),(new,timing)][j]
    work=workload.describe_shards(shards,events,_decoded=decoded)
    return report._from_reconciled(root,events,ends,workload=work,_decoded=decoded)
def job(root):
    shards=new.ShardSummary()
    ev,ends=_reconcile(reader.read_run_ledgers(root),copy_events=False,observe=shards.observe)
    return root,ev,ends,shards
from time import perf_counter_ns
from statistics import median
import gc
for group in groups:
    jobs=[job(root) for root in group]
    for inputs in jobs:compare(project(*inputs,0),project(*inputs,1),"report")
    times=[[],[]]
    gc.collect()
    gc.disable()
    try:
        for i in range(4):
            for j in (0,1,1,0):
                t=perf_counter_ns()
                for inputs in jobs:project(*inputs,j)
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
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from testence.evidence import reader
from testence.evidence.reconcile import _reconcile
from testence import timing_workload as new, timing_waits as waits
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
rev="7c4a86a"
old_waits=prior("timing_waits",rev)
previous=sys.modules["testence.timing_waits"]
try:
    sys.modules["testence.timing_waits"]=old_waits
    old=prior("timing_workload",rev)
    old.NetworkWorkload=prior("timing_network",rev).NetworkWorkload
    baseline=prior("timing",rev)
finally:sys.modules["testence.timing_waits"]=previous
def project(root,events,ends,shards,j):
    decoded={}
    workload,report=[(old,baseline),(new,timing)][j]
    work=workload.describe_shards(shards,events,_decoded=decoded)
    return report._from_reconciled(root,events,ends,workload=work,_decoded=decoded)
def job(root):
    shards=new.ShardSummary()
    ev,ends=_reconcile(reader.read_run_ledgers(root),copy_events=False,observe=shards.observe)
    return root,ev,ends,shards
import gc
from statistics import median
from time import perf_counter_ns,process_time_ns
def render(module,records):
    samples=[]
    for event in records:
        x=module.WaitOutcomes()
        x.observe(event)
        samples.append(x)
    return module.wait_row(iter(samples),complete=True),[module.wait_row([x],complete=True) for x in samples]
for group in groups:
    jobs=[[e for e in job(root)[1] if e["kind"]=="test.waits"] for root in group]
    for records in jobs:
        compare(render(old_waits,records),render(waits,records),"waits")
    loops=1 if len(group)==2 else 4
    wall=[[],[]]
    cpu=[[],[]]
    gc.collect()
    gc.disable()
    try:
        for i in range(6):
            for j in (0,1,1,0):
                module=(old_waits,waits)[j]
                s=process_time_ns()
                t=perf_counter_ns()
                for _ in range(loops):
                    for records in jobs:render(module,records)
                wall[j].append((perf_counter_ns()-t)/loops/1e6)
                cpu[j].append((process_time_ns()-s)/loops/1e6)
    finally:
        gc.enable()
    print("ms",*[round(median(t),3) for t in wall], "cpu",*[round(sum(t)/len(t),3) for t in cpu])
    print("pairs",*[round(median([a/b for a,b in zip(wall[1][k::2],wall[0][k::2])]),3) for k in (0,1)])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_wait_storage.py").read_text(encoding="utf-8"))
sets={s.targets[0].id:s.value.elts for s in node.body if isinstance(s,ast.Assign) and isinstance(s.value,(ast.List,ast.Tuple))}
print(sum(math.prod(len(sets[d.args[1].id] if isinstance(d.args[1],ast.Name) else d.args[1].elts) for d in f.decorator_list if isinstance(d,ast.Call)) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/timing.py","src/testence/timing_waits.py","tests/test_wait_storage.py")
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

Confirm deadline-only rows, all grouped conditions, sparse and corrupted
metrics, stable ties, predecoded outcomes, incomplete reports, then run
the SPA gate, full regression and examples. Logs under
`outputs/s8155-20261221/s528-<id>`.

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
$lab="$z/s528-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_wait_storage.py tests/test_wait_projection.py tests/test_wait_summary.py tests/test_hidden_probes.py tests/test_wait_deadlines.py tests/test_timing_outcome_comparison.py tests/test_timing_peaks.py tests/test_timing_owners.py tests/test_timing_network.py tests/test_timing_dispatch.py tests/test_workload_projection.py tests/test_timing_contexts.py tests/test_timing_pairs.py tests/test_timing_aggregate.py tests/test_timing_identities.py tests/test_timing_workload.py tests/test_timing_groups.py tests/test_timing_changes.py tests/test_timing_selection.py tests/test_profiling.py --durations=40 --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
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
