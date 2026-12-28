# S8-505 · Cost of indexing matched steps

28 December 2026 on Windows 11, CPython 3.13.11, reference kernel.
Testence `codex/outcome-scopes` against `d1064efae99fd8fe2462467e8d218fe4259e7139`.
Used the [four-worker archives](scale.md) and [six NextDish archives](step-sources.md)
from `135437be8b459b826ef19cc776fbc177b5686580`, Playwright 1.62.0,
Chromium Headless Shell, synthetic data. Offline comparison only.
No changes to the browser, runtime evidence writer, kernel, plans, UI
actions, CI, application or release.

## What moved

[ComparedSteps](../../../../src/testence/timing_changes.py) still validates
each new position, revision and attempt tuple before use. Check strings
directly without constructing three generators per successful step,
compile the worker pattern once and use the same local tuple to validate
the end and record the preceding leaf. The operation must still agree
across the two edges. Metadata types are checked directly. No result or
identity is borrowed from a previous observation.

The index previously checked `weakenings` only at step.start. It now also
rejects a position when step.end contains anything except an empty list in
this field. An omitted field remains valid. Exclusion breaks adjacency and
removes the position from [paired costs](adjacent-costs.md). This rule
concerns the diagnostic index only. The test verdict and percentage gates
were not changed. Audit contradictory metadata in those paths separately.

## Measurements

Time in milliseconds for the whole archive group. The first two rows per
group use two warm-ups followed by eight measurements per side in alternating
order. Cyclic GC was off within the measured loops. Row capture and result
comparisons were outside those intervals. The last row uses four alternating
pairs with GC enabled and an explicit collection before the timer. It includes
file reads, reconciliation, workload and report construction. Rendering was
checked separately.

| Corpus and scope | Parent median | Changed median | Time change | Faster pairs |
| --- | ---: | ---: | ---: | ---: |
| Two scale runs, 8,000 validated step pairs into index | 158.689 | 145.962 | −8.02% | 7/8 |
| Same runs, full profiler over 54,086 reconciled events | 349.162 | 314.252 | −10.00% | 6/8 |
| Same runs, complete comparison | 3589.080 | 3650.690 | +1.72% | 2/4 |
| Six NextDish runs, 14,700 pairs into index | 316.173 | 265.293 | −16.09% | 8/8 |
| Same runs, full profiler over 42,894 events | 436.843 | 379.691 | −13.08% | 8/8 |
| Same runs, three complete comparisons | 2793.595 | 2706.230 | −3.13% | 3/4 |

Complete scale comparisons took 3629.62, 3887.10, 3501.11, 3548.54
before and 3476.83, 3507.31, 3794.07, 3816.90 after. The isolated
gain is smaller than the spread of these readings. The host was not
isolated. No evidence of consistent end-to-end savings or faster pytest.
A preliminary index measurement before the step.end guard showed 20.49%
and 9.42% reductions. The table uses the final version.

[181 archived folders](xdist-boundaries.md) yielded 23,338 paired steps,
22,718 indexed samples and no nonempty weakening fields on either edge.
The two versions agreed on ordered positions, adjacency, stored samples,
revisions, omissions and repeated groups. The complete reports and rendered
text matched for all four pairs including 3,996 matched positions on
scale and 2,432 on each NextDish pair. This replay cannot validate the
new rejection path because those fields were absent or empty.

## Rejected parser experiment

Before editing, cProfile reported 3.808 s in parse_ledger out of 9.587 s
for a two-run comparison. Profiling adds overhead. In memory, tried
three bounded dictionaries of ordered key templates for the common
suffix after an exact binding prefix. The largest worker shard and largest
NextDish ledger both matched an independent line-by-line JSON decode
including field order and scalar types. Medians over four alternating
reads on the worker file were 150.26 ms for the parent and 152.39, 148.07,
167.42 ms for the candidates. On NextDish they were 193.96 ms and 199.75,
209.56, 249.91 ms. Retain the [current parser](ledger-strings.md). These
exploratory variants are limited to the captured inputs.

## Evidence and handoff

The last archived run `s8295-chad-pairedcss` has 20 verified and four
violated outcomes. Preserve CORE-455 s131, CORE-463 s45, CORE-458 s82
and CORE-464 s142. Scale runs `r-20261225-202752-a55b62` and
`r-20261225-202943-b3043e` retain 996 verified and four violated each.
Inputs under `$z/scale306`, `$suite/runs` and `$z/pytest-full*` stay
ignored. No new run ID. Ruff format and lint passed across 589 files.
Mypy passed on 162 source files and the two changed files. Counted
[67 regression cases](../../../../tests/test_timing_identities.py) from
source. No background pytest, synthetic fault or browser execution on the
primary notebook under device rules. No independent review.

From the worktree root on the archive host, the initial profile was taken
at the parent. The following replay commands use the current code for
that profile and the pinned parent for differential comparisons.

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
import cProfile,pstats
pr=cProfile.Profile()
pr.enable()
doc=timing.compare_runs(*groups[0])
pr.disable()
print(doc["step_changes"]["matched"])
stats=pstats.Stats(pr).strip_dirs()
stats.sort_stats("cumtime").print_stats(43)
stats.sort_stats("tottime").print_stats(27)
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
from testence.kernels import reference
from testence.evidence.writer import ledger_paths
from collections import Counter,defaultdict
import gc,sys,time,hashlib
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
old=prior("kernels/reference","d1064efae99fd8fe2462467e8d218fe4259e7139")
files=[[path for root in part for path in ledger_paths(root)] for part in groups]
import inspect
from statistics import median
import subprocess
orig=subprocess.check_output(["git","show","d1064efae99fd8fe2462467e8d218fe4259e7139:src/testence/kernels/reference.py"]).decode()
src=orig[orig.index("def parse_ledger("):orig.index("def estimate_tokens(")]
a=src.index("        if reuse:\n            _, shared")
b=src.index("            claims = event.get",a)
common=src[a:b]
cold=common.replace("if reuse:","elif reuse:",1).replace("        if isinstance(event, dict) and len(event) <= 128:","        if not fast and isinstance(event, dict) and len(event) <= 128:")
def variant(fast, local=False):
    body=src[:a]+fast+cold+src[b:]
    body=body.replace("    raw_decode", "    shapes={}\n    raw_decode",1)
    body=body.replace("        elif reuse:\n            complete.update(event)", "        elif reuse and not fast:\n            complete.update(event)")
    if local:body=body.replace('                binding = _binding_prefix','                shapes.clear()\n                binding = _binding_prefix')
    ctx=vars(old).copy()
    exec(body,ctx)
    return ctx["parse_ledger"]
template="""        fast = reuse is not None and len(event)<=32 and 'claims' not in event
        if fast:
            key=tuple(event)
            shape=shapes.get(key)
            if shape is None:
                if len(shapes)<64 and all(len(k)<=128 for k in key):
                    shape=shapes[key]=dict.fromkeys((*_BINDING_KEYS,*key))
                else:fast=False
        if fast:
            _, shared, mutable = reuse
            complete=shape.copy()
            complete.update(shared)
            for k in mutable:
                complete[k]=shared[k].copy()
            for k,v in event.items():
                complete[k]=share(v,v) if isinstance(v,str) and len(v)<=256 else v
            if len(pool)>=4096: pool.clear()
            event=complete
"""
template2=template.replace('dict.fromkeys((*_BINDING_KEYS,*key))','(dict.fromkeys((*_BINDING_KEYS,*key)),[k for k,v in event.items() if isinstance(v,str)])').replace('complete=shape.copy()', 'complete=shape[0].copy()').replace('for k,v in event.items():\n                complete[k]=share(v,v) if isinstance(v,str) and len(v)<=256 else v','complete.update(event)\n            for k in shape[1]:\n                v=event[k]\n                if isinstance(v,str) and len(v)<=256:complete[k]=share(v,v)')
template3=template.replace('dict.fromkeys((*_BINDING_KEYS,*key))','shared0.copy()').replace('shape=shapes[key]=shared0.copy()', 'shape=shapes[key]=reuse[1].copy()\n                    shape.update(dict.fromkeys(key))').replace('            complete.update(shared)\n','')
def encoded(rows):
    return json.dumps(rows,ensure_ascii=False,separators=(",",":")).encode("utf-8","surrogatepass")
def evaluate(parsers,n=3):
    for group in files:
        raw=max(group,key=lambda f:f.stat().st_size).read_bytes()
        baseline=encoded([json.loads(r) for r in raw.split(b"\n") if r.strip()])
        for parser in parsers:
            assert encoded(parser(raw))==baseline
        samples=[[] for _ in parsers]
        gc.disable()
        try:
            for i in range(n):
                for j in (list(range(len(parsers))) if i%2==0 else list(reversed(range(len(parsers))))):
                    start=time.perf_counter_ns()
                    rows=parsers[j](raw)
                    samples[j].append(round((time.perf_counter_ns()-start)/1e6,2))
                    del rows
        finally:gc.enable()
        print(len(raw),[round(median(t),2) for t in samples])
        print(samples)
evaluate([old.parse_ledger,variant(template),variant(template2),variant(template3,True)],4)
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
from testence import timing_changes as new
from testence.profiling import Profiler
from testence.evidence import reader
from testence.evidence.reconcile import reconcile_events
from statistics import median
import gc,sys,time,hashlib
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
rev="d1064efae99fd8fe2462467e8d218fe4259e7139"
old=prior("timing_changes",rev)
class Capture:
    def __init__(self):
        self.rows=[]
        self.omitted=0
    def add(self,*args):self.rows.append(args)
def capture(root):
    events=reconcile_events(reader.read_run_ledgers(root))
    sink=Capture()
    profiler=Profiler(5,repeated=sink)
    for e in events:profiler.feed(e)
    return sink.rows
def apply(module,rows):
    index=module.ComparedSteps()
    add=index.add
    for start,end,ms in rows:add(start,end,ms)
    return index
def equal(a,b):
    assert list(a.samples.items())==list(b.samples.items())
    assert (a.problem,a.successful,a.omitted)==(b.problem,b.successful,b.omitted)
    assert a.result(4096)==b.result(4096)
    assert a._last==b._last and a._revisions==b._revisions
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
counts=Counter()
for root in all_roots:
    rows=capture(root)
    a=apply(old,rows)
    b=apply(new,rows)
    equal(a,b)
    counts["pairs"]+=len(rows)
    counts["indexed"]+=sum(row is not None for row in b.samples.values())
    counts["weak_start"]+=sum(start.get("weakenings",[])!=[] for start,end,_ in rows)
    counts["weak_end"]+=sum(end.get("weakenings",[])!=[] for start,end,_ in rows)
    counts["issue"]+=int(bool(b.problem))
print(counts)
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
from testence import timing_changes as new
from testence.profiling import Profiler
from testence.evidence import reader
from testence.evidence.reconcile import reconcile_events
from statistics import median
import gc,sys,time,hashlib
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
rev="d1064efae99fd8fe2462467e8d218fe4259e7139"
old=prior("timing_changes",rev)
class Capture:
    def __init__(self):
        self.rows=[]
        self.omitted=0
    def add(self,*args):self.rows.append(args)
def capture(root):
    events=reconcile_events(reader.read_run_ledgers(root))
    sink=Capture()
    profiler=Profiler(5,repeated=sink)
    for e in events:profiler.feed(e)
    return sink.rows
def apply(module,rows):
    index=module.ComparedSteps()
    add=index.add
    for start,end,ms in rows:add(start,end,ms)
    return index
def equal(a,b):
    assert list(a.samples.items())==list(b.samples.items())
    assert (a.problem,a.successful,a.omitted)==(b.problem,b.successful,b.omitted)
    assert a.result(4096)==b.result(4096)
    assert a._last==b._last and a._revisions==b._revisions
for group in groups:
    both=[capture(root) for root in group]
    print([len(rows) for rows in both])
    for rows in both:equal(apply(old,rows),apply(new,rows))
    times=[[],[]]
    gc.disable()
    try:
        for i in range(10):
            for j in (i%2,1-i%2):
                module=(old,new)[j]
                begin=time.perf_counter_ns()
                values=[apply(module,rows) for rows in both]
                duration=time.perf_counter_ns()-begin
                if i>=2:times[j].append(round(duration/1e6,3))
                del values
    finally:gc.enable()
    print(times)
    a,b=map(median,times)
    print(a,b,100*(1-b/a),sum(x>y for x,y in zip(*times)))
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
from testence import timing_changes as new
from testence.profiling import Profiler
from testence.evidence import reader
from testence.evidence.reconcile import reconcile_events
from statistics import median
import gc,sys,time,hashlib
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
rev="d1064efae99fd8fe2462467e8d218fe4259e7139"
old=prior("timing_changes",rev)
class Capture:
    def __init__(self):
        self.rows=[]
        self.omitted=0
    def add(self,*args):self.rows.append(args)
def capture(root):
    events=reconcile_events(reader.read_run_ledgers(root))
    sink=Capture()
    profiler=Profiler(5,repeated=sink)
    for e in events:profiler.feed(e)
    return sink.rows
def apply(module,rows):
    index=module.ComparedSteps()
    add=index.add
    for start,end,ms in rows:add(start,end,ms)
    return index
def equal(a,b):
    assert list(a.samples.items())==list(b.samples.items())
    assert (a.problem,a.successful,a.omitted)==(b.problem,b.successful,b.omitted)
    assert a.result(4096)==b.result(4096)
    assert a._last==b._last and a._revisions==b._revisions
def compare(module,pair):
    a,b=module.ComparedSteps(),module.ComparedSteps()
    def load(root,index):
        return timing.load(root,include_workload=True,_repeated=index)
    report=timing.compare(load(pair[0],a),load(pair[1],b))
    report["step_changes"]=module.changes(a,b,report,15)
    return report
for group in groups:
    pairs=list(zip(group[::2],group[1::2]))
    total=[[],[]]
    for i in range(4):
        docs={}
        for j in (i%2,1-i%2):
            gc.collect()
            begin=time.perf_counter_ns()
            docs[j]=[compare((old,new)[j],pair) for pair in pairs]
            total[j].append(round((time.perf_counter_ns()-begin)/1e6,2))
        for pair,a,b in zip(pairs,docs[0],docs[1],strict=True):
            assert a==b
            assert timing.render(a)==timing.render(b)
            if not i:
                print(pair[0].name,b['step_changes']['matched'],b['step_changes']['adjacent'])
    print(total,list(map(median,total)),flush=True)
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
from testence import timing_changes as new
from testence.profiling import Profiler
from testence.evidence import reader
from testence.evidence.reconcile import reconcile_events
from statistics import median
import gc,sys,time,hashlib
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
rev="d1064efae99fd8fe2462467e8d218fe4259e7139"
old=prior("timing_changes",rev)
class Capture:
    def __init__(self):
        self.rows=[]
        self.omitted=0
    def add(self,*args):self.rows.append(args)
def capture(root):
    events=reconcile_events(reader.read_run_ledgers(root))
    sink=Capture()
    profiler=Profiler(5,repeated=sink)
    for e in events:profiler.feed(e)
    return sink.rows
def apply(module,rows):
    index=module.ComparedSteps()
    add=index.add
    for start,end,ms in rows:add(start,end,ms)
    return index
def equal(a,b):
    assert list(a.samples.items())==list(b.samples.items())
    assert (a.problem,a.successful,a.omitted)==(b.problem,b.successful,b.omitted)
    assert a.result(4096)==b.result(4096)
    assert a._last==b._last and a._revisions==b._revisions
def profile(module, events):
    index=module.ComparedSteps()
    profiler=Profiler(15,repeated=index)
    for event in events:profiler.feed(event)
    return index,profiler.result()
for group in groups:
    streams=[reconcile_events(reader.read_run_ledgers(root)) for root in group]
    times=[[],[]]
    gc.disable()
    try:
        for i in range(10):
            results={}
            for j in (i%2,1-i%2):
                module=(old,new)[j]
                begin=time.perf_counter_ns()
                results[j]=[profile(module,events) for events in streams]
                elapsed=time.perf_counter_ns()-begin
                if i>=2:times[j].append(round(elapsed/1e6,3))
            for (a,x),(b,y) in zip(results[0],results[1],strict=True):
                assert x==y
                equal(a,b)
            del results
    finally:gc.enable()
    x,y=map(median,times)
    print(sum(map(len,streams)),times,x,y,round(100*(1-y/x),2),sum(x>y for x,y in zip(*times)),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_timing_identities.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/timing_changes.py","tests/test_timing_identities.py")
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
```

On an authorized interactive host, run the focused checks, full suite
and examples sequentially. Logs are retained under the fresh lab folder.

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
$lab="$z/s505-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_timing_identities.py tests/test_kernels.py tests/test_ledger_pool.py tests/test_timing_pairs.py tests/test_timing_offsets.py tests/test_timing_changes.py tests/test_timing_selection.py tests/test_profile_ranking.py tests/test_repeated_steps.py tests/test_reader_addresses.py tests/test_assurance_scope.py tests/test_xdist_boundaries.py tests/test_shared_inventory.py tests/test_ui_policy.py tests/test_reconcile_variants.py tests/test_each_evidence.py tests/test_each_handoff.py tests/test_worker_replacement.py tests/test_variant_collection.py tests/test_ui_interrupted_writes.py tests/test_pytest_lifecycle.py tests/test_plugin_opt_in.py tests/test_debug_cycle.py tests/test_retry_workers.py tests/test_manifest_completion.py tests/test_reader_provenance.py tests/test_serial_ledger.py tests/test_reader_snapshot.py tests/test_reader_order.py tests/test_reader_merge.py tests/test_metrics.py tests/test_run_projection.py tests/test_variant_comparison.py tests/test_comparison_merge.py tests/test_timing_workload.py tests/test_manifest_checkpoints.py tests/test_startup_cost.py tests/test_wire_encoding.py tests/test_evidence_durability.py tests/test_collection_redaction.py tests/test_report_warnings.py tests/test_target_info.py tests/test_export_many.py tests/test_diagnostic_sources.py tests/test_report_script_json.py tests/test_report.py tests/test_redaction_scalars.py tests/test_ledger_redaction.py tests/test_redaction_prefixes.py tests/test_evidence_leaks.py tests/test_evidence_filtering.py tests/test_wait_summary.py tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
