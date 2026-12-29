# S8-470 · Match the source of a failed assertion across runs

27 December 2026 on Windows 11, CPython 3.13.11. Testence
`codex/outcome-scopes` against `ac5725748fc9ddc8ae4feaf9c3f171f4abebb6c9`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the application's tests, CI configuration, reviewed plan or release.

## Finding and decision

[Assurance](../../../../src/testence/assurance.py) checks an event against
the declaration in its own run. The old negative comparison accepted a
violated claim with the right test name and digests. Even the strict variant
check intersected assertion IDs without checking the oracle kind. A
control that substituted an API check for a UI check in both its declaration
and observed failure could therefore receive credit under unchanged digests.
A single candidate under the same pytest node could also give the claim
credit from another variant. These are findings from code inspection.
No such substitution was identified in the two recorded control pairs.

[Proof accounting](../../../../src/testence/controls.py) now checks project,
plan, case and variant for the pair before awarding credit at either level.
Intersect failed assertion IDs with declarations for the same claim and
oracle kind. A mismatch with no eligible failure returns `stale`.
A valid independent failure still counts. Only matching IDs required in
both runs reach `failed_assertion_ids`. If the only matching failure is
optional, claim-level evidence and strict variant proof still differ.
No extra claim, control name, target or observed value is printed.
See [English CI guidance](../../../en/ci.md) and
[Russian CI guidance](../../../ru/ci.md).

Matching declarations does not validate the approved UI interaction by
itself. Retain the reviewed UI plan and step-level checks. A source change
where both sides already use the same oracle kind needs its own review.

## Verification

* The [archive set](../playwright-diagnostics/inspect-allocation.md)
  includes 85 runs, 2,343 final tests, 126 marked repeated and 8,388
  declared sources (5,930 UI, 274 API, 2,184 custom). Prior attempt
  fields matched on every row. No within-run duplicate final pytest
  node was found here. Collision behavior needs separate controls.
* Recomputed the full proof report including per-variant IDs against the
  parent for two archived green/control pairs and their control-only
  views. Both comparisons matched. `r-20261226-193556-cff976` against
  `r-20261226-193557-43a9a1` kept one proven, one stayed_green and
  one no_control. `r-acceptance-healthy` against
  `r-acceptance-negative-control` kept one proven.
* Latest NextDish `s8295-chad-pairedcss` has outstanding CORE-455 s131,
  CORE-463 s45, CORE-458 s82 and CORE-464 s142. No new UI run ID.
* Measured only constructing the attempt list from already reconciled
  runs. Four readings per method and archive with alternating order.
  Totals on two 1,000-case inputs were 432.56 → 411.13 ms. On six
  NextDish inputs of 24 tests each they were 165.72 → 205.20 ms,
  an additional 1.64 ms per archive on average. The measurements have
  mixed signs and do not establish an execution speed improvement.
* Ruff passed on 556 files. Mypy passed on 160 source files and three
  touched modules after annotating the existing variants list in
  [the replay helper](../../../../tests/test_comparison.py). The helper
  can now supply a plan ID for strict variant proof.
  [28 new checks](../../../../tests/test_negative_oracles.py) by AST
  cover synthetic UI and API substitutions, ordinary and strict receipts,
  identity conflicts, mixed required and optional failures and control order.
  These checks and full pytest remain unexecuted under primary laptop rules.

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

totals=Counter()
for path in paths:
    run=LoadedRun.from_directory(path)
    attempts=list(controls.iter_proof_attempts(run))
    duplicates=Counter(row.nodeid for row in attempts)
    totals.update(tests=len(attempts),duplicate_nodes=sum(n>1 for n in duplicates.values()),repeated=sum(a.repeated for a in attempts))
    if controls.run_control(run):
        print(path.name,run.run_status,len(attempts),Counter(r.assurance for r in attempts),controls.evaluate_negative_proof(run,[run])['counts'])
    for e in run.events:
        if e['kind']=='test.start':
            for spec in e.get('assertions') or ():
                totals[spec.get("oracle")]+=1
print(totals)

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
revision="ac5725748fc9ddc8ae4feaf9c3f171f4abebb6c9"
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
    assert [vars(x) for x in before]==[{k:v for k,v in vars(x).items() if k!="oracles"} for x in after]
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
revision="ac5725748fc9ddc8ae4feaf9c3f171f4abebb6c9"
old=ModuleType("testence.parent_controls")
old.__package__="testence"
sys.modules[old.__name__]=old
exec(compile(subprocess.check_output(["git","show",revision+":src/testence/controls.py"]),"parent_controls.py","exec"),vars(old))

import time
for group in groups:
    total=Counter()
    for i,path in enumerate(group):
        run=LoadedRun.from_directory(path)
        for k in (0,1,1,0,1,0,0,1):
            arm=(old,controls)[(k+i)%2]
            start=time.perf_counter_ns()
            attempts=list(arm.iter_proof_attempts(run))
            elapsed=(time.perf_counter_ns()-start)/1e6
            total["parent_ms" if arm is old else "current_ms"]+=elapsed
            total["attempts"]+=len(attempts)
            del attempts
    print(len(group),total)

'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_negative_oracles.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/controls.py","tests/test_comparison.py","tests/test_negative_oracles.py")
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

The synthetic assertions use claim `save` on `orders/save/blue` with
assertion IDs `result`, `record` and `original`. The control is
`drop-save`. Expect quality exit 10 on sole UI-to-API substitution
in both modes and 0 for the unchanged UI pair. Check that the old
`shop.persisted` binding cannot be proved by another variant.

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
$lab="$z/s470-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'negative controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
