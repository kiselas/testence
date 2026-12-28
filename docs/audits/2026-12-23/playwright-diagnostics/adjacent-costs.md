# S8-503 · Repeated costs across adjacent steps

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `da0866d485210aca9e068a2c70a6a843878ee72e`.
Archived NextDish `135437be8b459b826ef19cc776fbc177b5686580`, Chromium
Headless Shell, synthetic data, one worker. This changes offline
[timing comparisons](../../../../src/testence/timing_changes.py) only.
No change to the driver, timing of clicks, retries, deadlines, UI plans,
claims, application, CI or release.

## What to investigate

[Six pinned archives](step-sources.md) have 47 clicks per run followed
immediately by an untyped step labelled as waiting for the open dialog
selector to disappear. All 282 pairs were consecutive on one proof.
The independent lab clocks recorded one native wait in 278 steps and two
in four. Summed exclusive time was 32,928.493 ms, including 10,293.824 ms
inside Playwright click and 20,603.649 ms inside wait_for. The following
leaf was expect_text for 264, another click for six and untyped for twelve.
No assumption of a subsequent assertion is safe.

| Distinct preceding label | Pairs across six runs | Native click p50 ms | Native wait p50 ms | Full pair p50 ms |
| --- | ---: | ---: | ---: | ---: |
| A | 264 | 36.532 | 76.279 | 123.530 |
| B | 12 | 31.305 | 1.790 | 38.105 |
| C | 6 | 21.810 | 1.800 | 28.912 |

The post-click scan found a value for A and an empty result for B and C.
Neither observation authorizes skipping a fresh read. C occurs only once per
run so remains in the individual diagnostics and cannot make a repeat group.
Previous [action timing](post-action.md) shows why changes on either side
alone can be misleading.

## Reproduction against the original events

`testence timing BEFORE AFTER --top 5` now shows repeated pairs in addition
to [opposite changes](step-offsets.md). See the [reference](../../../../docs/en/reference.md)
for grouping and capacity. The worker and two step.end sequences locate an
example. The display exports no label, test ID or selector. Redaction may
merge labels and the totals exclude the inter-step gap. These are leads for
investigation. No step without an operation acquires a type or UI evidence.

Each adjacent comparison y → z → aa → ab → ac → ad → y matched 2,432
successful positions and 1,927 adjacent pairs. Each contained 45 recurring
groups with 371 observations, zero over capacity. The independent ledger
calculation verified every sample, count, component and total across 270
rows. Removing only the new section reproduced the parent report in all
six comparisons. Ranges below use recorded tenth-millisecond durations.

| Example controller sequences | Occurrences per run | Combined ms per run |
| --- | ---: | ---: |
| 231, 233 · menu to enabled template button | 23 | 7,705.6–8,050.7 |
| 2875, 2877 · dialog A | 44 | 5,214.7–5,720.2 |
| 271, 274 · click then expect_text | 23 | 2,906.1–3,052.3 |

The [menu transition](button-clock.md) was the largest group in every run.
The unrounded clock measured 37,729.13 ms for 138 click steps, of which
37,224.44 ms were inside Playwright click, and 9,326.34 ms for the next
step. Native call time can include waiting for the application. Check the
DOM actionability timestamps and host span first. Protect the separate
CORE-460 first transition, require one real click and unchanged enabled
and downstream checks. Track total and p95 from click start through
enabled completion including gaps. A delayed or missing result must still
fail. No claim of live savings or an extrapolation to a six-hour suite.

Two archived four-worker 1,000-case runs `r-20261225-202752-a55b62` and
`r-20261225-202943-b3043e` matched 3,996 positions, 2,996 adjacent pairs
and one repeated group. The prior fields and text prefix were identical.
For 30 alternating comparisons after two warm-ups on loaded data, final
old/new medians were 12.305/13.690 ms on these runs and 9.527/10.237 ms
on y/z. Median paired overheads were 1.614 and 1.479 ms respectively.
An earlier pass gave 0.987 and 0.697 ms. These figures exclude reading,
profiling, rendering and browser execution.

## Verification and handoff

The last archived NextDish run `s8295-chad-pairedcss` still has 20 verified
and four violated outcomes. Keep CORE-455 s131, CORE-463 s45, CORE-458 s82
and CORE-464 s142 open. Both scale runs retain 996 verified and four
violated. Inputs stay in the ignored run directories below. The lab clocks
are under `$z/s8295-ch*/<run>/step-clock.json` with fingerprint and scan
receipts in the same folder. No new run ID. Static checks passed for 588
formatted files, Ruff, mypy on 162 source files and both changed Python
files. The [22 regression cases](../../../../tests/test_timing_pairs.py)
are counted from source. No background pytest or live browser run on the
primary notebook under the device policy. No independent review.

From the Testence worktree with the local archives, replay the read-only
analysis and static checks.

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
from testence.evidence import read_serial_ledger
from step_sources import CAPTURES,read_capture,signature,scan_times
from step_clock_check import validate
from poll_context import read_steps
from native_waits import distribution
from collections import Counter,defaultdict
seen=set()
pairs=[]
for tag in CAPTURES:
    name,events,clocks,fingerprints,scans=read_capture(suite,z,tag)
    assert read_serial_ledger(suite/"runs"/name)==events
    seen.add(signature(name,events))
    read_steps(events,clocks,name,require_totals=True)
    records=validate(events,clocks)
    fp=scan_times(events,fingerprints,scans)
    lookup={r["seq"]:r for r in fingerprints["rows"]}
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    nxt=None
    for i,(e,own,ops,*_) in enumerate(records):
        if e["children"]:continue
        prev=nxt
        nxt=i
        start=starts[e["proof_id"],e["step"]]
        if start.get("target")!="css='dialog[open]'" or start.get("intent")!="expect css='dialog[open]' gone":continue
        action,aown,aops,*_=records[prev]
        opening=starts[action["proof_id"],action["step"]]
        assert action["operation"]["method"]=="click" and action["proof_id"]==e["proof_id"]
        method=(action["operation"]["method"])
        after=next((k for k in range(i+1,len(records)) if not records[k][0]["children"]),None)
        following,fo,fc,*_=records[after]
        intervening=tuple(x["kind"] for x in events[action["seq"]:start["seq"]-1])
        target=opening["target"]
        caller=target.split("=")[0]
        anchor=tuple((s.get("kind"),s.get("oracle_kind"),s.get("outcome")) for s in events[start["seq"]:e["seq"]-1])
        a=lookup[action["seq"]]
        f=lookup[e["seq"]]
        pairs.append(dict(case=e["case_id"],s=e["step"],action=action["step"],tag=tag,delta=i-prev,
            between=intervening,trace=anchor,depth=(action["depth"],e["depth"]),caller=caller,target=target,
            body=ops["wait_for"][1],calls=ops["wait_for"][0],fp=f["ns"],own=own,click=aops["click"][1],
            tot=aown+own,act=aown,afp=a["ns"],read=a["read"],actionstate=fp[action["seq"]][0],
            iv=ops["input_value"][1],after=(following.get("operation") or {}).get("method") or "other",
            bound=following["proof_id"]==e["proof_id"],acmd=tuple(sorted(aops))))
assert len(seen)==1
print(len(pairs))
for k in ("between","delta","depth","caller","trace","calls","after","bound","acmd","actionstate"): print(k,Counter(r[k] for r in pairs))
for k in ("body","click","tot","afp","read","fp","own","act"): print(k,distribution(r[k] for r in pairs))
for i,t in enumerate(dict.fromkeys(r["target"] for r in pairs)):
    q=[r for r in pairs if r["target"]==t]
    print(i,len(q),Counter(r["actionstate"] for r in q))
    print("median",[(k,distribution(r[k] for r in q)["median_ms"]) for k in ("click","body","tot","afp","fp")])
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
from testence.evidence import read_serial_ledger
from step_sources import CAPTURES, read_capture, signature
from step_clock_check import validate
from collections import defaultdict, Counter
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
old=prior("timing_changes","da0866d485210aca9e068a2c70a6a843878ee72e")
seen=set()
truth=[]
raw=defaultdict(list)
for tag in CAPTURES:
    name,events,clocks,_,_=read_capture(suite,z,tag)
    assert read_serial_ledger(suite/"runs"/name)==events
    seen.add(signature(name,events))
    records={e["seq"]:(e,own,ops) for e,own,ops,*_ in validate(events,clocks)}
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    totals=defaultdict(list)
    for seq,(e,own,ops) in records.items():
        opening=starts[e["proof_id"],e["step"]]
        previous=opening["seq"]-1
        if previous not in records:continue
        x,t,cmd=records[previous]
        if x["children"] or e["children"] or e["status"]!="ok" or x["status"]!="ok":continue
        if any(e[k]!=x[k] for k in ("project_id","case_id","variant_id","proof_id","attempt_id","depth","worker")):continue
        method=(e.get("operation") or {}).get("method")
        if (x.get("operation") or {}).get("method")!="click" or method=="click":continue
        prior_start=starts[x["proof_id"],x["step"]]
        if not (prior_start.get("target") and opening.get("target")):continue
        key=(prior_start["target"],prior_start["intent"],opening["target"],opening["intent"],method)
        totals[key].append((previous,seq,round(x["duration_ms"]*10),round(e["duration_ms"]*10)))
        raw[key].append((x["step"],e["step"],t,own,cmd,ops))
    truth.append({v[0][:2]:(len(v),sum(x[2] for x in v),sum(x[3] for x in v)) for v in totals.values() if len(v)>1})
    assert (suite/"runs"/name)==groups[1][len(truth)-1]
assert len(seen)==1
for key,v in sorted(raw.items(),key=lambda kv:-sum(x[2]+x[3] for x in kv[1]))[:3]:
    print(len(v),Counter((x[0],x[1]) for x in v).most_common(2))
    for i in [4,5]:
        cost=Counter()
        for row in v:cost.update({k:c[1] for k,c in row[i].items()})
        print(round(sum(x[i-2] for x in v)/1e6,2),{k:round(x/1e6,2) for k,x in cost.most_common(5)})
for i,(first,second) in enumerate(zip(groups[1],groups[1][1:]+groups[1][:1])):
    a,b=old.ComparedSteps(),old.ComparedSteps()
    def load(root,index):
        return timing.load(root,profile_limit=128,include_workload=True,_repeated=index)
    baseline=timing.compare(load(first,a),load(second,b))
    baseline["step_changes"]=old.changes(a,b,baseline,128)
    new=timing.compare_runs(first,second,profile_limit=128)
    rows=new["step_changes"].pop("click_pairs")
    assert baseline==new and rows["omitted_pairs"]==0
    before,after=truth[i],truth[(i+1)%6]
    assert len(rows["rows"])==rows["groups"]==len(before)==len(after)
    weights=[]
    for r in rows["rows"]:
        s=r["sample"]
        assert s["before_seq"]==s["after_seq"]
        pos=tuple(s["before_seq"])
        n,x,y=before[pos]
        m,u,v=after[pos]
        assert n==m==r["count"]
        assert [x/10,y/10,u/10,v/10]==[r[k+"_ms"] for k in ("click_before","next_before","click_after","next_after")]
        assert ((x+y)/10,(u+v)/10,(u+v-x-y)/10)==(r["before_ms"],r["after_ms"],r["delta_ms"])
        weights.append(max(x+y,u+v))
    assert weights==sorted(weights,reverse=True)
    assert set(tuple(r["sample"]["before_seq"]) for r in rows["rows"])==set(before)
    print(first.name,rows["groups"],sum(r["count"] for r in rows["rows"]),[(r["count"],r["before_ms"],r["after_ms"],r["delta_ms"]) for r in rows["rows"][:3]])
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
from testence.timing_changes import ComparedSteps,changes,render_changes
from time import perf_counter_ns
from statistics import median
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
old=prior("timing_changes","da0866d485210aca9e068a2c70a6a843878ee72e")
for first,second in (groups[0],groups[1][:2]):
    a,b=ComparedSteps(),ComparedSteps()
    def load(root,index):
        return timing.load(root,profile_limit=5,include_workload=True,_repeated=index)
    doc=timing.compare(load(first,a),load(second,b))
    before=old.changes(a,b,doc,5)
    after=changes(a,b,doc,5)
    assert {k:v for k,v in after.items() if k!="click_pairs"}==before
    lines=render_changes(after,5)
    assert lines[:len(old.render_changes(before,5))]==old.render_changes(before,5)
    print(first.name, after.get("withheld"),after["matched"],after.get("adjacent"),after.get("click_pairs",{}).get("groups"))
    if first==groups[1][0]:
        assert "combined 7754.1 -> 7705.6 ms (-48.5 ms)" in lines[-5]
        assert "controller seq=231,233" in lines[-5]
        assert "dialog[open]" not in json.dumps(after)+"".join(lines)
    times=[[],[]]
    for i in range(32):
        for j in (i%2,1-i%2):
            f=(old.changes,changes)[j]
            t=perf_counter_ns()
            res=f(a,b,doc,5)
            elapsed=perf_counter_ns()-t
            if i>=2:times[j].append(elapsed/1e6)
            assert res==(before,after)[j]
    print([round(median(t),3) for t in times],round(median(y-x for x,y in zip(*times)),3))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_timing_pairs.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/timing_changes.py","tests/test_timing_pairs.py")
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

On an authorized interactive host, run the focused controls and suite
serially. The lab directory retains the logs. The separate menu experiment
and its negative controls remain in the [live plan](button-clock.md).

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
$lab="$z/s503-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_timing_pairs.py tests/test_timing_offsets.py tests/test_timing_changes.py tests/test_timing_selection.py tests/test_profile_ranking.py tests/test_repeated_steps.py tests/test_reader_addresses.py tests/test_assurance_scope.py tests/test_xdist_boundaries.py tests/test_shared_inventory.py tests/test_ui_policy.py tests/test_reconcile_variants.py tests/test_each_evidence.py tests/test_each_handoff.py tests/test_worker_replacement.py tests/test_variant_collection.py tests/test_ui_interrupted_writes.py tests/test_pytest_lifecycle.py tests/test_plugin_opt_in.py tests/test_debug_cycle.py tests/test_retry_workers.py tests/test_manifest_completion.py tests/test_reader_provenance.py tests/test_serial_ledger.py tests/test_reader_snapshot.py tests/test_reader_order.py tests/test_reader_merge.py tests/test_metrics.py tests/test_run_projection.py tests/test_variant_comparison.py tests/test_comparison_merge.py tests/test_timing_workload.py tests/test_manifest_checkpoints.py tests/test_startup_cost.py tests/test_wire_encoding.py tests/test_evidence_durability.py tests/test_collection_redaction.py tests/test_report_warnings.py tests/test_target_info.py tests/test_export_many.py tests/test_diagnostic_sources.py tests/test_report_script_json.py tests/test_report.py tests/test_redaction_scalars.py tests/test_ledger_redaction.py tests/test_redaction_prefixes.py tests/test_evidence_leaks.py tests/test_evidence_filtering.py tests/test_wait_summary.py tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
