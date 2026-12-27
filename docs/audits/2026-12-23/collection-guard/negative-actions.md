# S8-472 · Require approved actions in UI controls

27 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.
Testence `codex/outcome-scopes` against `766af06b451f7c489c58423c3a6cdcae4b7036a7`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the application, reviewed plans, browser runner, CI configuration
or release.

## Decision and scope

[Matching the UI operation](negative-ui.md) could still credit a control
that removed an earlier selection while keeping the result check intact.
[CI](../../../../src/testence/ci.py) already reviewed the green ledger.
It now passes that same approved plan to
[negative proof](../../../../src/testence/controls.py). The review runs
once per negative run on the first otherwise matching UI failure for
that plan. No plan is inferred from observed clicks.

[UI policy](../../../../src/testence/ui_policy.py) reuses the worker and
attempt checks, approved declaration, expectation checks, action spans,
context ownership, ordering, selection mode, transition boundaries and
test-client write checks. Visit observed assertions in ledger order.
Only a valid prior success enters the prerequisite map. A diagnostic can
suppress a secondary missing action when an earlier state failed. Proof
must still reject that later result. A control may end at its intended
failure without running the remaining assertions.

For the supplied plan only required UI assertions can earn UI credit.
A sole unapproved UI failure gives `stale` and no credited ID. An
independent eligible failure can still count. This preserves existing
claim and variant rules for non-UI checks. It does not force callers to
provide a plan or cover actions absent from the plan.
See [English guidance](../../../en/ci.md) and [Russian guidance](../../../ru/ci.md).

## Evidence

Read-only review of existing synthetic ledgers. Verified recorded plan
digests before comparison. The normal UI error lists and detailed
diagnostics matched the parent on all 11 runs covering 2,147 tests.
These were ordinary runs. The following counts are eligibility for UI
credit, not completed negative-control pairs.

* The archived booking run `r-20261226-194631-95ce99` failed `later`
  without the required select after `selected`. That failure was excluded.
  The other two recordings `r-20261226-194627-1f1abf` and
  `r-20261226-194636-f14463` had no failures to credit.
* Both 1,000-case ledgers `r-20261225-202752-a55b62` and
  `r-20261225-202943-b3043e` retained all four eligible UI failures
  per run. One offline review of the affected plan took 23.61 and
  26.59 ms respectively, after loading the plans and runs.
* Each of six NextDish runs `s8295-chy-pairedcss` through
  `s8295-chad-pairedcss` retained the five `work.listing` failures in
  CORE-463. The failed `work.sum` invalidates the prerequisite of `again`
  and the chain through `paper.link`. The five later `paper.listing`
  failures (count, doc, heading, state, sum) remain in the diagnostic
  report but do not independently qualify. Total 30 eligible out of 60.
  Reviewing plans with violated attempts took 25.82, 24.95, 27.75,
  28.86, 27.33 and 22.54 ms. Single samples under variable load,
  excluding browser execution. No new UI run ID. CORE-455 s131,
  CORE-463 s45, CORE-458 s82 and CORE-464 s142 remain unresolved.
* On 85 archived runs, 2,343 attempt rows including 126 marked repeated
  and 8,388 declarations matched the parent. The unpinned reports for
  both existing control pairs and their control-only views were unchanged.
  `r-20261226-193556-cff976` against `r-20261226-193557-43a9a1` kept
  one proven, one stayed_green and one no_control. `r-acceptance-healthy`
  against `r-acceptance-negative-control` kept one proven.
* Ruff passed on 558 files, mypy on 160 source files and four touched
  modules. [39 regression cases](../../../../tests/test_negative_actions.py)
  counted by AST. The pinned control pairs and full pytest suite await an
  authorized host. No background tests or browsers on the primary laptop.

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

from time import perf_counter_ns
from types import ModuleType
import subprocess
revision="766af06b451f7c489c58423c3a6cdcae4b7036a7"
old=ModuleType("testence.parent_ui_policy")
old.__package__="testence"
sys.modules[old.__name__]=old
exec(compile(subprocess.check_output(["git","show",revision+":src/testence/ui_policy.py"]),"parent_ui_policy.py","exec"),vars(old))
for group in groups:
    counts=collections.Counter()
    for path in group:
        run,plans=materialize(path)
        matches={p.digest for p in plans}
        assert all(e['plan_digest'] in matches for e in run.events if e['kind']=='test.start')
        a=[];b=[]
        assert old.review_ui_plans(run,plans,ui_policy.OutcomeLabels(run),diagnostics=a)==ui_policy.review_ui_plans(run,plans,ui_policy.OutcomeLabels(run),diagnostics=b)
        assert a==b
        failed={(e['case_id'],e['variant_id'],e['assertion_id']) for e in run.events if e['kind']=='assertion' and e.get('oracle_kind')=='ui' and e['outcome']=='failed'}
        active={t.plan_id for t in run.tests if t.assurance=="violated"}
        start=perf_counter_ns()
        accepted={(k[1],k[2],aid) for plan in plans if plan.id in active for k,aid in ui_policy.reviewed_ui_failures(run,plan)}
        ms=(perf_counter_ns()-start)/1e6
        assert accepted<=failed
        if group==groups[0]:assert len(accepted)==len(failed)==4
        if group==groups[1]:
            assert len(accepted)==5 and len(failed)==10
            assert {aid for _,_,aid in failed-accepted}=={"banquets.ru.core-463.paper."+key for key in ("count","doc","heading","state","sum")}
        if group==groups[2]:assert not accepted
        counts.update(tests=len(run.tests), eligible=len(accepted), failed=len(failed),plans=len(plans))
        print(path.name, len(failed),len(accepted),round(ms,2),flush=True)
        if path==group[0] or path in groups[2]:
            print("excluded",sorted(failed-accepted)[:12])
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

for path in [groups[1][-1],groups[2][1]]:
    run,plans=materialize(path)
    for plan in plans:
        rules=ui_policy.ui_rules(plan)
        failed={e['assertion_id'] for e in run.events if e['kind']=='assertion' and e.get('oracle_kind')=='ui' and e['outcome']=='failed' and e['assertion_id'] in rules}
        if not failed:continue
        eligible={aid for _,aid in ui_policy.reviewed_ui_failures(run,plan)}
        if not failed-eligible:continue
        print(plan.id)
        chain=set()
        todo=list(failed-eligible)
        while todo:
            aid=todo.pop()
            if aid in chain:continue
            chain.add(aid)
            todo.extend(rules[aid][k] for k in ('actions_after','transition_from','context_from') if k in rules[aid])
        for aid in sorted(chain):
            rule=rules[aid]
            print(aid,{k:rule[k] for k in ('actions_after','transition_from','context_from','together') if k in rule},[a['method'] for a in rule.get('actions',[])])
        detail=[]
        errors=ui_policy.review_ui_plans(run,[plan],ui_policy.OutcomeLabels(run),diagnostics=detail)[0]
        print(detail[0]['counts'])
        print([s.split(' / ')[-1][:108] for s in errors if ' / ' in s][:14])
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
revision="766af06b451f7c489c58423c3a6cdcae4b7036a7"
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
node=ast.parse(Path("tests/test_negative_actions.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/ci.py","src/testence/controls.py","src/testence/ui_policy.py","tests/test_negative_actions.py")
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

The synthetic control `drop-slot` targets claim `slot` in
`booking/time/blue`. Expect quality exit 10 on omitted, reordered,
substituted or interrupted actions, wrong context or changed expected
value. Expect exit 0 for valid control, setup, reads and cleanup. A failed
`ready` or `selected` can earn its own credit without crediting `later`.
Review logs under the fresh lab directory.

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
$lab="$z/s472-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_negative_actions.py tests/test_ui_select.py tests/test_ui_policy.py tests/test_negative_ui.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'negative controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
