# S8-521 · Browser reuse in saved performance comparisons

28 December 2026 on Windows 11, CPython 3.13.11 and Playwright 1.62.0.
Testence `codex/outcome-scopes`, parent
`b3dbaaea0921efe75c524efef9770a9a3fc32600`. Synthetic NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. No application, UI plan,
claim, assertion, driver, runtime, release or CI changes.

## Where the clicks spend time

Rejoin the [six captures](step-sources.md) using the [entry boundary](path-gaps.md)
and [click receipts](click_compare.py). The 3,420 successful leaf clicks
following entry have 3,420 input events. Host spans total 117,723.87 ms.
The [native command clock](row-factories.md) has different boundaries.
Do not add or subtract the two clocks.

| Recorded interval | Total ms |
|---|---:|
| Check visible, enabled and stable | 69,906.52 |
| Before the first attempt | 17,983.85 |
| Input | 17,636.84 |
| Point and hit checks | 6,851.90 |
| Host outside driver | 3,720.69 |
| Signals | 1,292.61 |
| Finish | 270.05 |
| Preparation | 61.28 |
| Reason and retry | 0.13 |

There were 3,426 readiness checks. All six covered retries belong to
CORE-460 s57, end sequence 167, once per run. The same target at sequence
120 had none. Both saves led immediately to a passing bound text check.
Keep Playwright actionability and hit testing. The 69.9 seconds include
render waits. They do not predict removable latency.

1,296 clicks immediately precede a typed UI expectation in the same proof.
1,284 single checks passed. The other 12 steps each record five failed
UI assertions in a single failed group. All 1,344 carry both claim and
assertion IDs. The join keeps every assertion, without counting one
group's time five times. Only 54 of these pairs have explicit matching
contexts. The other 1,242 have no token on either step. Proximity alone
does not establish that the check proves a change caused by the click.
Another 576 clicks lead into untyped steps. Trace dialog closure through
the final visible response and fresh independent read next.

## What qualifies for comparison

Previously the operations digest omitted `browser_context`. The sequences
A → B → A and A → B → B could agree despite a change of engine for the
last check. [Boundary validation](../../../../src/testence/timing_bindings.py)
accepts absence at both ends or a matching nonblank string. A damaged
edge adds `invalid_operations`. The [workload](../../../../src/testence/timing_workload.py)
assigns first-use numbers in completion order within each attempt. A changed
pattern or recording coverage changes `operations` and withholds the wall
percentage. Fresh random IDs, interleaving and reassignment to other
workers preserve the pattern. Legacy steps keep the old digest contribution.

[Position diagnostics](../../../../src/testence/timing_changes.py) also
count failed operations when assigning numbers. Distinct known contexts
cannot produce an adjacent pair. Unknown context still permits temporal
adjacency. Recorded and unknown positions form separate repeated click
groups. No context token is exported. These local identifiers cannot
establish user identity, tab identity or independence of an oracle.
A run without any recorded tokens remains blind to engine changes.

## Archived results

Compared with the parent on 181 saved folders. Only the 21 folders with
explicit context metadata (964 edges) changed their operations digest.
Every other workload field including issues agreed. The six NextDish
runs and two four-worker runs have equal workloads within each series.
All wall percentages remain withheld due to failed tests.

| Consecutive comparisons | Positions each | Adjacent each | Repeated groups before → after | Pairs in groups before → after |
|---|---:|---:|---:|---:|
| 1 × 1,000 cases | 3,996 | 2,996 | 1 → 1 | 996 → 996 |
| 5 × 24 NextDish cases | 2,432 | 1,927 | 45 → 46 | 371 → 356 |

With a limit of 200 all other step comparison fields agreed. Splitting
unknown from recorded labels leaves 15 occurrences per NextDish comparison
outside repeated groups. A group needs two occurrences. No matched
position was discarded. Last NextDish capture `s8295-chad-pairedcss`
retains 20 verified and four violated cases, CORE-455 s131, CORE-463 s45,
CORE-458 s82 and CORE-464 s142. The scale inputs `r-20261225-202752-a55b62`
and `r-20261225-202943-b3043e` retain 996 verified and four violated
each. Ledgers are under the NextDish suite's runs and local scale306
directories. Host, driver and step clocks are under the corresponding
`outputs/s8155-20261221/s8295-ch*/<run>/` directories.

## Reproduce the offline analysis from the worktree

Ruff checked formatting and lint on 604 files. Mypy passed on 163
source files and separately on four changed Python files. Static
enumeration gives 41 [control cases](../../../../tests/test_timing_contexts.py).
No new pytest, browser, synthetic defect or latency run. No speed claim.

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
from step_sources import read_capture,signature,CAPTURES
from dashboard_report import targets
from transition_report import steps
from step_clock_check import validate
from click_compare import receipts
from collections import Counter,defaultdict
from statistics import median
from testence.assurance import strict_step_edge
def post():
    sig=None
    for tag in CAPTURES:
        name,events,clocks,fp,scan=read_capture(suite,z,tag)
        key=signature(name,events)
        if sig is None:sig=key
        assert sig==key
        cut={events[seq-1]['proof_id']:seq+2 for seq in steps(events,targets(events,name))}
        starts={(r['proof_id'],r['step']):r for r in events if r['kind']=='step.start'}
        folder=z/name.removesuffix("-pairedcss")/name
        samples,actions=receipts(folder,events)
        records={e['seq']:(e,own,cmd,rest) for e,own,cmd,rest,_ in validate(events,clocks)}
        for e,(cost,marks) in zip(actions,samples,strict=True):
            seq=e["seq"]
            if seq<=cut[e['proof_id']]:continue
            s=starts[e["proof_id"],e["step"]]
            assert e["status"]=="ok" and not e["children"] and strict_step_edge(s) and strict_step_edge(e)
            assert records[seq][2]['click'][0]==1
            yield tag,s,e,cost,marks,records,events
from transition_report import OWNER
from testence.timing_bindings import step_context
paths=defaultdict(Counter)
phases,counts,totals,marks_all=Counter(),Counter(),Counter(),Counter()
for tag,s,e,cost,marks,records,events in post():
    n=e["seq"]
    phases.update(cost)
    marks_all.update(marks)
    a=events[n]
    m=(a.get("operation") or {}).get("method") or a["kind"]
    counts[m]+=1
    if marks["covered"] or marks["retry"]:
        totals["covered",n,e["step"]]+=1
    if n in (120,167,239,249,261):
        if n<=167:assert s["target"]==events[118]["target"]
        paths[n].update(cost)
    if not m.startswith("expect_"):continue
    j=n+1
    while events[j]["kind"]=="assertion":j+=1
    assertions,r=events[n+1:j],events[j]
    assert assertions and a["kind"]=="step.start" and r["kind"]=="step.end"
    assert all(all(x[k]==e[k] for k in OWNER) for x in (s,a,r,*assertions))
    assert strict_step_edge(a) and strict_step_edge(r)
    ctx=step_context(s["operation"],e["operation"])
    other=step_context(a["operation"],r["operation"])
    totals["steps",m,r["status"],len(assertions),ctx==other,ctx is not None]+=1
    for b in assertions:
        assert a["step"]==r["step"]==b["step"] and b["oracle_kind"]=="ui"
        totals["checks",b["outcome"],bool(b.get("claim_id")),bool(b.get("assertion_id"))]+=1
        if n in (120,167):totals[n,m,b["outcome"]]+=1
print(counts,marks_all,totals)
print({k:round(v/1e6,2) for k,v in phases.items()})
print({n:round(c["seek"]/1e6,2) for n,c in paths.items()})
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
from testence import timing_changes as tc,timing_workload as tw
from testence.profiling import summarize
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
rev="b3dbaaea0921efe75c524efef9770a9a3fc32600"
old=prior("timing_workload",rev)
prev=prior("timing_changes",rev)
effects=Counter()
ids=set()
for i,root in enumerate(all_roots):
    raw=reader.read_run_ledgers(root)
    rows,_=_reconcile(raw,copy_events=True)
    ops=[e["operation"]["browser_context"] for e in rows if e["kind"] in ("step.start","step.end") and isinstance(e.get("operation"),dict) and "browser_context" in e["operation"]]
    if ops:
        effects["edges"]+=len(ops)
        effects["runs"]+=1
        ids.update(ops)
    a,b=old.describe(raw,rows),tw.describe(raw,rows)
    if a["operations"]!=b["operations"]:
        effects["changed"]+=1
        assert ops
        a["operations"]=b["operations"]
    compare(a,b,"work")
print(effects,len(ids))
for group in groups:
    loaded=[]
    for root in group:
        idx=tc.ComparedSteps()
        doc=timing.load(root,include_workload=True,_repeated=idx)
        legacy=prev.ComparedSteps()
        summarize(_reconcile(reader.read_run_ledgers(root),copy_events=False)[0],repeated=legacy)
        assert not any(token in json.dumps(doc) for token in ids)
        loaded.append((doc,idx,legacy))
    for (a,x,x0),(b,y,y0) in zip(loaded,loaded[1:]):
        report=timing.compare(a,b)
        work=report["workload"]
        result=tc.changes(x,y,report,200)
        prior_result=prev.changes(x0,y0,report,200)
        compare({k:v for k,v in result.items() if k!="click_pairs"},{k:v for k,v in prior_result.items() if k!="click_pairs"},"positions")
        print(prior_result.get("click_pairs",{}).get("groups"),work["wall_change_pct"],work["differences"],result["matched"],result.get("adjacent"),result.get("click_pairs",{}).get("groups"),[sum(r["count"] for r in t["click_pairs"]["rows"]) for t in (prior_result,result)])
        assert not any(token in json.dumps(result) for token in ids)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_timing_contexts.py").read_text(encoding="utf-8"))
sets={s.targets[0].id:s.value.elts for s in node.body if isinstance(s,ast.Assign) and isinstance(s.value,(ast.List,ast.Tuple))}
print(sum(math.prod(len(sets[d.args[1].id] if isinstance(d.args[1],ast.Name) else d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/timing_bindings.py","src/testence/timing_workload.py","src/testence/timing_changes.py","tests/test_timing_contexts.py")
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

## Next serial proof on an authorized lab host

Use a fresh output directory and stop at the first failing command.
Require the same verdicts, no false percentage on a changed workload,
and no lost position for fresh IDs with the same reuse pattern.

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
$lab="$z/s521-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_timing_contexts.py tests/test_timing_pairs.py tests/test_timing_aggregate.py tests/test_timing_identities.py tests/test_timing_workload.py tests/test_timing_groups.py tests/test_timing_changes.py tests/test_timing_selection.py tests/test_profiling.py --durations=40 --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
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
