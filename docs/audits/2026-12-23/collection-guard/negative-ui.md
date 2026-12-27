# S8-471 · Match UI checks in negative controls

27 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.
Testence `codex/outcome-scopes` against `374a91f01da8925db5cf81427f878140c738bc46`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No release or changes to the application, CI, reviewed plan or browser runner.

## Decision and boundary

[Matching the assertion ID and oracle kind](negative-oracles.md) still
let a control change a UI text check to visibility or point it at another
element with unchanged digests. Source inspection identified the gap.
The available control pairs did not exercise it.

[Negative proof](../../../../src/testence/controls.py) now indexes steps
lazily for eligible UI failures. Group events per attempt, include API
requests and reuse [assurance](../../../../src/testence/assurance.py)
to recognize uninterrupted bound observations. Reuse the result per attempt
within this comparison. Match the method, engine type and recorded target
including its scope. A redacted or truncated target or engine cannot prove
identity. The report never copies these values. No matching failure means
`stale`. An independent matching failure remains eligible.

* Keep exact and unique text rules and the value-from-plan flag. Standalone
  text may come from different seeds. Step numbers and context labels can
  change. A changed target string, even one containing a seed, needs review.
* Keep the declared table count and digest. Compare the entire simultaneous
  group including ordered IDs, field targets, checks and expectations.
  A hidden field address invalidates proof from the whole group.
* Keep the screenshot baseline digest, viewport dimensions and comparison
  limits. Pixel differences and run-specific artifact names can vary.

This does not compare the preceding user actions or verify the source
of arbitrary dynamic text. Keep the approved plan and independent checks.
See [English guidance](../../../en/ci.md) and [Russian guidance](../../../ru/ci.md).

## Archive replay

* Two 1,000-case runs `r-20261225-202752-a55b62` and
  `r-20261225-202943-b3043e` covered 2,000 text assertions including
  eight failures. Six NextDish archives `s8295-chy-pairedcss` through
  `s8295-chad-pairedcss` covered 3,930 UI assertions including 60 failures.
  There were 2,850 text, 612 value, 228 visible, 102 disabled, 78 enabled
  and 60 simultaneous observations. All 5,930 observations mapped to a
  validated step. The per-assertion comparison data matched across repeated
  runs in each cohort. No address was missing, redacted or truncated.
* Forcing construction for every attempt after loading the run and collecting
  its attempts took 78.72 and 84.22 ms for the two large runs and 41.27,
  31.92, 27.71, 37.49, 34.35 and 42.97 ms for NextDish. Single readings
  under variable load. These measure offline indexing only.
* Across 85 archives the existing attempt fields matched the parent for
  all 2,343 final tests, including 126 marked repeated and 8,388 declarations.
  Full negative reports matched for control-only views and the two archived
  pairs. `r-20261226-193556-cff976` against `r-20261226-193557-43a9a1`
  kept one proven, one stayed_green and one no_control.
  `r-acceptance-healthy` against `r-acceptance-negative-control` kept one
  proven. These are API and custom controls. No archived UI control here
  demonstrates rejection of substitutions.
* Ruff passed on 557 files. Mypy passed on 160 source files and the two
  touched modules after typing the synthetic group inventory.
  [39 cases](../../../../tests/test_negative_ui.py) counted by AST await
  execution. Primary laptop rules preclude background pytest and browser
  work. No new run ID. Latest NextDish `s8295-chad-pairedcss` still has
  CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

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
from testence import controls
from collections import Counter
paths=[p for group in groups for p in group]
for f in sorted(z.glob('pytest-full*/rerun-consumer*/runs/*/run.jsonl')):
    if any(s.endswith("current") for s in f.parts):continue
    if 'pytest-full155' <= f.parents[3].name <= 'pytest-full365':paths.append(f.parent)
for tag in ("negative-proof0","test_demo_run_accepts_green_an0","test_serial_input_requires_ver*","test_torn_tail_counts_towards_*"):
    paths+=sorted({p.parent for base in (z/"pytest-full365").glob(tag) for p in base.rglob("run*.jsonl")})
assert len(set(paths))==len(paths)==85

for group in [*groups,paths[-14:-8]]:
    stats=Counter()
    shapes=Counter()
    keys={}
    for path in group:
        last={}
        for e in metrics.read_raw_run(path):
            if e['kind']=='step.start':
                last[e.get("proof_id"),e["step"]]=e
            elif e['kind']=='assertion' and e.get('oracle_kind')=='ui':
                anchor=last[e.get("proof_id"),e["step"]]
                op=anchor['operation']
                expected=e['expected']
                method=op['method']
                typ=(method,tuple(sorted(expected)),tuple(sorted(op)))
                shapes[typ]+=1
                for field in [anchor.get("target"),expected.get("target")]:
                    if not isinstance(field,str):stats["absent"]+=1
                    elif "<redacted>" in field:stats["redacted"]+=1
                    elif "<truncated:" in field:stats["truncated"]+=1
                pos=(e["case_id"],e["variant_id"],e["assertion_id"])
                current=(method,anchor.get("target"),expected.get("target"),expected.get("exact"),expected.get("unique"),expected.get("text"),expected.get("check"),op.get("engine_type"),op.get("together"))
                prev=keys.setdefault(pos,current)
                for k,v,w in zip(('method','scope','target','exact','unique','text','check','engine','group'),current,prev):
                    if v!=w:stats[k]+=1
    print(len(keys),stats)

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

import time
for group in groups:
    counts=Counter()
    previous={}
    for path in group:
        run=LoadedRun.from_directory(path)
        view=controls._UIIndex(run)
        rows=list(controls.iter_proof_attempts(run))
        started=time.perf_counter_ns()
        snapshot={}
        for attempt in rows:
            checks=view.checks(attempt)
            for aid,check in checks.items():
                key=(attempt.project_id,attempt.plan_id,attempt.case_id,attempt.variant_id,aid)
                assert key not in snapshot
                snapshot[key]=check
                counts[check[0]]+=1
                counts["failed"]+=any(aid in fail for fail in attempt.failed_ids.values())
        elapsed=(time.perf_counter_ns()-started)/1e6
        expected=sum(e.get("oracle_kind")=="ui" for e in run.events if e['kind']=="assertion")
        assert expected==len(snapshot)
        if previous:assert snapshot==previous
        previous=snapshot
        print(path.name,len(snapshot),round(elapsed,2),flush=True)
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
revision="374a91f01da8925db5cf81427f878140c738bc46"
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
    assert [vars(x) for x in before]==[{k:v for k,v in vars(x).items() if k!="attempt_id"} for x in after]
    totals.update(inputs=1,final=len(after),repeated=sum(x.repeated for x in after),oracles=sum(len(x.oracles) for x in after))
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
node=ast.parse(Path("tests/test_negative_ui.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/controls.py","tests/test_negative_ui.py")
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

The synthetic control `drop-save` targets claim `save` on `orders/save/blue`.
Require `stale` and no credited IDs for a changed sole UI failure `result`.
Verify that changing just `caption` or dropping `code` also invalidates
the group. An independent failed API assertion `record` must retain its
own credit in a mixed case. Inspect the logs under the fresh lab directory.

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
$lab="$z/s471-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_negative_ui.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'negative controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
