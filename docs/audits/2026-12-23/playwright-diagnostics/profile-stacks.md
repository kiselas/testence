# S8-529 · Index one top frame per active attempt in the profiler

28 December 2026 on Windows 11 with CPython 3.13.11 and Playwright 1.62.0.
Testence `codex/outcome-scopes`, parent `d54bc24ed4fddd62052e6ec6fccd84b45285259b`.
Synthetic NextDish `135437be8b459b826ef19cc776fbc177b5686580`. No new run ID.
No change to the browser, pytest replay, plan, assertion credit, CI/CD or release.

## Observation and decision

[Last time](wait-storage.md) the cost of the full in-memory report varied.
On the parent, cProfile attributed 0.892 s cumulatively to Profiler.feed
and 0.601 s to describe_shards across six NextDish archives. The two
scale archives gave 0.701 s and 0.729 s. These are instrumented costs
used only to locate work. See the uninstrumented split below.

Both four-worker runs (r-20261225-202752-a55b62 and r-20261225-202943-b3043e)
had only root steps. That meant 8,000 short-lived lists for 8,000 steps.
Of 16,000 step events, 11,030 changed owner or started a stream.
NextDish y through ad had 14,700 steps with 7,236 roots and 13,860
leaves. Only 144 of 29,400 events started a new owner sequence. Caching
one last owner would serve these populations differently.

The [profiler](../../../../src/testence/profiling.py) now indexes the top
frame by worker, test and attempt. Frames link to their parents. They
hold their actual depth so a malformed declared depth cannot create
phantom levels. A replacement walks only the discarded frames. A
completed root releases its key. An orphan end allocates no empty
stack. Existing strict ID, depth, timing and child count rules still apply
before delivery to repeat and fingerprint consumers. The former internal
`Profiler.stacks` container has been replaced by private `_tops`.
Downstream code reading those internals directly would need adjustment.

## Evidence

181 sanitized reports with workload data matched the parent in types,
values and serialized field order. Standalone profiles also matched.
At each of 46,836 step boundaries, counts of open frames by owner and
running error, collision and valid step totals matched. There were 23,338
ranked or rankable steps, 85 incomplete or invalid records and no ID
collisions. In two observations the old dictionary also held an empty
entry. These are observations across boundaries, not a count of distinct
owners. The latest archive s8295-chad-pairedcss still records violations
CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

Two fresh processes. Median elapsed ms and mean process CPU ms across
the entire group. GC disabled during measurement. Four ABBA cycles for
profiles. Solo uses the standalone profile. Paired additionally collects
repeat and fingerprint diagnostics. The workload row is a control with
the same describe_shards implementation in both positions, four AB cycles.
It includes decoding the wait outcomes. These stages exclude disk I/O,
reconciliation and other report sections.

| Group | Process | Stage | Elapsed A → B | CPU A → B |
|---|---:|---|---:|---:|
| 2 × 1,000 | 1 | Workload | 284.67 → 272.98 | 273.44 → 277.34 |
| | 1 | Solo | 138.60 → 131.16 | 140.62 → 132.81 |
| | 1 | Paired | 199.95 → 197.82 | 199.22 → 193.36 |
| | 2 | Workload | 272.39 → 244.91 | 265.62 → 242.19 |
| | 2 | Solo | 139.30 → 121.44 | 138.67 → 128.91 |
| | 2 | Paired | 202.92 → 181.91 | 201.17 → 179.69 |
| 6 × NextDish | 1 | Workload | 198.79 → 206.42 | 207.03 → 203.12 |
| | 1 | Solo | 116.34 → 116.57 | 109.38 → 107.42 |
| | 1 | Paired | 223.59 → 219.08 | 210.94 → 216.80 |
| | 2 | Workload | 254.05 → 234.15 | 257.81 → 234.38 |
| | 2 | Solo | 112.20 → 102.32 | 107.42 → 103.52 |
| | 2 | Paired | 236.94 → 213.50 | 232.42 → 207.03 |

The unchanged control moved by up to 10.1%. Repeat with five ABBA
cycles per archive, comparing adjacent paired profile observations.

| Group | Process | Faster pairs | Median B/A | AB only | BA only |
|---|---:|---:|---:|---:|---:|
| Scale | 1 | 9/20 | 1.0176 | 0.9549 | 1.0245 |
| Scale | 2 | 14/20 | 0.9623 | 0.9886 | 0.9424 |
| NextDish | 1 | 40/60 | 0.9490 | 0.9389 | 0.9655 |
| NextDish | 2 | 36/60 | 0.9800 | 0.9399 | 0.9950 |

Keep for bounded orphan handling and fewer allocations. The NextDish
profile took 2.0–5.1% less time by this measure. Scale ranged from 1.8%
slower to 3.8% faster. Neither series establishes faster browser execution.
Next return to the recorded Playwright interaction timings and prioritize
avoidable round trips by aggregate cost. Preserve visible outcomes,
actionability, attribution and the original deadline.

## Reproduce from the worktree

The first two inspections used the parent. Run the comparisons on this
revision and repeat blocks four and five in fresh processes. Ruff passed
610 files and mypy passed 163 source files plus the two changed files.
[29 new checks](../../../../tests/test_profile_stacks.py) counted by AST
await execution. No background pytest or browser runs under host policy.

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
from testence.evidence import reader
from testence.evidence.reconcile import _reconcile
from testence import timing_workload as new, timing_waits as waits
def job(root):
    shards=new.ShardSummary()
    ev,ends=_reconcile(reader.read_run_ledgers(root),copy_events=False,observe=shards.observe)
    return root,ev,ends,shards
def project(inputs):
    root,ev,ends,shards=inputs
    decoded={}
    workload=new.describe_shards(shards,ev,_decoded=decoded)
    return timing._from_reconciled(root,ev,ends,workload=workload,_decoded=decoded)

from collections import Counter
for group in groups:
    jobs=[job(root) for root in group]
    c=Counter()
    for _,events,_,_ in jobs:
        last=None
        for e in events:
            if e['kind'] not in ('step.start','step.end'):continue
            owner=(e.get('worker'),e.get('test') or e.get('nodeid'),e.get('attempt_id'))
            c['switch' if owner!=last else 'same']+=1
            last=owner
            if e['kind']=='step.end':
                c[e.get('depth',0)]+=1
                c['leaf']+=int(not e.get('children'))
    print(c)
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
def job(root):
    shards=new.ShardSummary()
    ev,ends=_reconcile(reader.read_run_ledgers(root),copy_events=False,observe=shards.observe)
    return root,ev,ends,shards
def project(inputs):
    root,ev,ends,shards=inputs
    decoded={}
    workload=new.describe_shards(shards,ev,_decoded=decoded)
    return timing._from_reconciled(root,ev,ends,workload=workload,_decoded=decoded)

import cProfile,pstats
for group in groups:
    jobs=[job(root) for root in group]
    for inputs in jobs:project(inputs)
    pr=cProfile.Profile()
    pr.enable()
    for inputs in jobs:project(inputs)
    pr.disable()
    pstats.Stats(pr).strip_dirs().sort_stats('tottime').print_stats(18)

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
def job(root):
    shards=new.ShardSummary()
    ev,ends=_reconcile(reader.read_run_ledgers(root),copy_events=False,observe=shards.observe)
    return root,ev,ends,shards
def project(inputs):
    root,ev,ends,shards=inputs
    decoded={}
    workload=new.describe_shards(shards,ev,_decoded=decoded)
    return timing._from_reconciled(root,ev,ends,workload=workload,_decoded=decoded)

from testence import profiling
from testence._repeated_steps import RepeatedSteps
from testence.timing_fingerprints import FingerprintReads
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
old=prior("profiling","d54bc24")
current=profiling.Profiler
def profile(module,events,mode):
    if mode=='solo':return module.summarize(events)
    repeats=RepeatedSteps()
    reads=FingerprintReads()
    out=module.summarize(events,repeated=repeats,fingerprints=reads)
    return out,repeats.result(15),reads.result(complete=True)

stats=Counter()
for root in all_roots:
    inputs=job(root)
    try:
        profiling.Profiler=old.Profiler
        left=project(inputs)
    finally:
        profiling.Profiler=current
    right=project(inputs)
    compare(left,right,"report")
    assert json.dumps(left)==json.dumps(right)
    a,b=old.Profiler(),current()
    for e in inputs[1]:
        a.feed(e)
        b.feed(e)
        if e['kind'] not in ('step.start','step.end'):continue
        sizes={k:len(v) for k,v in a.stacks.items() if v}
        assert sizes=={k:v.depth+1 for k,v in b._tops.items()}
        assert (a.incomplete,a.id_collisions,a.step_count)==(b.incomplete,b.id_collisions,b.step_count)
        stats['edges']+=1
        stats['empty slots']+=len(a.stacks)-len(sizes)
    compare(a.result(),b.result(),"standalone")
    stats.update({k:b.result().get(k,0) for k in ('steps','unpaired_or_invalid','id_collisions')})
print(stats)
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
def job(root):
    shards=new.ShardSummary()
    ev,ends=_reconcile(reader.read_run_ledgers(root),copy_events=False,observe=shards.observe)
    return root,ev,ends,shards
def project(inputs):
    root,ev,ends,shards=inputs
    decoded={}
    workload=new.describe_shards(shards,ev,_decoded=decoded)
    return timing._from_reconciled(root,ev,ends,workload=workload,_decoded=decoded)

from testence import profiling
from testence._repeated_steps import RepeatedSteps
from testence.timing_fingerprints import FingerprintReads
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
old=prior("profiling","d54bc24")
current=profiling.Profiler
def profile(module,events,mode):
    if mode=='solo':return module.summarize(events)
    repeats=RepeatedSteps()
    reads=FingerprintReads()
    out=module.summarize(events,repeated=repeats,fingerprints=reads)
    return out,repeats.result(15),reads.result(complete=True)

from time import perf_counter_ns,process_time_ns
from statistics import median,mean
import gc
for group in groups:
    jobs=[job(root) for root in group]
    for mode in ('workload','solo','paired'):
        def measure(j):
            for _,events,_,shards in jobs:
                if mode=='workload':new.describe_shards(shards,events,_decoded={})
                else:profile((old,profiling)[j],events,mode)
        for j in (0,1):measure(j)
        wall=[[],[]]
        cpu=[[],[]]
        gc.collect()
        gc.disable()
        try:
            for i in range(4):
                for j in (0,1,1,0) if mode!='workload' else (0,1):
                    s=process_time_ns()
                    t=perf_counter_ns()
                    measure(j)
                    wall[j].append((perf_counter_ns()-t)/1e6)
                    cpu[j].append((process_time_ns()-s)/1e6)
        finally:gc.enable()
        print(len(group),mode,'median ms',*[round(median(t),2) for t in wall],'mean CPU',*[round(mean(t),2) for t in cpu],
              'pairs',*[round(median([a/b for a,b in zip(wall[1][k::2],wall[0][k::2])]),3) for k in (0,1)])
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
def job(root):
    shards=new.ShardSummary()
    ev,ends=_reconcile(reader.read_run_ledgers(root),copy_events=False,observe=shards.observe)
    return root,ev,ends,shards
def project(inputs):
    root,ev,ends,shards=inputs
    decoded={}
    workload=new.describe_shards(shards,ev,_decoded=decoded)
    return timing._from_reconciled(root,ev,ends,workload=workload,_decoded=decoded)

from testence import profiling
from testence._repeated_steps import RepeatedSteps
from testence.timing_fingerprints import FingerprintReads
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
old=prior("profiling","d54bc24")
current=profiling.Profiler
def profile(module,events,mode):
    if mode=='solo':return module.summarize(events)
    repeats=RepeatedSteps()
    reads=FingerprintReads()
    out=module.summarize(events,repeated=repeats,fingerprints=reads)
    return out,repeats.result(15),reads.result(complete=True)

import gc
from statistics import median
from time import perf_counter_ns
for group in groups:
    jobs=[job(root) for root in group]
    for _,events,_,_ in jobs:
        compare(profile(old,events,'paired'),profile(profiling,events,'paired'),'paired')
    times=[[],[]]
    gc.collect()
    gc.disable()
    try:
        for i in range(5):
            for _,events,_,_ in jobs:
                for j in (0,1,1,0):
                    module=(old,profiling)[j]
                    t=perf_counter_ns()
                    profile(module,events,'paired')
                    times[j].append((perf_counter_ns()-t)/1e6)
    finally:gc.enable()
    pairs=[b/a for a,b in zip(*times)]
    print(len(group),len(pairs),sum(x<1 for x in pairs),round(median(pairs),4),*[round(median(pairs[i::2]),4) for i in (0,1)])

'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_profile_stacks.py").read_text(encoding="utf-8"))
sets={s.targets[0].id:s.value.elts for s in node.body if isinstance(s,ast.Assign) and isinstance(s.value,(ast.List,ast.Tuple))}
print(sum(math.prod(len(sets[d.args[1].id] if isinstance(d.args[1],ast.Name) else d.args[1].elts) for d in f.decorator_list if isinstance(d,ast.Call)) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/profiling.py","tests/test_profile_stacks.py")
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

Confirm interleaving by owner, interrupted and deeply nested steps,
collision and invalid child recovery, observers and existing timing
coverage. Logs under `outputs/s8155-20261221/s529-<id>`.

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
$lab="$z/s529-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_profile_stacks.py tests/test_profile_ranking.py tests/test_profile_groups.py tests/test_repeat_edges.py tests/test_wait_storage.py tests/test_wait_projection.py tests/test_wait_summary.py tests/test_hidden_probes.py tests/test_wait_deadlines.py tests/test_timing_outcome_comparison.py tests/test_timing_peaks.py tests/test_timing_owners.py tests/test_timing_network.py tests/test_timing_dispatch.py tests/test_workload_projection.py tests/test_timing_contexts.py tests/test_timing_pairs.py tests/test_timing_aggregate.py tests/test_timing_identities.py tests/test_timing_workload.py tests/test_timing_groups.py tests/test_timing_changes.py tests/test_timing_selection.py tests/test_profiling.py --durations=40 --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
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
