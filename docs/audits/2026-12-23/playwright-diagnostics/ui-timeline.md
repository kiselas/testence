# S8-507 · Reuse the UI step sequence during approved-plan review

28 December 2026 on Windows 11, CPython 3.13.11. Testence branch
`codex/outcome-scopes` against `6ac8d8a8b4791b8c8ca6c1ee9a0e8bb709b86b2c`.
[Four-worker archives](scale.md) and [NextDish archives](step-sources.md)
from Playwright 1.62.0, Chromium Headless Shell, NextDish revision
`135437be8b459b826ef19cc776fbc177b5686580`. Synthetic, local inputs only.
The runner, browser, evidence writer, plans, product, CI and release are unchanged.

## Why this path

Parent cProfile measured 80 of 706 ms in action indexing for 2,000 tests
and 176 of 1,033 ms for 144 NextDish attempts. Instrumentation affects
these shares. The [UI proof reader](../../../../src/testence/assurance.py)
already paired each start and end and tracked intervening writes. It now
records their event offsets and one-based request ordinals for plans
requiring actions or contexts. The [plan reviewer](../../../../src/testence/ui_policy.py)
uses those pairs in closing order, then sorts each gesture list by opening
position. It still checks producer, engine, target, dispatch, selection mode,
browser context and [both weakening fields](step-weakenings.md). Only
complete attempt membership allows omitting repeated identity comparisons.
Each review rebuilds its index, including repeated plans on a mutable run.
Transition checks still see native calls and unexpected UI steps.

Static inspection exposed two hazards. Object or array step IDs could
reach dictionary lookup. A missing end, as in the
[selection regression](../../../../tests/test_ui_select.py), could suppress
the missing gesture diagnosis when the stack was rejected. Unclosed
sequences with otherwise unambiguous pairs now keep closed observations
only to locate a missing action. Both messages are diagnostic. No UI
proof, structured failure or negative credit can come from the broken
sequence. See [UI guidance](../../../en/ui-quality.md).

## Archive comparison

All 184 messages and serialized diagnostics matched across 22 directories,
2,166 tests, including earlier independent failures. Verified the recorded
plan digests. Eligibility for [negative controls](../collection-guard/negative-actions.md)
matched for every reviewed plan with violations. No new negative pairs ran.

| Input | Tests | Messages | Result |
| --- | ---: | ---: | --- |
| Two scale journals | 2,000 | 8 | All 8 UI failures still eligible |
| Six NextDish journals | 144 | 138 | 30 of 60 eligible, failed prerequisites still block the other 30 |
| Three selection journals | 3 | 3 | Lost selection in `r-20261226-194631-95ce99` still disqualifies `later` |
| Four attempt-write journals | 8 | 4 | Worker-specific diagnostics unchanged |
| Five UI policy journals | 5 | 4 | Both numbered API write errors preserved |
| Two negative-proof journals | 6 | 27 | Same messages and eligibility |

Last NextDish recording `s8295-chad-pairedcss` has 20 verified and four
violated outcomes. Preserve CORE-455 s131, CORE-463 s45, CORE-458 s82 and
CORE-464 s142. The paper checks in CORE-463 still fail after `work.sum`.
Scale runs `r-20261225-202752-a55b62` and `r-20261225-202943-b3043e`
retain four violations each. Inputs remain under `$suite/runs`,
`$z/scale306` and `$z/pytest-full365`. No new run ID.

## Timings

Two warmups followed by ten alternating pairs, median milliseconds across
the entire named group, GC disabled during measurement. Plans and events
already in memory. Compare verdicts separately from plan review.

| Work | Parent | Candidate | Lower median | Faster pairs |
| --- | ---: | ---: | ---: | ---: |
| Review two scale runs | 268.91 | 248.04 | 7.8% | 8/10 |
| Review six NextDish runs | 245.60 | 232.49 | 5.3% | 8/10 |
| Evaluate 2,000 attempts | 147.44 | 141.98 | 3.7% | 5/10 |
| Evaluate 144 NextDish attempts | 113.10 | 112.99 | 0.1% | 6/10 |

The earlier draft without unclosed-action diagnostics showed 1.8% and
9.6% lower review medians and mixed verdict results. No consistent
verdict speed gain. The final scale estimate is roughly 10.4 ms per
1,000 tests for review only. No browser timing or suite speedup follows
from this. Prioritize [lookup timing](selector-clock.md) for wall time.

## Handoff

Ruff format and lint passed across 591 files. Mypy passed on 162 source
files and the three changed Python files after fixing a shadowed import
and typing the diagnostics list. Counted [58 new cases](../../../../tests/test_ui_timeline.py)
by AST. Device rules preclude background pytest and browser execution on
the primary laptop. New fault cases, browser checks and full regression
remain unexecuted. No independent review.

From the worktree root on the archive host, the first cProfile block
was run on the parent. Rerunning that block profiles the current checkout.
The differential blocks load the pinned parent from git.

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
from testence import ui_policy as ui
from testence.metrics import load_run
from testence.export import LoadedRun
from testence.contracts import load_plan
from collections import Counter
def archives(group):
    paths=([group[0].parents[1]/"plan.json"] if len(group)==2
           else sorted((suite/"specs").glob("banquet-*.md")))
    plans=[load_plan(path) for path in paths]
    return [(LoadedRun.from_events(load_run(root)),plans) for root in group]
import cProfile,pstats
for group in groups:
    jobs=archives(group)
    profile=cProfile.Profile()
    for run,plans in jobs:
        detail=[]
        errors=profile.runcall(ui.ui_plan_errors_batch,run,plans,diagnostics=detail)
        print(len(run.tests),len(plans),sum(map(len,errors)),len(run.integrity_errors),Counter(r['counts'].get("total") for r in detail))
    pstats.Stats(profile).strip_dirs().sort_stats("tottime").print_stats(16)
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
from testence import ui_policy as ui
from testence.metrics import load_run
from testence.export import LoadedRun
from testence.contracts import load_plan
from collections import Counter
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
revision="6ac8d8a8b4791b8c8ca6c1ee9a0e8bb709b86b2c"
old=prior("ui_policy",revision)
previous=prior("assurance",revision)
old.index_ui_attempt=previous.index_ui_attempt
select=z/'pytest-full365'/'select-policy0'
groups.append(sorted(f.parent for f in select.glob("runs/*/run.jsonl") if not f.parent.name.endswith("-collection")))
def materialize(root):
    run=LoadedRun.from_directory(root)
    base=suite if root in groups[1] else root.parents[1]
    files=sorted({e['plan']['path'] for e in run.events if e['kind']=='test.start'})
    plans=[load_plan(base/f) for f in files]
    digests={spec.digest for spec in plans}
    assert all(e['plan_digest'] in digests for e in run.events if e['kind']=='test.start')
    return run,plans
def report(module,run,plans):
    detail=[]
    result=module.ui_plan_errors_batch(run,plans,diagnostics=detail)
    return result,detail
assert list(map(len,groups))==[2,6,3]
for group in groups:
    counts=Counter()
    for root in group:
        run,plans=materialize(root)
        result=report(ui,run,plans)
        assert json.dumps(result)==json.dumps(report(old,run,plans))
        failed={(e['case_id'],e['variant_id'],e['assertion_id']) for e in run.events if e['kind']=='assertion' and e.get('oracle_kind')=='ui' and e['outcome']=='failed'}
        active={t.plan_id for t in run.tests if t.assurance=="violated"}
        accepted=set()
        for plan in plans:
            if plan.id not in active:continue
            reviewed=ui.reviewed_ui_failures(run,plan)
            assert old.reviewed_ui_failures(run,plan)==reviewed
            accepted.update((k[1],k[2],aid) for k,aid in reviewed)
        assert accepted<=failed
        if group==groups[0]:assert len(accepted)==len(failed)==4
        if group==groups[1]:
            assert len(accepted)==5 and len(failed)==10
            assert {aid for _,_,aid in failed-accepted}=={"banquets.ru.core-463.paper."+key for key in ("count","doc","heading","state","sum")}
        if group==groups[2]:assert not accepted
        counts.update(tests=len(run.tests), eligible=len(accepted), failed=len(failed),plans=len(plans),issues=sum(map(len,result[0])))
    print(counts)
base=z/'pytest-full365'
for sub in ['attempt-writes0','attempt-writes1','attempt-writes2','attempt-writes3','ui-policy0','negative-proof0']:
    for root in sorted((base/sub/'runs').glob('r-*')):
        if root.name.endswith('-collection'):continue
        run,plans=materialize(root)
        result=report(ui,run,plans)
        assert json.dumps(result)==json.dumps(report(old,run,plans))
        assert all(old.reviewed_ui_failures(run,p)==ui.reviewed_ui_failures(run,p) for p in plans)
        errs=[e for group in result[0] for e in group]
        print(sub,root.name,len(run.tests),len(errs),sum("api.request #" in s for s in errs))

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
from testence import ui_policy as ui
from testence.metrics import load_run
from testence.export import LoadedRun
from testence.contracts import load_plan
from collections import Counter
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
revision="6ac8d8a8b4791b8c8ca6c1ee9a0e8bb709b86b2c"
old=prior("ui_policy",revision)
previous=prior("assurance",revision)
old.index_ui_attempt=previous.index_ui_attempt
select=z/'pytest-full365'/'select-policy0'
groups.append(sorted(f.parent for f in select.glob("runs/*/run.jsonl") if not f.parent.name.endswith("-collection")))
def materialize(root):
    run=LoadedRun.from_directory(root)
    base=suite if root in groups[1] else root.parents[1]
    files=sorted({e['plan']['path'] for e in run.events if e['kind']=='test.start'})
    plans=[load_plan(base/f) for f in files]
    digests={spec.digest for spec in plans}
    assert all(e['plan_digest'] in digests for e in run.events if e['kind']=='test.start')
    return run,plans
def report(module,run,plans):
    detail=[]
    result=module.ui_plan_errors_batch(run,plans,diagnostics=detail)
    return result,detail
import gc
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch
import testence.evidence.reconcile as rc
from testence import assurance
def measure(tag,fns,inputs):
    times=[[],[]]
    gc.collect()
    gc.disable()
    try:
        for i in range(12):
            for j in ((0,1) if i%2==0 else (1,0)):
                fn=fns[j]
                begin=perf_counter_ns()
                for args in inputs:fn(*args)
                if i>=2:times[j].append((perf_counter_ns()-begin)/1e6)
    finally:
        gc.enable()
    a,b=map(median,times)
    print(tag,len(inputs),a,b,100*(1-b/a),sum(x>y for x,y in zip(*times)),flush=True)
    print([[round(v,1) for v in sample] for sample in times],flush=True)
for group in groups[:2]:
    cases=[]
    def capture(events,end):
        cases.append((events,end))
        return assurance.evaluate_attempt(events,end)
    with patch.object(rc,"evaluate_attempt",capture):
        jobs=[materialize(root) for root in group]
    assert len(cases)==sum(len(run.tests) for run,plans in jobs)
    assert all(previous.evaluate_attempt(*x)==assurance.evaluate_attempt(*x) for x in cases)
    assert all(report(old,*args)==report(ui,*args) for args in jobs)
    measure("review",[old.ui_plan_errors_batch,ui.ui_plan_errors_batch],jobs)
    measure("verdict",[previous.evaluate_attempt,assurance.evaluate_attempt],cases)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_ui_timeline.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/assurance.py","src/testence/ui_policy.py","tests/test_ui_timeline.py")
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

On an authorized test host use a fresh directory, serial execution and
the logs under `$lab`. Inspect the missing-end control in
`test_dispatch_and_context_are_both_required` and the new timeline cases
before accepting the candidate.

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
$lab="$z/s507-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_ui_timeline.py tests/test_step_weakenings.py tests/test_negative_actions.py tests/test_negative_proof.py tests/test_ui_select.py tests/test_ui_policy.py tests/test_ui_action_windows.py tests/test_ui_actor_writes.py tests/test_ui_attempt_writes.py tests/test_ui_interrupted_writes.py tests/test_ui_together.py tests/test_ui_headings.py tests/test_assurance_scope.py tests/test_assurance_projection.py tests/test_persistence.py tests/test_compare_proof_guard.py tests/test_ui_list.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'approved UI controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
