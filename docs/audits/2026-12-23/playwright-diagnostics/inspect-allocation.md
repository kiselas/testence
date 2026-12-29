# S8-466 · Inspect the events without constructing an export tree

27 December 2026 on Windows 11, CPython 3.13.11. Testence
`codex/outcome-scopes` against `0827520e79df760ed594b7504c218ea15315a676`.
Archived synthetic NextDish `135437be8b459b826ef19cc776fbc177b5686580`.
No browser, CI, application, plan, assertion or collector settings changed.

## Allocation source

[A locator comparison](step-locator.md) exposed an occasional long
collection. In a separate pass over two 1,000-case ledgers, a generation
two collection took 155.34 ms while building the [export model](../../../../src/testence/export/_model.py).
It reclaimed zero objects. The point where the collection ran cannot
identify which earlier allocations triggered it. Weak references to the
run and its first test expired on release for each of the eight archives.
That only checks two objects per run.

[Inspection](../../../../src/testence/application.py) previously built
a hierarchical export tree alongside the complete event list. The
profiler uses the events directly. So do the declaration and failed
assertion indexes for [negative proof](../../../../src/testence/controls.py).
Use a private inspection projection after the same validation and
reconciliation. Omit the export step tree, fixture objects, copies of
oracles and attachment metadata. Preserve URL and duration conversions,
attempt identities even on detail-only rows, parameters, proofs,
packs, retry order, final verdicts, timing and original events.
Exporters and public LoadedRun constructors still use full details.

## Measurements

Mean additional peak Python allocations during model construction
with tracemalloc, in decimal MB. Start after reconciliation and stop
before releasing the model. This excludes the input ledger, interpreter
and later report phases. Do not extrapolate to peak process memory.

| Inputs | Pairs | Full model | Inspection model | Reduction |
|---|---:|---:|---:|---:|
| Two runs with 1,000 tests each | 4 | 5.142 | 3.274 | 36.3% |
| Six NextDish runs with 24 tests each | 12 | 1.229 | 0.077 | 93.7% |

For the end-to-end report path use `inspect_run(..., include_timing=True)`
with fresh disk reads, validation and profiling. Exclude interpreter
startup, CLI rendering and serialization. Each archive uses ABBA or BAAB
in one process, then the opposite order in a fresh process. Times below
are summed milliseconds including ordinary GC pauses. A callback records
collection time. No forced collections or timing exclusions.

| Archives and order | Parent ms | Candidate ms | Parent GC ms | Candidate GC ms | Faster pairs |
|---|---:|---:|---:|---:|---:|
| 1,000 forward | 8,591.42 | 8,066.68 | 978.87 | 938.45 | 3/4 |
| 1,000 reverse | 8,413.58 | 7,914.82 | 965.40 | 864.38 | 2/4 |
| NextDish forward | 5,789.61 | 5,883.92 | 475.23 | 433.61 | 5/12 |
| NextDish reverse | 5,864.06 | 5,645.83 | 439.94 | 385.55 | 8/12 |

For the scale pair, 17,005.00 → 15,981.50 ms over eight inspections,
127.94 ms less per inspection on average (6.02%). For NextDish the
combined difference is 1.06% with opposite directions across orders.
No reliable NextDish or browser speedup established. Next investigate
the cost of allocating repeated metadata in the reader, preserving
independent mutable values and malformed-input diagnostics.

## Verification

* Compared 85 saved inputs with the parent. Complete export models
  remained equal. The only omitted test collections for inspection were
  steps, fixtures, oracles and attachments, including earlier attempts.
  JSON from plain and timed inspections and rendered timing text
  matched. Full events remained available.
* `$z/scale306/{0-full,0-shell}/runs/` contains
  `r-20261225-202752-a55b62` and `r-20261225-202943-b3043e`, each
  with 996 verified and four violated outcomes. The six archives
  `$suite/runs/s8295-ch{y,z,aa,ab,ac,ad}-pairedcss/run.jsonl` each
  retained 20 verified and four violated. Last archive
  `s8295-chad-pairedcss` has CORE-455 s131, CORE-463 s45, CORE-458
  s82 and CORE-464 s142 outstanding.
* 63 damaged retry archives retained two repeats, one pack, one
  flaky test and an incomplete run with one integrity error apiece.
  14 other archives cover recorded negative controls, demos and
  damaged ledgers. The mixed control `r-20261226-193557-43a9a1`
  kept one proven claim and one stayed_green. Full negative proof
  reports for the recorded controls also matched.
* Ruff passed on 552 files and mypy on 160 source files plus the
  three touched modules. [26 new controls](../../../../tests/test_inspection_projection.py)
  counted by AST. No fresh pytest run under the primary laptop's
  background rules. No release.

## Reproduction from D:/Projects/testence-s873

The parent code used below comes from the pinned local git revision.
The first diagnostic uses default full projection. The model-only
timings include tracing overhead and serve only for allocation counts.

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
from testence import application,metrics
from testence.evidence.reconcile import _reconcile
from testence.export import _model
from testence.export._model import LoadedRun
from time import perf_counter_ns
import gc,weakref
def watch(event, info):
    if event=="start": stack.append(perf_counter_ns())
    else:
        delta=(perf_counter_ns()-stack.pop())/1e6
        key=phase,info['generation']
        durations[key]+=delta
        count[key]+=1
        found[key]+=info["collected"]
def measure(f,*a,**kw):
    global phase
    phase=f.__qualname__
    t0=perf_counter_ns()
    v=f(*a,**kw)
    times[phase]+=(perf_counter_ns()-t0)/1e6
    phase="outside"
    return v
for group in groups:
    times,durations,count,found,total=(collections.Counter() for _ in range(5))
    phase="outside"
    stack=[]
    gc.callbacks.append(watch)
    for path in group:
        raw=measure(metrics.read_raw_run,path)
        rows,ends=measure(_reconcile,raw,copy_events=False)
        del raw
        run=measure(LoadedRun._from_reconciled,rows,path)
        ref,case=weakref.ref(run),weakref.ref(run.tests[0])
        doc=measure(timing._from_reconciled,path,rows,ends)
        total.update({k:sum(e["kind"]==k for e in rows) for k in ("step.start","api.request","oracle","test.start")})
        del doc,run,rows,ends
        assert ref() is None and case() is None
    gc.callbacks.remove(watch)
    print(total)
    print({k:round(v,1) for k,v in times.items()})
    for key in count:print(key,count[key],found[key],round(durations[key],2))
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
from testence import application,metrics
from testence.evidence.reconcile import _reconcile
from testence.export import _model
from testence.export._model import LoadedRun
from unittest.mock import patch
import subprocess,time,statistics,ast,textwrap
source=subprocess.check_output(["git","show","0827520e79df760ed594b7504c218ea15315a676:src/testence/export/_model.py"]).decode().replace("\r\n","\n")
scope=vars(_model).copy()
u=source.index("def _http_step(")
v=source.index("def _pop_step(",u)
exec(compile("from __future__ import annotations\n"+source[u:v],"old_http.py","exec"),scope)
i=source.index("    @classmethod\n    def _from_reconciled")
j=source.index("\n        return run\n",i)+len("\n        return run\n")
exec(compile("from __future__ import annotations\n"+textwrap.dedent(source[i:j]),"old_project.py","exec"),scope)
old=scope["_from_reconciled"]
arms=(old.__get__(None,LoadedRun),LoadedRun._from_reconciled)
from testence.controls import evaluate_negative_proof,run_control
def project(events,root,*,for_inspection):
    assert for_inspection
    return arms[0](events,root)
def inspect(path,mode,compact):
    if compact:return application.inspect_run(path,include_timing=mode)
    with patch.object(LoadedRun,"_from_reconciled",project):
        return application.inspect_run(path,include_timing=mode)
def same(path):
    events,ends=_reconcile(metrics.read_raw_run(path),copy_events=False)
    before=arms[0](events,path)
    full=arms[1](events,path)
    assert before==full
    after=arms[1](events,path,for_inspection=True)
    assert after.events is events
    assert run_control(before)==run_control(after)
    if run_control(before):
        assert evaluate_negative_proof(before,[before])==evaluate_negative_proof(after,[after])
    for test in before.tests:
        for t in (*test.reruns,test):
            t.steps.clear()
            t.fixtures.clear()
            t.oracles.clear()
            t.attachments.clear()
    assert before==after
    for mode in (False,True):
        a,b=[inspect(path,mode,compact) for compact in (False,True)]
        assert json.dumps(a,ensure_ascii=False)==json.dumps(b,ensure_ascii=False)
        if mode:assert timing.render(a["timing"])==timing.render(b["timing"])
    return b
counts=collections.Counter()
for file in sorted(z.glob('pytest-full*/rerun-consumer*/runs/*/run.jsonl')):
    if any(s.endswith("current") for s in file.parts):continue
    if not 'pytest-full155' <= file.parents[3].name <= 'pytest-full365':continue
    path=file.parent
    actual=same(path)
    counts[(actual["reruns"],len(actual["packs"]),len(actual["flaky"]),actual["run_status"],len(actual["integrity_errors"]))]+=1
print(counts,path.name)
assert sum(counts.values())==63
folders=z/"pytest-full365"
extra=collections.Counter()
for tag in ("negative-proof0","test_demo_run_accepts_green_an0","test_serial_input_requires_ver*","test_torn_tail_counts_towards_*"):
    for path in sorted({p.parent for base in folders.glob(tag) for p in base.rglob("run*.jsonl")}):
        actual=same(path)
        extra[(tag,actual["run_status"])]+=1
        if actual.get("negative_proof"):print(path.name,collections.Counter(actual["negative_proof"].values()))
print(extra)
assert sum(extra.values())==14
for group in groups:
    for path in group:
        actual=same(path)
        print(path.name,actual["tests"],actual["assurance"],flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
foreach($mode in "model","forward","reverse"){
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from testence import application,metrics
from testence.evidence.reconcile import _reconcile
from testence.export import _model
from testence.export._model import LoadedRun
from unittest.mock import patch
import subprocess,time,statistics,ast,textwrap
source=subprocess.check_output(["git","show","0827520e79df760ed594b7504c218ea15315a676:src/testence/export/_model.py"]).decode().replace("\r\n","\n")
scope=vars(_model).copy()
u=source.index("def _http_step(")
v=source.index("def _pop_step(",u)
exec(compile("from __future__ import annotations\n"+source[u:v],"old_http.py","exec"),scope)
i=source.index("    @classmethod\n    def _from_reconciled")
j=source.index("\n        return run\n",i)+len("\n        return run\n")
exec(compile("from __future__ import annotations\n"+textwrap.dedent(source[i:j]),"old_project.py","exec"),scope)
old=scope["_from_reconciled"]
arms=(old.__get__(None,LoadedRun),LoadedRun._from_reconciled)
from testence.controls import evaluate_negative_proof,run_control
def project(events,root,*,for_inspection):
    assert for_inspection
    return arms[0](events,root)
def inspect(path,mode,compact):
    if compact:return application.inspect_run(path,include_timing=mode)
    with patch.object(LoadedRun,"_from_reconciled",project):
        return application.inspect_run(path,include_timing=mode)
import gc,tracemalloc
from time import perf_counter_ns
mode=sys.argv[4]
def collection(phase,info):
    if phase=="start": stack.append(perf_counter_ns())
    else:
        gc_ns[arm]+=perf_counter_ns()-stack.pop()
        if info["generation"]==2:full_gc[arm]+=1
for group in groups:
    total,full_gc,gc_ns,peak=(collections.Counter() for _ in range(4))
    stack=[]
    wins=pairs=0
    for i,root in enumerate(group):
        if mode=="model":
            rows,ends=_reconcile(metrics.read_raw_run(root),copy_events=False)
        times={}
        for arm in ((0,1,1,0) if (i%2==0) != (mode=="reverse") else (1,0,0,1)):
            if mode=="model":tracemalloc.start()
            gc.callbacks.append(collection)
            try:
                begin=perf_counter_ns()
                if mode=="model":
                    run=arms[1](rows,root,for_inspection=True) if arm else arms[0](rows,root)
                else:
                    run=inspect(root,True,arm)
                elapsed=perf_counter_ns()-begin
            finally:
                gc.callbacks.remove(collection)
            if mode=="model":
                peak[arm]+=tracemalloc.get_traced_memory()[1]
                tracemalloc.stop()
            else:
                result=json.dumps(run,ensure_ascii=False)
                if times:assert result==prior
                prior=result
            del run
            total[arm]+=elapsed
            times[arm]=elapsed
            if len(times)==2:
                wins+=int(times[1]<times[0])
                pairs+=1
                times.clear()
        if mode=="model":del rows,ends
    print(mode,group[0].name,"sum ms, gc ms, gen2 n, mean peak MB",[[round(total[j]/1e6,2),round(gc_ns[j]/1e6,2),full_gc[j],round(peak[j]/(pairs*1e6),3)] for j in (0,1)],wins,pairs,flush=True)
'@ | & $tv -B - $suite $z $p $mode
if($LASTEXITCODE){throw 'archive'}
}
$files=@("src/testence/export/_model.py","src/testence/application.py","tests/test_inspection_projection.py")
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
for f in ["src/testence/export/_model.py","src/testence/application.py","tests/test_inspection_projection.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proof on an authorized host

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
$lab="$z/s466-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_inspection_projection.py tests/test_inspect_timing.py tests/test_negative_proof.py tests/test_export_projection.py tests/test_combined_comparison.py tests/test_attempt_aliases.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'inspection controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
