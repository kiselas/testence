# S8-456 · Resolve repeated attempt coordinates during export

Parent `0cac060ec84cdc985f7c667ffdc0bfb20f1cedee` on
`codex/outcome-scopes`. 27 December 2026, Windows 11, CPython 3.13.11,
reference ABI 1, archived NextDish `135437be8b459b826ef19cc776fbc177b5686580`.
No browser, application, plan, CI or release changes.

## Decision

Profiled [inspection with timing](inspect-timing.md) on two four-worker
runs of 1,000 cases each and [six serial modules](ledger-ranges.md).
The profiler changes absolute costs. Reference parsing took 3.894 of
8.808 s and 2.982 of 6.483 s. Five exploratory variations on
[reusing key order](../collection-guard/ledger-pool.md) produced mixed
results or held more strings. Keep the parser and reader unchanged.

There were also 108,016 and 85,380 calls to attempt_coordinates across
reconciliation and model construction. Reconciliation must still
resolve and validate aliases. The [export model](../../../../src/testence/export/_model.py)
now remembers a recent projection per worker inside one invocation.
Its only shortcut requires all four project, case, variant and attempt
strings to be identical objects to the four nonempty strings of that
projection. The parser shares immutable strings on matching bindings.
An equal but separately allocated string follows normal resolution.
There is no assumption of unique short names or worker continuity.
After 64 workers the hints can be discarded. The full projection
dictionary and retry ordering are unchanged. Keep reading proof IDs,
parameter updates, step stacks, outcomes and packs for every event.
Partial legacy rows never populate the hints.

| Input | Previous model lookups | New model lookups | Final outcomes |
|---|---:|---:|---|
| r-20261225-202752-a55b62 | 27,004 | 1,012 | 996 verified, 4 violated |
| r-20261225-202943-b3043e | 27,004 | 1,011 | 996 verified, 4 violated |
| s8295-ch{y,z,aa,ab,ac,ad}-pairedcss, each | 7,115 | 27 | 20 verified, 4 violated |

## Timing and limits

Whole-model equality on the same reconciled input, then 12 paired
measurements per archive. Timed only model construction with the
previous class method loaded from git. Times are summed milliseconds.
For full inspection include reading, reconciliation, model and timing
but exclude CLI startup, JSON serialization and printing. Compared the
exact serialized reports and rendered timing after every call.

| Scope | 1,000-case pair before → after | Faster pairs | NextDish before → after | Faster pairs |
|---|---|---:|---|---:|
| Model only | 3,425.89 → 3,120.70 (−8.91%) | 16/24 | 2,586.76 → 2,316.60 (−10.44%) | 61/72 |
| Full forward | 6,545.14 → 6,692.81 (+2.26%) | 2/4 | 4,452.18 → 4,478.63 (+0.59%) | 7/12 |
| Full reverse | 12,842.26 → 13,059.11 (+1.69%) | 3/8 | 9,211.19 → 9,522.84 (+3.38%) | 8/24 |
| Full with identical wrapper on both arms | 14,256.47 → 14,001.70 (−1.79%) | 4/8 | 9,972.78 → 9,615.02 (−3.59%) | 13/24 |
| Model within last row | 1,103.76 → 1,043.52 (−5.46%) | 7/8 | 946.74 → 852.51 (−9.95%) | 14/24 |

Across the three full comparisons totals moved by +0.33% and −0.08%.
The model was faster in both isolated and instrumented measurements.
The complete command has no established improvement. Host load, disk
cache and collection timing were uncontrolled. No browser speed claim.

All 63 archived [retry runs](../collection-guard/attempt-artifacts.md)
preserved an incomplete verdict, two retries, one flaky case, one
available pack and one integrity issue. All 14 remaining demo, proof
and damaged examples matched, including seven incomplete runs.
`r-20261226-193557-43a9a1` kept one proven claim and one stayed_green.
Last NextDish `s8295-chad-pairedcss` still has CORE-455 s131, CORE-463
s45, CORE-458 s82 and CORE-464 s142. No new run ID.

## Verification

Ruff checked 547 files. Mypy passed on src/scripts (159) and both
changed Python files. Python 3.10 syntax, receipt parsing and diff
checks passed. [25 authored cases](../../../../tests/test_export_projection.py)
counted by AST, including named parameter sets. No new pytest run
under the main laptop background rule. Commands from the worktree root,
results on the console. Use the parent worktree for the initial profile
and this revision for the comparisons.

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
import cProfile,pstats
for group in groups:
    prof=cProfile.Profile()
    with prof:
        for path in group:
            data=application.inspect_run(path,include_timing=True)
            print(path.name,data["tests"],data["assurance"])
    stats=pstats.Stats(prof)
    for k in ("time","cumulative"):
        stats.strip_dirs().sort_stats(k).print_stats(19)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
foreach($mode in "projection","forward","damaged","reverse","partition"){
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
source=subprocess.check_output(["git","show","0cac060ec84cdc985f7c667ffdc0bfb20f1cedee:src/testence/export/_model.py"]).decode().replace("\r\n","\n")
scope=vars(_model).copy()
i=source.index("    @classmethod\n    def _from_reconciled")
j=source.index("\n        return run\n",i)+len("\n        return run\n")
exec(compile("from __future__ import annotations\n"+textwrap.dedent(source[i:j]),"old_project.py","exec"),scope)
old=scope["_from_reconciled"]
arms=(old.__get__(None,LoadedRun),LoadedRun._from_reconciled)
def compare(path):
    events,ends=_reconcile(metrics.read_raw_run(path),copy_events=False)
    before=arms[0](events,path)
    original=_model.attempt_coordinates
    count=0
    def track(event):
        nonlocal count
        count+=1
        return original(event)
    with patch.object(_model,"attempt_coordinates",track):
        after=arms[1](events,path)
    assert before==after and before.events is after.events is events
    print(path.name,len(before.tests),count,collections.Counter(t.assurance for t in before.tests),flush=True)
    return events

mode=sys.argv[4]
if mode=="projection":
    for ds in groups:
        total=[0.,0.]
        wins=0
        for i,folder in enumerate(ds):
            rows=compare(folder)
            times=[[],[]]
            for x in range(3):
                for j in (0,1,1,0,1,0,0,1)[::1 if i%2==0 else -1]:
                    start=time.perf_counter_ns()
                    report=arms[j](rows,folder)
                    times[j].append((time.perf_counter_ns()-start)/1e6)
                    del report
            print([round(statistics.median(t),2) for t in times],flush=True)
            for t in range(2):total[t]+=sum(times[t])
            wins+=sum(x>y for x,y in zip(*times))
            del rows
        print("total",total,wins,round(100-100*total[1]/total[0],2),flush=True)
if mode=="forward":
    from contextlib import nullcontext
    for ds in groups:
        total=[0.,0.]
        wins=0
        for i,folder in enumerate(ds):
            times=[[],[]]
            expected=None
            for j in ((0,1,1,0) if i%2==0 else (1,0,0,1)):
                with patch.object(LoadedRun,"_from_reconciled",old) if j==0 else nullcontext():
                    t=time.perf_counter_ns()
                    report=application.inspect_run(folder,include_timing=True)
                    times[j].append((time.perf_counter_ns()-t)/1e6)
                observed=json.dumps(report,ensure_ascii=False,allow_nan=False),timing.render(report["timing"])
                if expected is not None:assert expected==observed
                expected=observed
                del report
            print(folder.name,[round(sum(t),2) for t in times],flush=True)
            for t in range(2):total[t]+=sum(times[t])
            wins+=sum(x>y for x,y in zip(*times))
        print("full",total,wins,round(100-100*total[1]/total[0],2),flush=True)
if mode=="reverse":
    from contextlib import nullcontext
    for ds in groups[::-1]:
        ds=ds[::-1]
        total=[0.,0.]
        wins=0
        for i,folder in enumerate(ds):
            times=[[],[]]
            expected=None
            for j in ((0,1,1,0,1,0,0,1) if i%2==0 else (1,0,0,1,0,1,1,0)):
                with patch.object(LoadedRun,"_from_reconciled",old) if j==0 else nullcontext():
                    t=time.perf_counter_ns()
                    report=application.inspect_run(folder,include_timing=True)
                    times[j].append((time.perf_counter_ns()-t)/1e6)
                observed=json.dumps(report,ensure_ascii=False,allow_nan=False),timing.render(report["timing"])
                if expected is not None:assert expected==observed
                expected=observed
                del report
            print(folder.name,[round(sum(t),2) for t in times],flush=True)
            for t in range(2):total[t]+=sum(times[t])
            wins+=sum(x>y for x,y in zip(*times))
        print("full",total,wins,round(100-100*total[1]/total[0],2),flush=True)
if mode=="damaged":
    def same(path):
        events,ends=_reconcile(metrics.read_raw_run(path),copy_events=False)
        before=arms[0](events,path)
        after=arms[1](events,path)
        assert before==after
        with patch.object(LoadedRun,"_from_reconciled",old):
            a=application.inspect_run(path,include_timing=True)
        b=application.inspect_run(path,include_timing=True)
        assert a==b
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
if mode=="partition":
    for ds in groups:
        total=[[0.,0.] for _ in range(3)]
        wins=[0,0,0]
        for i,folder in enumerate(ds):
            times=[[[],[]] for _ in total]
            expected=None
            def model(cls,rows,folder):
                t=time.perf_counter_ns()
                report=arms[j](rows,folder)
                times[1][j].append((time.perf_counter_ns()-t)/1e6)
                return report
            with patch.object(LoadedRun,"_from_reconciled",classmethod(model)):
                for j in (1,0,0,1,0,1,1,0) if i%2==0 else (0,1,1,0,1,0,0,1):
                    t=time.perf_counter_ns()
                    report=application.inspect_run(folder,include_timing=True)
                    times[0][j].append((time.perf_counter_ns()-t)/1e6)
                    times[2][j].append(times[0][j][-1]-times[1][j][-1])
                    observed=json.dumps(report,ensure_ascii=False,allow_nan=False),timing.render(report["timing"])
                    if expected is not None:assert expected==observed
                    expected=observed
                    del report
            print(folder.name,[[round(sum(t),2) for t in arms_] for arms_ in times],flush=True)
            for k,both in enumerate(times):
                for t in range(2):total[k][t]+=sum(both[t])
                wins[k]+=sum(x>y for x,y in zip(*both))
        print("full, model, rest",total,wins,[round(100-100*y/x,2) for x,y in total],flush=True)

'@ | & $tv -B - $suite $z $p $mode
if($LASTEXITCODE){throw 'archive'}
}
$files=@("src/testence/export/_model.py","tests/test_export_projection.py")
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
for f in ["src/testence/export/_model.py","tests/test_export_projection.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
constants={s.targets[0].id:s.value for s in source.body if isinstance(s,ast.Assign) and isinstance(s.targets[0],ast.Name)}
def options(arg):return constants[arg.id] if isinstance(arg,ast.Name) else arg
counts=[math.prod(len(options(d.args[1]).elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next serial proof on a permitted device

Cover worker identity drift, short names, partial legacy records,
negative controls, retries, exporter consumers and the reference parser.
Check the full suite and examples in separate processes. Repeat end-to-end
comparisons on an idle host before budgeting inspection time.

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
$lab="$z/s456-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_export_projection.py tests/test_attempt_aliases.py tests/test_reconcile_variants.py tests/test_negative_proof.py tests/test_reruns.py tests/test_inspect_timing.py tests/test_kernels.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'projection controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
