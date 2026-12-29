# S8-522 · Time a save through the visible result and the independent check

28 December 2026 on Windows 11, CPython 3.13.11 and Playwright 1.62.0.
Testence `codex/outcome-scopes`, parent
`dbe09a9af6d2851f198044715b396086e948796b`. [Six serial captures](step-sources.md)
from Testence `72b8e5f` on synthetic NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. One Headless Shell worker.
No change to the application, assertions, UI plan, CI/CD or release.

## What happens after a click

Of the [576 untyped steps](timing-contexts.md), 294 have the exact default
disappearance caption. Treat other untyped steps as unknown. In the 264
save paths the pinned `tests_e2e/testence/banquet_service.py:73–75`
calls click and then expect_hidden on the open dialog. Each recorded path
has the expected button and selector, three contiguous strict successful
leaves in the same attempt, and one passed UI assertion with its original
claim and assertion IDs inside expect_text. The click and text edges agree
on context when available. The old middle leaf lacks operation metadata.
Source inspection supplies its interpretation. The caption cannot prove
dispatch or the state before the click.

| Interval in milliseconds | Count | Sum | Median | p95 |
|---|---:|---:|---:|---:|
| Click self | 264 | 10,872.369 | 40.396 | 51.485 |
| Hidden self | 264 | 21,415.022 | 79.788 | 101.723 |
| Native wait inside hidden | 264 | 20,568.773 | 76.279 | 97.885 |
| Text self | 264 | 2,336.512 | 8.694 | 11.449 |
| Both gaps | 264 | 235 | 1 | 2 |
| Click start through text end | 264 | 35,076 | 133 | 161 |
| One save through independent assertion | 48 | 12,392 | 233.5 | 470 |
| Multiple saves through shared assertion | 54 | 48,081 | 610 | 2,143 |
| Last text end through independent assertion | 102 | 14,362 | 92.5 | 345 |

Exclusive times use the [monotonic step clock](step_clock_check.py).
Gaps and paths use ledger UTC timestamps at millisecond resolution.
Use nearest-rank p95. Intervals overlap and clocks have different edges.
Do not add rows. Of 268 native waits, four raised before another call
returned. The old clock does not identify their exception types. No action
was replayed by the check. The hidden fingerprint was empty in all 264.
Keep the fresh read since a node may be present again by then.

## Which checks confirm persistence

Follow the pinned suite's `stand/banquet_session.py:86–108` and the
[reader channel](reader-clock.md). A new serving read feeds the custom
assertion at each checkpoint. The join requires the exact assertion ID
under `banquets.ru.core-<number>`, its preceding successful custom oracle
and matching proof fields after the last text and before the next batch.
The code below spells out every UI suffix and batch. Use the source for
the independent read. An assertion label by itself cannot establish it.

| CORE | Suite source | Saves per run | Checkpoints per run |
|---|---|---:|---|
| 452 | banquet_service.py | 10 | distributed, noteddb, moveddb, backdb, partialdb, timeddb, lastdb |
| 453 | banquet_booklet.py | 6 | published, working |
| 455 | banquet_booklet.py | 5 | published |
| 465 | banquet_roster.py | 10 | roster, edited |
| 463 | banquet_back.py | 3 | stored |
| 458 | banquet_selection.py | 3 | distributed |
| 459 | banquet_confirm.py | 4 | distributed, noteddb |
| 454 | banquet_touch.py | 3 | distributed |

These 102 checkpoints verify resulting states. A shared read cannot
independently attest to each intermediate state. The outer paths also
include other checks, guest interactions and publication where applicable.
Their duration is not a database latency measurement. The last capture
`s8295-chad-pairedcss` still has 20 verified cases and violations at
CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

## Runtime and reporting changes

[Actions](../../../../src/testence/dsl/steps.py) records the DSL method,
dispatch outcome and any enabled engine context even for custom captions.
The old adapter path still waits with wait_while_visible. No new proof
kind is accepted. Render readiness, deadline, strictness, soft failures
and post-step fingerprints remain in place. Comparisons with older
untyped operations may now withhold the wall percentage.

[Playwright](../../../../src/testence/engine/playwright_cdp.py) reuses the
existing deadline clock at each intermediate timeout. It emits a summary
on timely success only. Short or traced expectations count as one native
call. The schedule and total timeout stay fixed. A later rewrite failure
clears the summary. [Validation](../../../../src/testence/timing_visibility.py)
limits each repeated hidden wait to three 100 ms windows then six 250 ms
windows. A long window requires all three short windows in the same check.
[Aggregation](../../../../src/testence/timing_waits.py) isolates damaged
metrics and includes [secondary engines](../../../../src/testence/engine/secondary_waits.py).

## Cost of processing archived wait events

84 of 181 folders had 2,439 test.waits rows. All individual and merged
wait summaries agreed with the parent. None contains the new metrics.
Lazy counters avoid 4,878 empty Counter allocations on these rows.
The first implementation iterated all metric keys unconditionally and
took 0.8% and 5.4% longer on the two workloads. A guard alone still gave
variable results. The final implementation also reuses a single validated
outcome when its count and time repeat exactly in the group. Numeric
types must pass separate checks. Mixed groups reconcile in integer tenths.

Ten alternating orders per fresh process. Times are median milliseconds
for reading events already in memory into per-test and combined outcomes.
The four-worker inputs are `r-20261225-202752-a55b62` and
`r-20261225-202943-b3043e` with 996 verified and four violations each.

| Input | Process 1 parent → current | Process 2 parent → current |
|---|---:|---:|
| 2,000 scale rows | 135.51 → 118.05 | 163.10 → 148.14 |
| 144 NextDish rows | 25.17 → 24.02 | 23.65 → 23.02 |

These small savings apply to the wait summary alone. Check loaded-host
variance and the new-format cost separately. No browser speedup measured.
Next measure disappearance of the open attribute and the driver response
on the same clock, without inserting a command into the path. Compare
full-path p95, driver load and independent checkpoints before changing
polling. Do not equate time waiting for the application with overhead.

## Offline reproduction

Use the worktree root. Ledger paths are under the NextDish runs and
scale306 directories. Capture sidecars are under
`outputs/s8155-20261221/s8295-ch*/<run>/`. Ruff passed on 605 files and
mypy passed on 163 source files plus the six changed Python files.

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
from datetime import datetime
from math import ceil
from transition_report import OWNER
from testence.timing_bindings import step_context
# Each group lists consecutive visible checks and the later DB-backed checkpoint.
d="food drink cake"
pub=[(d+" instruction clock","published")]
dist=[(d,"distributed")]
table={
 "452":dist+[("noted","noteddb"),("welcome","moveddb"),("returned","backdb"),
             ("three","partialdb"),("seventeen dessert","timeddb"),("changed","lastdb")],
 "453":pub+[("work","working")],"455":pub,
 "465":[(d+" "+" ".join(f"t{i}.saved" for i in range(1,7)),"roster"),("edit.saved","edited")],
 "463":[(d,"stored")],"458":dist,"459":dist+[("noted","noteddb")],"454":dist,
}
def ms(first,last):
    a,b=(datetime.fromisoformat(r["ts"].replace("Z","+00:00")) for r in (first,last))
    result=round((b-a).total_seconds()*1000)
    assert a.tzinfo and b>=a and b.tzinfo,(first["seq"],last["seq"])
    return result
def same(s,*rows):
    return all(all(x[k]==s[k] for k in OWNER) for x in rows)
def q(v):
    return len(v),round(sum(v),3),round(median(v),3),round(sorted(v)[ceil(.95*len(v))-1],3)
series=defaultdict(list)
counts=Counter()
chains=defaultdict(list)
for tag,s,e,cost,marks,records,events in post():
    n=e["seq"]
    a=events[n]
    if a["kind"]!="step.start" or a.get("operation"):continue
    counts["untyped"]+=1
    if a["intent"]!="expect "+str(a.get("target"))+" gone":continue
    counts["gone"]+=1
    if s.get("target")!="role='button' name='Сохранить'":continue
    assert a["target"]=="css='dialog[open]'"
    b,t,ui,u=events[n+1:n+5]
    assert [r["kind"] for r in (b,t,ui,u)]==["step.end","step.start","assertion","step.end"]
    assert s["seq"]==n-1 and u["seq"]==n+5 and same(s,e,a,b,t,ui,u)
    assert a["step"]==b["step"] and t["step"]==ui["step"]==u["step"]
    assert all(r["depth"]==s["depth"] and strict_step_edge(r) for r in (s,e,a,b,t,u))
    assert all(not r["children"] and r["status"]=="ok" for r in (e,b,u))
    assert not b.get("operation") and b["fingerprint_status"]=="empty" and not b.get("fingerprint")
    for x,y,m in ((s,e,"click"),(t,u,"expect_text")):
        op=y["operation"]
        assert op["method"]==m and op["dispatch"]=="returned" and x["operation"]==dict(op,dispatch="not_called")
    assert step_context(s["operation"],e["operation"])==step_context(t["operation"],u["operation"])
    assert ui["claim_id"]==s["case_id"] and ui["oracle_kind"]=="ui" and ui["outcome"]=="passed"
    c=records[b["seq"]][2]
    calls,wait,err=c["wait_for"]
    assert calls==err+1
    counts["calls"]+=calls
    counts["errors"]+=err
    counts["repeated"]+=int(calls>1)
    series["wait"].append(wait/1e6)
    for k,row in zip(("click","hidden","text"),(e,b,u)):
        series[k].append(records[row["seq"]][1]/1e6)
    series["gaps"].append(ms(e,a)+ms(b,t))
    series["path"].append(ms(s,u))
    case=s["case_id"].split("-")[-1]
    chains[tag,case].append((s,ui,u,events))
assert len(chains)==len(table)*6
for (tag,case),rows in chains.items():
    i=0
    for keys,key in table[case]:
        first=rows[i][0]
        for label in keys.split():
            s,ui,u,events=rows[i]
            assert ui["assertion_id"]==s["case_id"]+"."+label,(case,i,label)
            i+=1
        limit=rows[i][0]["seq"]-1 if i<len(rows) else len(events)
        aid=s["case_id"]+"."+key
        check,=[r for r in events[u["seq"]:limit] if r["kind"]=="assertion" and r.get("assertion_id")==aid and same(s,r)]
        oracle=events[check["seq"]-2]
        assert oracle["kind"]=="oracle" and oracle["ok"] and same(s,oracle)
        assert check["claim_id"]==s["case_id"] and check["oracle_kind"]=="custom" and check["outcome"]=="passed"
        series["batch"].append(ms(first,check))
        series["to_db_one_save" if len(keys.split())==1 else "to_db_multi_save"].append(ms(first,check))
        series["after_last_text"].append(ms(u,check))
    assert i==len(rows),(case,i,len(rows))
print(counts)
for k,v in series.items():print(k,*q(v))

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
from testence import timing_waits as new
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
rev="dbe09a9af6d2851f198044715b396086e948796b"
old=prior("timing_waits",rev)
old.timing_visibility=prior("timing_visibility",rev)
n=Counter()
data=[]
for i,root in enumerate(all_roots):
    rows,_=_reconcile(reader.read_run_ledgers(root),copy_events=False)
    waits=[e for e in rows if e["kind"]=="test.waits"]
    if i<8:data.append(waits)
    if not waits:continue
    n["folders"]+=1
    n["waits"]+=len(waits)
    left,right=[],[]
    for w in waits:
        for lib,group in ((old,left),(new,right)):
            one=lib.WaitOutcomes()
            one.observe(w)
            group.append(one)
        compare(old.wait_row([left[-1]],complete=True),new.wait_row([right[-1]],complete=True),"one")
        n["counter_slots_saved"]+=2-len(right[-1].probes)
        for key in right[-1].probes:n[key]+=1
    compare(old.wait_row(left,complete=True),new.wait_row(right,complete=True),"folder")
print(n)

from time import perf_counter_ns
from statistics import median
import gc
def process(lib,batch):
    acc=lib.WaitOutcomes()
    total=0
    for w in batch:
        a=lib.WaitOutcomes()
        a.observe(w)
        acc.observe(w)
        total+=bool(lib.wait_row([a],complete=True))
    return total,lib.wait_row([acc],complete=True)
for batch in (sum(data[:2],[]),sum(data[2:],[])):
    compare(process(old,batch),process(new,batch),"aggregate")
    durations=[[],[]]
    gc.collect()
    for i in range(10):
        for j in ((0,1) if i%2==0 else (1,0)):
            start=perf_counter_ns()
            process((old,new)[j],batch)
            durations[j].append((perf_counter_ns()-start)/1e6)
    a,b=map(median,durations)
    print(len(batch),round(a,2),round(b,2),round((1-b/a)*100,2))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_hidden_probes.py").read_text(encoding="utf-8"))
sets={s.targets[0].id:s.value.elts for s in node.body if isinstance(s,ast.Assign) and isinstance(s.value,(ast.List,ast.Tuple))}
print(sum(math.prod(len(sets[d.args[1].id] if isinstance(d.args[1],ast.Name) else d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/dsl/steps.py","src/testence/engine/playwright_cdp.py","src/testence/engine/secondary_waits.py","src/testence/timing_visibility.py","src/testence/timing_waits.py","tests/test_hidden_probes.py")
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

Static enumeration gives 60 [new controls](../../../../tests/test_hidden_probes.py).
No new pytest, synthetic failure injection or browser run. Require the
same visible outcomes, timely confirmations, no extra action, no proof
from disappearance alone and no leakage of invalid probe data.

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
$lab="$z/s522-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_hidden_probes.py tests/test_text_probes.py tests/test_visibility_probes.py tests/test_state_probes.py tests/test_state_deadline.py tests/test_fingerprint_diagnostics.py tests/test_render_probe.py tests/test_dsl_vocabulary.py tests/test_secondary_waits.py tests/test_timing_aggregate.py tests/test_timing_contexts.py tests/test_speed.py tests/test_release_corpus.py --durations=40 --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'hidden controls'}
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
