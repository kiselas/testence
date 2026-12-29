# S8-463 · Check the step immediately after a faster action

Parent `d2d885d6f81e36ab70e7668b78637f06f0914ecc`, branch
`codex/outcome-scopes`, 27 December 2026. Windows 11, Python 3.13.11,
Playwright 1.62.0. Offline diagnostics only. No runner, plan, claim,
NextDish or CI changes. Synthetic NextDish revision
`135437be8b459b826ef19cc776fbc177b5686580`.

## Result

[Click intervals](click-intervals.md) locate much of the menu delay
before the first pointer attempt. The next step checks whether a button
is enabled. In 40 of 72 comparisons of those transitions, the two steps
changed in opposite directions. A single delta can be misleading.

| Saved pair | Matched steps | Consecutive pairs | Opposing | Opposing menu pairs |
|---|---:|---:|---:|---:|
| 1,000 tests, four workers, full → shell | 3,996 | 2,996 | 641 | — |
| y → z | 2,432 | 1,927 | 685 | 13/24 |
| aa → ab | 2,432 | 1,927 | 739 | 12/24 |
| ac → ad | 2,432 | 1,927 | 770 | 15/24 |

* CORE-442 default y → z, controller seq 231 and 233, lines 69 and 74.
  Click −46.5 ms, enabled +41.7 ms, together −4.8 ms.
* CORE-464 default ac → ad, controller seq 6432 and 6434.
  Click −107.4 ms, enabled +80.0 ms, together −27.4 ms.
* CORE-460 default y → z, nested siblings at seq 41 and 43.
  Click +437.7 ms, enabled −55.3 ms, together +382.4 ms.

These samples include normal application variation. Pairs can overlap.
The sum of two exclusive durations excludes time outside those steps.
No causal claim or estimate of recoverable time. Retain the independent
[workload check](../../../en/reference.md). All four comparisons still
withhold the wall percentage. Next measure from the menu action through
button readiness with a DOM marker in a controlled run. Preserve first
failures, input count and independent reads.

## Implementation and verification

[ComparedSteps](../../../../src/testence/timing_changes.py) remembers
the last valid leaf on each worker while receiving the existing profile.
Both ledgers must agree on the predecessor. Require strictly consecutive
end and start events within each worker, a common test revision, attempt,
proof, project, case, variant and depth. No intervening event on that
worker is allowed. Only pairs whose two positions survive all
[step comparison checks](step-changes.md) qualify. Keep the top offsets
in a separate bounded heap during the same match pass. Preserve the old
single-step ranking and JSON redaction. No second read in the command.

The first version treated interleaved worker events as a break and found
only 179 pairs in the scale archives. Corrected this to 2,996. The audit
below independently uses sequence and child counts in the saved events.
Verified all four pair and opposing counts, both workers, sequence
numbers, durations, signed deltas and ordering of the top 20 rows.
Every field outside `step_changes` matched the two-summary comparison.
Ruff passed on 549 files, mypy on 159 source files and three touched files.
35 new [controls](../../../../tests/test_timing_offsets.py) counted by AST,
including a [nested CLI fixture](../../../../tests/test_timing_changes.py).
Pytest and Chromium pending under host background restrictions.

Inputs are `$z/scale306/{0-full,0-shell}/runs/` with runs
`r-20261225-202752-a55b62` and `r-20261225-202943-b3043e`, and
`$suite/runs/s8295-ch{y,z,aa,ab,ac,ad}-pairedcss/run.jsonl`.
Last archive `s8295-chad-pairedcss`. Existing failures remain CORE-455
s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142. No fresh run ID.

## Executed from D:/Projects/testence-s873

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
$files=@("src/testence/timing_changes.py","tests/test_timing_changes.py","tests/test_timing_offsets.py")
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
for f in ["src/testence/timing_changes.py","tests/test_timing_changes.py","tests/test_timing_offsets.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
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
import contextlib,io
from testence.cli import main
from testence.evidence.reconcile import _reconcile
from dashboard_report import targets

def pairs(path):
    events,_=_reconcile(metrics.read_raw_run(path),copy_events=False)
    menu={key:case for key,(case,kind) in targets(events,path.name).items() if kind==2} if path.name in ARCHIVES else {}
    per_worker=collections.defaultdict(dict)
    for r in events:
        if r["kind"] in ("step.start","step.end"):
            per_worker[r["worker"]][r["seq"]]=r
    following={worker:dict(zip(rows,list(rows)[1:])) for worker,rows in per_worker.items()}
    found={}
    for i,r in enumerate(events):
        if r["kind"]!="step.end" or r["children"] or r["status"]!="ok": continue
        rows=per_worker[r["worker"]]
        start=rows.get(r["seq"]+1)
        if not start or start["kind"]!="step.start" or start["depth"]!=r["depth"]: continue
        s=rows.get(following[r["worker"]].get(start["seq"]))
        if not s or s["kind"]!="step.end" or s["children"] or s["status"]!="ok": continue
        assert all(r[k]==s[k] for k in ("project_id","case_id","variant_id","worker","proof_id","attempt_id","test","depth"))
        key=(r["project_id"],r["case_id"],r["variant_id"],r["step"],s["step"])
        assert key not in found
        found[key]=(i,r["worker"],r["seq"],s["seq"],round(10*r["duration_ms"]),round(10*s["duration_ms"]),menu.get(r["seq"]))
    return found

for paths in groups:
    for first,second in zip(paths[::2],paths[1::2]):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            assert main(["timing",str(first),str(second),"--top","5","--json"])==0
        doc=json.loads(out.getvalue())
        report=doc.pop("step_changes")
        old=timing.compare(*(timing.load(f,profile_limit=5,include_workload=True) for f in (first,second)))
        assert doc==json.loads(json.dumps(old)) and doc["workload"]["wall_change_pct"] is None
        a,b=pairs(first),pairs(second)
        keys=a.keys() & b.keys()
        ranked=[]
        for k in keys:
            x,y=a[k],b[k]
            d,e=y[4]-x[4],y[5]-x[5]
            if d*e<0:ranked.append((-min(abs(d),abs(e)),x[0],x,y,d,e))
        print(first.name,second.name,report["matched"],report["adjacent"],len(keys),report["opposing"],len(ranked),sum(bool(a[k][-1]) for k in keys),sum(bool(row[2][-1]) for row in ranked))
        assert report["adjacent"]==len(keys) and report["opposing"]==len(ranked)
        assert len(report["offsets"])==5
        for row,(neg,_,x,y,d,e) in zip(report["offsets"],sorted(ranked)):
            assert row["offset_ms"]==-neg/10 and row["delta_ms"]==(d+e)/10
            for side,v in (("before",x),("after",y)):
                for j,name in enumerate(("first","second")):
                    s=row[name]
                    assert (s[side+"_worker"],s[side+"_seq"],s[side+"_ms"])==(v[1],v[2+j],v[4+j]/10)
            assert (row["first"]["delta_ms"],row["second"]["delta_ms"])==(d/10,e/10)
        print([(x[-1],x[1:4],d/10,e/10,(d+e)/10) for n,i,x,y,d,e in sorted(ranked)[:2]])

'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proving command on an authorized host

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
$lab="$z/s463-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_timing_offsets.py tests/test_timing_changes.py tests/test_timing_selection.py tests/test_timing_workload.py tests/test_profile_ranking.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
