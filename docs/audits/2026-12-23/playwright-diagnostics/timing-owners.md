# S8-526 · Bind timing evidence to the live attempt on its worker

28 December 2026 on Windows 11 and CPython 3.13.11. Testence branch
`codex/outcome-scopes`, parent `f9221748413e6a6e50fc96150c79f53d73c45aa6`.
Synthetic NextDish `135437be8b459b826ef19cc776fbc177b5686580`, Playwright
1.62.0, Chromium Headless Shell. Offline workload comparison only.
No application, replay, plan, assertion credit, CI/CD or release changes.

## Finding and contract

[The previous comparison](timing-dispatch.md) paired steps but could take
a non-network test.waits count from a different attempt with the same
case and variant. Dropping the test name could bypass that branch.
An assertion and an observed oracle poll could also carry the right
variant while falling outside its attempt. The network reader used a
second worker map and compared missing fields as nulls.

[One live attempt per worker](../../../../src/testence/timing_workload.py)
now binds summaries and observations by project, case, variant, attempt,
proof, node ID, test and worker. The full writer supplies another four
fields, run ID and the plan, test and policy digests. A direct writer may
omit those four on a summary. Every supplied value must agree with the
start. Omitted proof IDs must be absent on both, never explicit nulls.
A full record uses itemgetter and tuple equality. The start must have
string fields, with a fallback for absent fields. The [network reader](../../../../src/testence/timing_network.py)
receives the validated owner and retains the duplicate network guard,
write and wait checks, mock and WebSocket counts.

The [fixture](../../../../src/testence/pytest_plugin.py) calls _emit_waits
once from ex, or from browserless testence_api when ex did not handle
it. Primary and secondary engines can contribute to one summary.
Empty ledgers emit none. A second summary for the same attempt, even
with disjoint operations, makes a speed comparison ambiguous. UI counts
are included only for the existing click, fill and expect families.
Malformed group counts, blank operation names and empty summaries also
withhold the percentage. A valid summary cannot establish that an action
produced its visible outcome.

This guard applies to the workload in the two-run comparison. Existing
single-run diagnostics keep their own readers. Whole missing summaries
on both sides, or a full internally consistent rewrite of the identity
of every event in an attempt, cannot be detected from ownership alone.
The next candidate is the distinction between successful and failed calls
within non-network groups carrying the same operation counts.

## What the archive shows

Across 181 sanitized ledgers, 2,439 completed attempts had one wait
summary and 271 had none. 18 summaries contained network waits. All
2,439 summaries matched their active attempt and passed the independent
WaitOutcomes count and duration reconciliation in the archive read.
Also matched 8,648 assertions, 2,495 oracle events and 171 net summaries.
These ledgers had no mock or WebSocket gate records to exercise here.

180 workload reports matched the parent in full. One previously damaged
fixture from `r-20261226-192432-415196` begins with two step boundaries
and then an assertion at index 2 with no active attempt. It also contains
ledger.damage. The new comparison excludes that assertion and adds
invalid_assertion_owner. Six previous issues remain. No withheld
percentage became eligible.

The [S8-525 archives](timing-dispatch.md) included two 1,000-case
four-worker journals and six NextDish modules y through ad. All eight
workload reports matched the parent. Last stored module
`s8295-chad-pairedcss` has 20 verified cases and violations at
CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

## Cost under variable host load

Median ms for describe_shards over each preloaded group. Five ABBA
cycles per process, ten observations per side with GC off. The last
two columns show median paired current/parent ratios by order.

| Group | Process | Parent | Current | Parent first | Current first |
|---|---:|---:|---:|---:|---:|
| Two scale archives | 1 | 193.071 | 186.429 | 0.980 | 0.989 |
| Two scale archives | 2 | 217.033 | 210.416 | 1.074 | 0.955 |
| Six NextDish archives | 1 | 251.798 | 245.281 | 0.965 | 0.981 |
| Six NextDish archives | 2 | 266.627 | 260.264 | 0.970 | 1.018 |

The first draft looked up each revision separately, taking 251.599 vs
228.756 ms on NextDish. The final implementation groups the 12 reads
and checks plain types once per attempt. Medians were lower, but the
second process showed order sensitivity. No stable speedup established.
These timings exclude loading, reconciliation, raw shard inventory,
rendering and test execution.

## Reproduce the read and static checks

Ruff checked 607 project files. Mypy passed on 163 source files and three
changed files with body checks. The [110 new cases](../../../../tests/test_timing_owners.py)
are counted statically. Pytest and the SPA gate remain pending under the
device policy. No new run ID. Use the existing sanitized archives.
Repeat the second Python block in a fresh process for the other sample.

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
from testence import timing_workload as new
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
old=prior("timing_workload","f922174")
old.NetworkWorkload=prior("timing_network","f922174").NetworkWorkload
from testence.timing_workload import _step_scope
from testence.timing_waits import WaitOutcomes
from testence.timing_network import NETWORK_WAITS
stats=Counter()
changes=Counter()
f=("project_id","case_id","variant_id","attempt_id","proof_id","nodeid","test","worker")
fields=("run_id","plan_digest","test_digest","policy_digest")
tallies=Counter()
windows=Counter()
for root in all_roots:
    raw=reader.read_run_ledgers(root)
    rows,_=_reconcile(raw,copy_events=True)
    a=old.describe(raw,rows)
    b=new.describe(raw,rows)
    changes[tuple(k for k in a if b[k]!=a[k])]+=1
    if a!=b:
        print(root.name,a["issues"],b["issues"])
        assert "incomplete_run" in a["issues"] and "invalid_assertion_owner" in b["issues"]
        assert set(b["issues"])==set(a["issues"])|{"invalid_assertion_owner"}
        a.update(issues=b["issues"],observations=b["observations"])
    compare(a,b,"work")
    active={}
    waits=Counter()
    for i,e in enumerate(rows):
        kind=e["kind"]
        w=e.get("worker")
        if kind=="test.start":active[w]=e
        if kind=="test.end":
            if w in active:windows[waits.pop(w,0)]+=1
            active.pop(w,None)
        if kind=="test.waits":
            waits[w]+=1
            t=WaitOutcomes()
            t.observe(e)
            tallies[not NETWORK_WAITS.isdisjoint(e["by_op"]),t.invalid]+=1
        if kind not in {"net","test.waits","network.mocked","websocket.gated","assertion","oracle"}:continue
        s=active.get(w,{})
        if _step_scope(e)!=_step_scope(s):
            print(root.name,i,[(r["kind"],r.get("status"),r.get("assurance")) for r in rows[max(0,i-2):i+3]])
            from testence.timing_workload import describe
            print(describe(raw,rows)["issues"])
        stats[kind,_step_scope(e)==_step_scope(s),tuple(k for k in f if not e.get(k)),tuple(k for k in fields if k in e),tuple(k for k in fields if k in e and e[k]!=s.get(k))]+=1
print(changes,stats.most_common(18),tallies,windows)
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
from testence import timing_workload as new
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
old=prior("timing_workload","f922174")
old.NetworkWorkload=prior("timing_network","f922174").NetworkWorkload
from time import perf_counter_ns
from statistics import median
import gc
for group in groups:
    jobs=[]
    for root in group:
        raw=reader.read_run_ledgers(root)
        events,_=_reconcile(raw,copy_events=True)
        summary=new.ShardSummary()
        for e in raw:summary.observe(e)
        compare(old.describe_shards(summary,events),new.describe_shards(summary,events),"workload")
        jobs.append((summary,events))
    times=[[],[]]
    gc.collect()
    gc.disable()
    try:
        for i in range(5):
            for j in (0,1,1,0):
                mod=(old,new)[j]
                t=perf_counter_ns()
                for summary,events in jobs: mod.describe_shards(summary,events)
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
node=ast.parse(Path("tests/test_timing_owners.py").read_text(encoding="utf-8"))
sets={s.targets[0].id:s.value.elts for s in node.body if isinstance(s,ast.Assign) and isinstance(s.value,(ast.List,ast.Tuple))}
print(sum(math.prod(len(sets[d.args[1].id] if isinstance(d.args[1],ast.Name) else d.args[1].elts) for d in f.decorator_list if isinstance(d,ast.Call)) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/timing_workload.py","src/testence/timing_network.py","tests/test_timing_owners.py")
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

Confirm swapped workers, detached rows, partial records, mixed network
and UI ownership, disjoint duplicates, combined sources, independent
workers, the prior dispatch guard, full regression and examples.
The commands use a new directory under outputs/s8155-20261221/s526-<id>.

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
$lab="$z/s526-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_timing_owners.py tests/test_timing_network.py tests/test_timing_dispatch.py tests/test_workload_projection.py tests/test_timing_contexts.py tests/test_timing_pairs.py tests/test_timing_aggregate.py tests/test_timing_identities.py tests/test_timing_workload.py tests/test_timing_groups.py tests/test_timing_changes.py tests/test_timing_selection.py tests/test_profiling.py --durations=40 --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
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
