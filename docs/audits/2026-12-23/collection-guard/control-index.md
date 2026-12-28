# S8-473 · Retain events only for possible UI controls

27 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.
Testence `codex/outcome-scopes` against `fcf4c8a2fe20d4f992dfc5f54ab84722d15526ff`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the application, approved plan, browser execution, CI or release.

## Scope

[Negative proof](../../../../src/testence/controls.py) used to group events
for every attempt on the first otherwise eligible UI mismatch. Each
1,000-case ledger needed four attempts, holding 44 of 11,000 relevant
events. Each NextDish ledger needed one attempt, holding 236 of 6,035.
Most allocated groups were never consumed.

Select possible pytest nodes from non-repeated violated attempts with
failed UI IDs. Use the union across supplied controls for green and the
individual set for each control. Keep every collision at those nodes.
Resolve the full keys separately in each run, including different attempt
numbers. Release short-name bindings after discovering declarations and
failures. During lazy UI grouping retain aliases needed for selected
attempts or to mask literal legacy names. A new start can still invalidate
a previous alias. The full event stream is scanned so a partial API write
or another worker cannot be skipped by an offset shortcut.
[Action review](negative-actions.md) remains independent.

## Offline cost

For each run, alternate parent and current implementation for eight readings
each. Sum per-run medians within each cohort. Measure peak Python allocation
with tracemalloc in a separate call and average per run. Numbers exclude
loading, browser execution, pytest, control activation and report formatting.

| Input | Measured operation | Parent ms | Current ms | Time change | Parent peak B | Current peak B |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2 × 1,000 | Look up failed UI checks only | 56.23 | 53.38 | −5.07% | 242,760 | 1,916 |
| 2 × 1,000 | Build attempt index, look up failures and review pinned plan | 222.04 | 204.00 | −8.12% | 1,425,772 | 1,425,888 |
| 2 × 1,000 | Force all attempts through UI lookup | 161.84 | 165.95 | +2.54% | 278,196 | 278,416 |
| 6 × NextDish | Look up failed UI checks only | 58.29 | 52.33 | −10.22% | 58,671 | 8,199 |
| 6 × NextDish | Build attempt index, look up failures and review pinned plan | 143.76 | 128.24 | −10.80% | 149,416 | 124,192 |
| 6 × NextDish | Force all attempts through UI lookup | 165.74 | 167.21 | +0.89% | 55,888 | 55,896 |

The large reduction in temporary UI grouping space does not translate
to the same saving for the whole index. Attempt rows dominate the peak
on the large runs. Forced full lookup regressed slightly under variable
host load. No claim about end-to-end replay speed. A separate preliminary
case/variant filter increased work on full scans and was dropped.

## Verification and limits

* Both `r-20261225-202752-a55b62` and `r-20261225-202943-b3043e`
  retained all four candidate attempts. Each of `s8295-chy-pairedcss`
  through `s8295-chad-pairedcss` retained all ten UI failures within
  CORE-463. The events in each selected group had identical object identity
  and order against the parent. UI check tuples and action eligibility
  matched for both cohorts. Plan digests matched recorded starts.
* Across 85 archived runs all 2,343 attempt rows, 126 repeated flags,
  8,388 declarations and 5,930 UI bindings matched. Full reports for the
  two archived control pairs and their control-only views were unchanged.
  `r-20261226-193556-cff976` against `r-20261226-193557-43a9a1` kept
  one proven, one stayed_green and one no_control. `r-acceptance-healthy`
  against `r-acceptance-negative-control` kept one proven. Neither pair
  exercises a multi-control UI union.
* Ruff passed on 559 files and mypy on 160 source files and both touched
  modules after typing the test coordinates explicitly. The
  [26 new cases](../../../../tests/test_control_index.py) counted by AST
  await pytest on an authorized host. No new browser run under primary
  laptop rules. The latest NextDish archive still has CORE-455 s131,
  CORE-463 s45, CORE-458 s82 and CORE-464 s142.

## Reproduce from D:/Projects/testence-s873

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

from testence.export import LoadedRun
from testence.contracts import load_plan
from testence import ui_policy
select=z/'pytest-full365'/'select-policy0'
groups.append(sorted(f.parent for f in select.glob('runs/*/run.jsonl') if not f.parent.name.endswith('-collection')))
def materialize(path):
    run=LoadedRun.from_directory(path)
    base=suite if path in groups[1] else path.parents[1]
    files=sorted({e['plan']['path'] for e in run.events if e['kind']=='test.start'})
    plans=[load_plan(base/f) for f in files]
    return run,plans

from testence import controls
from time import perf_counter_ns
from statistics import median
import tracemalloc
def worklist(rows):
    return [(a,aid) for a in rows if a.assurance=='violated' for claim,ids in a.failed_ids.items() for aid in sorted(ids) if a.oracles.get((claim,aid))=='ui']
from types import ModuleType
import subprocess
revision="fcf4c8a2fe20d4f992dfc5f54ab84722d15526ff"
old=ModuleType("testence.parent_controls")
old.__package__="testence"
sys.modules[old.__name__]=old
exec(compile(subprocess.check_output(["git","show",revision+":src/testence/controls.py"]),"parent_controls.py","exec"),vars(old))

def sample(fn,mods=(old,controls)):
    times={m:[] for m in mods}
    peaks=[]
    for i in range(8):
        for m in (mods if i%2==0 else mods[::-1]):
            t=perf_counter_ns()
            res=fn(m)
            times[m].append((perf_counter_ns()-t)/1e6)
            del res
    for m in mods:
        tracemalloc.start()
        res=fn(m)
        peaks.append(tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
        del res
    return [round(median(times[m]),2) for m in mods],peaks

for group in groups[:2]:
    measurements=collections.defaultdict(list)
    for path in group:
        run,plans=materialize(path)
        assert all(e['plan_digest'] in {p.digest for p in plans} for e in run.events if e['kind']=='test.start')
        rows=list(controls.iter_proof_attempts(run))
        work=worklist(rows)
        expected={controls._test_key(a) for a,aid in work}
        pin=next(p for p in plans if p.id==work[0][0].plan_id)
        nodes={a.nodeid for a,aid in work}
        def sparse(m):
            view=m._UIIndex(run,**({"nodes":nodes} if m is controls else {}))
            return [view.checks(a).get(aid) for a,aid in work]
        def dense(m):
            view=m._UIIndex(run)
            return [view.checks(a) for a in rows]
        def indexed(m):
            view=m._AttemptIndex(run,pin).ui
            return [(view.checks(a).get(aid),view.approved(a,aid)) for a,aid in work]
        actual=controls._AttemptIndex(run,pin)
        assert actual.failed_nodes==nodes
        buckets=actual.ui._group()
        previous=old._UIIndex(run)._group()
        assert set(buckets)==expected
        assert all([id(e) for e in b]==[id(e) for e in previous[k]] for k,b in buckets.items())
        print(path.name,len(previous),len(buckets),sum(map(len,previous.values())),sum(map(len,buckets.values())),len(work))
        for f in (sparse,dense,indexed):
            assert f(controls)==f(old)
            times,peaks=sample(f)
            measurements[f.__name__].append(times+peaks)
    for name,rows in measurements.items():
        a,b,x,y=[sum(column) for column in zip(*rows)]
        print(name,round(a,2),round(b,2),round((1-b/a)*100,2),int(x/len(group)),int(y/len(group)),round((1-y/x)*100,2),flush=True)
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

from testence.export import LoadedRun
from testence import controls
from collections import Counter
paths=[p for group in groups for p in group]
for f in sorted(z.glob('pytest-full*/rerun-consumer*/runs/*/run.jsonl')):
    if any(s.endswith("current") for s in f.parts):continue
    if 'pytest-full155' <= f.parents[3].name <= 'pytest-full365':paths.append(f.parent)
for tag in ("negative-proof0","test_demo_run_accepts_green_an0","test_serial_input_requires_ver*","test_torn_tail_counts_towards_*"):
    paths+=sorted({p.parent for base in (z/"pytest-full365").glob(tag) for p in base.rglob("run*.jsonl")})
assert len(set(paths))==len(paths)==85

from types import ModuleType
import subprocess
revision="fcf4c8a2fe20d4f992dfc5f54ab84722d15526ff"
old=ModuleType("testence.parent_controls")
old.__package__="testence"
sys.modules[old.__name__]=old
exec(compile(subprocess.check_output(["git","show",revision+":src/testence/controls.py"]),"parent_controls.py","exec"),vars(old))
totals=Counter()
proofs={}
for path in paths:
    run=LoadedRun.from_directory(path)
    before=list(old.iter_proof_attempts(run))
    after=list(controls.iter_proof_attempts(run))
    assert [vars(x) for x in before]==[vars(x) for x in after]
    totals.update(inputs=1,final=len(after),repeated=sum(x.repeated for x in after),oracles=sum(len(x.oracles) for x in after))
    if any("ui" in x.oracles.values() for x in after):
        current=controls._UIIndex(run)
        previous=old._UIIndex(run)
        for act in after:
            assert current.checks(act)==previous.checks(act)
            totals["ui"]+=len(current.checks(act))
    control=controls.run_control(run)
    if control:
        assert old.evaluate_negative_proof(run,[run])==controls.evaluate_negative_proof(run,[run])
    if path in paths[-14:-8]:
        proofs[path.name]=run
for g,n in (("r-20261226-193556-cff976","r-20261226-193557-43a9a1"),("r-acceptance-healthy","r-acceptance-negative-control")):
    green,negative=proofs[g],proofs[n]
    baseline=old.evaluate_negative_proof(green,[negative])
    current=controls.evaluate_negative_proof(green,[negative])
    assert baseline==current
    print(n,current["counts"],current["variants"]["counts"])
print(totals)

'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_control_index.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/controls.py","tests/test_control_index.py")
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

## Next proving run on an authorized host

Plan `orders`, case and claim `save`, assertion `result`, control
`drop-save`. Green must retain variants a and b on attempt 1. Each
control retains only its own failed variant on attempt 2. Variant c
must stay green in both. Check collisions, legacy masking and partial
API interruptions as well. Inspect the logs under the fresh lab directory.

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
$lab="$z/s473-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_control_index.py tests/test_attempt_aliases.py tests/test_negative_actions.py tests/test_ui_select.py tests/test_ui_policy.py tests/test_negative_ui.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'negative controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
