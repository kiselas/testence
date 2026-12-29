# S8-492 · Redaction of repeated scalars and empty containers

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `2d066483bfaed84457ade357ed7236629e0ffdad`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No browser, assertion, UI, CI or release changes.

## Decisions and limits

The [reader](../../../../src/testence/evidence/sanitize.py) used a
single memo across a projection even when a caller passed mutable
sets directly to the RedactionPolicy constructor. A later field could
reuse a key or text decision made before the rules changed. The reader
now shares the [writer's eligibility check](../../../../src/testence/evidence/writer.py).
Only an exact policy with native frozensets of native strings qualifies.
Other policies are checked anew for each field. This does not rewrite
earlier output or promise atomicity for concurrent policy updates.

Look up exact string keys before calling the classifier. Keep both
memo size limits. After the enclosing name/value rule and sensitive
key check, handle native scalar values and repeated unchanged strings
before inspecting containers. Return fresh empty containers for exact
lists and dictionaries. Subclasses, nonempty containers, embedded
documents and all fields still go through their applicable rules.

Observed calls to the old writer on the largest shard of each first run.
A hit here requires a previously checked ordinary key.

| Archive | Visits | Repeated unchanged strings on hits | Number, bool or null on hits | Empty lists / lists |
| --- | ---: | ---: | ---: | ---: |
| Scale gw3 | 149,336 | 23,030 | 19,968 | 19,388 / 24,950 |
| NextDish y | 165,925 | 51,267 | 41,242 | 19,524 / 25,090 |

## Measurements

The first version still ran container checks for uncached strings and
walked empty lists. Both large-archive writer passes regressed by 3.49%
and 6.59%. Changed the dispatch and measured again. The commands below
refer to the final version.

[Reconstructed writer procedure](redaction-prefixes.md). For wall time
include binding, emission, JSON and UTF-8 encoding, queueing and unbinding.
The extra thread-time reading includes the digest. After two warm pairs
the median of eight alternating pairs on the scale shard fell from
938.558 to 879.268 ms. The candidate won 5/8. NextDish fell from 718.277
to 695.373 ms, winning 7/8. Median thread time fell 5.00% and 5.26%.

Separately reapply redaction to every physical journal and compare field
types, contents and serialized digests outside the timer. Then alternate
the two writer implementations by shard and run, reversing order in
pass 1. All queued byte digests matched on all 96,988 archived events
in each pass. Durations in milliseconds summed over each archive group.

| Stage | Archives | Events | Parent | Current | Less time |
| --- | --- | ---: | ---: | ---: | ---: |
| Redact on read | Scale | 54,094 | 4,791.16 | 3,875.86 | 19.10% |
| Redact on read | NextDish | 42,894 | 4,849.58 | 3,910.43 | 19.37% |
| Queue 0 | Scale | 54,094 | 7,792.51 | 7,454.15 | 4.34% |
| Queue 1 | Scale | 54,094 | 6,865.56 | 6,608.60 | 3.74% |
| Queue 0 | NextDish | 42,894 | 5,175.23 | 4,851.59 | 6.25% |
| Queue 1 | NextDish | 42,894 | 5,110.35 | 4,905.51 | 4.01% |

Scale represents two runs of a thousand cases each. The in-memory writer
saved about 128–169 ms per thousand cases in serial processing. Some
individual runs were slower. Redaction on read covers one pass and excludes
file I/O, reconciliation, rendering and export. These timings do not
predict wall time on four workers. Next measure full report loading and
compare per-attempt outcomes and integrity notices.

## Integrity and pending checks

Rechecked five [legacy archives](../collection-guard/ledger-redaction.md).
The first script incorrectly expected zero damage notices, which failed
on the first archive. The original fixture receipt documents an intentional
change to each journal. Required exactly one ledger.damage per archive
and retained all five notices. Each archive still had five events and
one redacted event, with both specified synthetic markers absent. The
fragment case retained its public view parameter. Output matched the
parent and the inputs were unchanged. This check covers the stored
policies only. Mutable policies require the pending controls.

Ruff passed on 579 files, mypy on 162 source files and three touched
files after annotating a mixed nested dictionary. AST counted
[65 new cases](../../../../tests/test_redaction_scalars.py). Pytest,
synthetic controls and Chromium remain pending under the primary laptop
background policy. No new run ID. Scale runs `r-20261225-202752-a55b62`
and `r-20261225-202943-b3043e`. Latest archived NextDish
`s8295-chad-pairedcss` has 20 verified cases and violations at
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
$common=@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
import hashlib,subprocess,textwrap,time
from unittest.mock import patch
from testence.evidence import writer,events
from testence.evidence.sanitize import recorded_policy
meta="project_id case_id variant_id attempt_id run_id proof_id parameters requirements issues".split()
fixed="plan claims assertions plan_digest test_digest policy_digest".split()
envelope=set("v run worker event_id seq ts kind test".split())
def prepare(rows):
    declarations={}
    inputs=[]
    for e in rows:
        kind,test=e["kind"],e.get("test")
        binding=None
        if kind=="test.start":
            binding=dict(identity={k:e[k] for k in meta},**{k:e[k] for k in fixed})
            declarations[e["proof_id"]]={k:e[k] for k in meta+fixed}
        known=declarations[e["proof_id"]] if test else {}
        data={k:v for k,v in e.items() if k not in envelope and (k not in known or known[k]!=v)}
        inputs.append((test,kind,binding,data))
    return inputs
def process(cls,rows,inputs):
    stamps=iter(e['ts'] for e in rows)
    first=rows[0]
    with cls(z,run_id=first["run"],worker=first["worker"],project_id=first["project_id"],
             deferred=True,redaction_policy=recorded_policy(rows)) as w, patch.object(events,"_utc_now_iso",lambda:next(stamps)):
        t=time.perf_counter_ns()
        for test,kind,binding,data in inputs:
            if binding:w.bind_test(test,**binding)
            w.emit(kind,test,**data)
            if kind=="test.end":w.unbind_test(test)
        elapsed=(time.perf_counter_ns()-t)/1e6
        assert not w.active and len(w._pending)==len(rows)
        digest=hashlib.sha256()
        for _,raw in w._pending:digest.update(raw)
        return elapsed,digest.digest()
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior

import importlib
san=importlib.import_module("testence.evidence.sanitize")
revision="2d066483bfaed84457ade357ed7236629e0ffdad"
previous=prior("evidence/sanitize",revision)
old=prior("evidence/writer",revision)
for key in ("_SecretHistory","_LedgerMemo","_sanitize","sanitize","sanitize_text"):
    setattr(old,key,getattr(previous,key))
'@
$body=@'
for group in groups:
    log=max(group[0].glob("run*.jsonl"),key=lambda f:f.stat().st_size)
    with log.open("rb") as f:rows=list(map(json.loads,f))
    inputs=prepare(rows)
    counts=collections.Counter()
    fn=previous._sanitize
    def observe(value, secrets, key, limit, policy, memo):
        kind=type(value).__name__
        counts["visits"]+=1
        counts[kind]+=1
        if memo is not None:
            counts["memo"]+=1
            if type(key) is str and memo.keys.get(key) is False:
                counts["ordinary_hit"]+=1
                if value is None or type(value) in (bool,int,float): counts["number_hit"]+=1
                if type(value) is str and value in memo.unchanged: counts["string_hit"]+=1
        if type(value) is list: counts["empty_list"]+=int(not value)
        if type(value) is dict:
            counts["name_scan_slots"]+=len(value)
            counts["string_slots"]+=sum(type(v) is str for v in value.values())
            counts["empty_dict"]+=int(not value)
        return fn(value,secrets,key,limit,policy,memo)
    with patch.object(previous,"_sanitize",observe),patch.object(old,"_sanitize",observe):
        process(old.EvidenceWriter,rows,inputs)
    print(group[0].name,log.name,len(rows),counts,flush=True)
'@
"$common`n$body" | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'scope492'}
$body=@'
from statistics import median
for group in groups:
    log=max(group[0].glob("run*.jsonl"),key=lambda f:f.stat().st_size)
    with log.open("rb") as f:rows=list(map(json.loads,f))
    inputs=prepare(rows)
    print(group[0].name,log.name,len(rows),flush=True)
    wall=[]
    cpu=[]
    hashes=set()
    for i in range(10):
        pair=[0,0]
        used=[0,0]
        for j in (i%2,1-i%2):
            t=time.thread_time_ns()
            pair[j],digest=process((old,writer)[j].EvidenceWriter,rows,inputs)
            used[j]=(time.thread_time_ns()-t)/1e6
            hashes.add(digest)
        assert len(hashes)==1
        if i>=2:
            wall.append(pair)
            cpu.append(used)
    for name,pairs in (("loop",wall),("thread with digest",cpu)):
        a,b=map(median,zip(*pairs))
        print(name,round(a,3),round(b,3),round(100*(1-b/a),2),sum(x>y for x,y in pairs),flush=True)
'@
"$common`n$body" | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'perf492'}
$body=@'
from attempt_projection import compare
for group in groups:
    total=0
    elapsed=[0.0,0.0]
    for i,root in enumerate(group):
        for j,log in enumerate(sorted(root.glob("run*.jsonl"))):
            with log.open("rb") as f:rows=list(map(json.loads,f))
            if not rows:continue
            outputs=[None,None]
            for a in ((i+j)%2,1-(i+j)%2):
                start=time.perf_counter_ns()
                outputs[a]=(previous,san)[a].redact_events(rows)
                elapsed[a]+=(time.perf_counter_ns()-start)/1e6
            compare(outputs[0],outputs[1],"ledger")
            def digest(items):
                h=hashlib.sha256()
                for item in items:
                    h.update(json.dumps(item,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()+b"\n")
                return h.digest()
            assert digest(outputs[0])==digest(outputs[1])
            total+=len(rows)
            del outputs
    print(len(group),total,*(round(v,2) for v in elapsed),round(100*(1-elapsed[1]/elapsed[0]),2),flush=True)
'@
"$common`n$body" | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'checkevents492'}
$body=@'
from testence.metrics import load_run
def digest(rows):
    return hashlib.sha256(json.dumps(rows,ensure_ascii=False,allow_nan=False).encode()).digest()
base=z/'pytest-full365'
names=['test_export_and_report_redact_0','test_export_masks_email_next_t0',
 'test_export_applies_the_policy0/with-policy','test_export_applies_the_policy0/plain',
 'test_fragment_policy_is_reappl0']
for name in names:
    root=base/name/'runs/r-legacy'
    assert root.is_dir()
    records=load_run(root)
    before=digest(records)
    expected=previous.redact_events(records)
    actual=san.redact_events(records)
    assert digest(expected)==digest(actual) and digest(records)==before
    content=json.dumps(actual)
    assert len(records)==5 and sum(e["kind"]=="ledger.damage" for e in actual)==1
    assert sum(a!=b for a,b in zip(records,actual,strict=True))==1
    assert content.count("<redacted>")==1 and "legacy-clear-authtoken-77" not in content
    assert "legacy-field-83" not in content
    if name==names[-1]:assert "view=compact" in content
    print(name,len(records),content.count("<redacted>"),content.count("view=compact"))
'@
"$common`n$body" | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'legacy492'}
$work=@'
def run_pair(path,i):
    totals=[0.,0.]
    counts=collections.Counter()
    for j,log in enumerate(sorted(path.glob("run*.jsonl"))):
        with log.open("rb") as f:rows=list(map(json.loads,f))
        if not rows:continue
        inputs=prepare(rows)
        good={e["proof_id"] for e in rows if e.get("kind")=="test.end" and e.get("status")=="passed"}
        counts.update(total=len(rows),passed=len(good))
        counts.update(e["kind"] for e in rows if e.get("proof_id") in good and e["kind"] in {"step.start","step.end","assertion"})
        hashes=set()
        for a in ((i+j)%2,1-(i+j)%2):
            mod=(old,writer)[a]
            elapsed,digest=process(mod.EvidenceWriter,rows,inputs)
            hashes.add(digest)
            totals[a]+=elapsed
        assert len(hashes)==1
    counts.update(parent=totals[0],current=totals[1])
    print(path.name,counts['passed'],*(round(v,2) for v in totals),flush=True)
    return counts
for group in groups:
    total=collections.Counter()
    for i,root in enumerate(group):
        total.update(run_pair(root,i+REVERSE))
    print(total,round(100*(1-total["current"]/total["parent"]),2),flush=True)
'@
foreach($reverse in 0,1){
    "REVERSE=$reverse`n$common`n$work" | & $tv -B - $suite $z $p
    if($LASTEXITCODE){throw 'writer pair'}
}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_redaction_scalars.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/evidence/sanitize.py","src/testence/evidence/writer.py","tests/test_redaction_scalars.py")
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

## Next serial proof on an authorized host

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
$lab="$z/s492-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_redaction_scalars.py tests/test_ledger_redaction.py tests/test_redaction_prefixes.py tests/test_evidence_leaks.py tests/test_evidence_filtering.py tests/test_wait_summary.py tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
