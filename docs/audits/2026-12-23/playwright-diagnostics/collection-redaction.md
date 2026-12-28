# S8-496 · Mask the collected case inventory within one record

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `028cb89f74809ceb69b18aab918dbd94822b1ee3`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the browser, pytest collection, plan, verdicts, CI or release.

## Cost during collection

The [writer](../../../../src/testence/evidence/writer.py) records all selected
cases in each worker's collection.end, including cases another worker
executes. Profiling run-gw3.jsonl in r-20261225-202752-a55b62 showed
22,003 of 44,612 text checks in this one record. In the first NextDish
archive that share was 4,692 of 17,688. No case can be dropped.

For an unbound collection.end under a fixed policy use a new bounded
[redaction memo](../../../../src/testence/evidence/sanitize.py) for the
duration of that single traversal under the writer lock. Retain at most
512 short key decisions and 2,048 unchanged native strings of at most
512 characters. Keep the name/value rule, sensitive key check and
embedded document handling before any eligible reuse. Each mutable
container still gets a new copy. No sharing across records, attachments,
test attempts or manifest updates. Policies built with mutable sets
stay on the original path. No new retained writer state.

## Measurements

Used the [deferred replay method](writer-merge.md) on already sanitized
synthetic records. First compare one collection.end per worker, with
the parent and current writer using the policy from the whole shard.
A preliminary isolated pass incorrectly used default policy for every
record. All six NextDish policies differed from default. Discarded
those timings and repeated both groups with the recorded rules.
Use a fresh queue for each isolated record, starting at sequence one
on both sides. Sum each round over the group's records and compare
medians over eight alternating paired rounds after two warm pairs.
Text calls counted in separate untimed passes. All per-record queue
digests matched across both implementations and all rounds.

| Sample | Records | Cases in records | Text checks before / after | Parent ms | Current ms | Reduction | Faster rounds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 × 1,000 cases, four workers | 8 | 8,000 | 176,024 / 37,568 | 1,741.025 | 745.531 | 57.18% | 8/8 |
| 6 × NextDish | 6 | 144 | 28,152 / 10,152 | 192.093 | 120.539 | 37.25% | 8/8 |

The scale records saved about 498 ms of summed serial work per
thousand-case archive or 124 ms per worker on average. Workers in a live
run can overlap. There is no estimate here for six hours of wall time.

Next passed all events through both writers under the recorded policies,
reconstructing bindings and replaying archived timestamps. For each
shard verified one SHA-256 digest of the complete ordered queue across
both pair orders and both implementations. All 96,988 event records
were included. Each row sums elapsed time across one group. The first
writer alternates by shard, then reverses for the second pair.

| Sample | Shards | Events | Pair | Parent ms | Current ms | Reduction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Scale | 10 | 54,094 | 1 | 7,566.820 | 6,653.219 | 12.07% |
| Scale | 10 | 54,094 | 2 | 7,785.939 | 6,284.425 | 19.28% |
| NextDish | 6 | 42,894 | 1 | 5,245.146 | 5,398.814 | −2.93% |
| NextDish | 6 | 42,894 | 2 | 5,336.804 | 5,016.990 | 5.99% |

NextDish whole-queue savings are inconclusive. The queue interval includes
binding and encoding. It excludes input preparation, hashing the queue,
disk writes, manifest checkpoints, listeners and application work.
Next measure the separate manifest walk, preserving a fresh check when
secrets change. Keep disk synchronization and atomic replacement intact.

## Verification still required

Ruff passed on 582 files, mypy on 162 source files and both changed files
after annotating heterogeneous dictionaries. AST counted six new
[synthetic controls](../../../../tests/test_collection_redaction.py)
for overlapping field values, worker and controller, fresh snapshots,
mutable policies, attempts and learned secrets. Pytest and Chromium remain
pending under the primary laptop background policy. No new live run ID.
The scale run IDs are r-20261225-202752-a55b62 and r-20261225-202943-b3043e.
The [NextDish group](poll_context.py) ends with s8295-chad-pairedcss,
20 verified cases and violations at CORE-455 s131, CORE-463 s45,
CORE-458 s82 and CORE-464 s142. No product claims were reclassified.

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
def process(cls,rows,inputs,*,policy=None):
    stamps=iter(e['ts'] for e in rows)
    first=rows[0]
    with cls(z,run_id=first["run"],worker=first["worker"],project_id=first["project_id"],
             deferred=True,redaction_policy=policy if policy is not None else recorded_policy(rows)) as w, patch.object(events,"_utc_now_iso",lambda:next(stamps)):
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
revision="028cb89f74809ceb69b18aab918dbd94822b1ee3"
previous=prior("evidence/sanitize",revision)
old=prior("evidence/writer",revision)
for key in ("_SecretHistory","_LedgerMemo","_sanitize","sanitize","sanitize_text"):
    setattr(old,key,getattr(previous,key))
'@
$body=@'
import cProfile,pstats
for group in groups:
    log=max(group[0].glob("run*.jsonl"),key=lambda f:f.stat().st_size)
    with log.open("rb") as f:rows=list(map(json.loads,f))
    inputs=prepare(rows)
    print(group[0].name,log.name,len(rows),flush=True)
    with cProfile.Profile() as profiler: process(old.EvidenceWriter,rows,inputs)
    pstats.Stats(profiler).strip_dirs().sort_stats('tottime').print_stats(18)
'@
"$common`n$body" | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive496'}
$body=@'
for group in groups:
    log=max(group[0].glob("run*.jsonl"),key=lambda f:f.stat().st_size)
    with log.open("rb") as f:rows=list(map(json.loads,f))
    inputs=prepare(rows)
    print(group[0].name,log.name,len(rows),flush=True)
    counts=collections.Counter()
    records=collections.Counter()
    calls=collections.Counter()
    topkeys={}
    fn=old.sanitize
    ft=previous.sanitize_text
    def measure(text,**kw):
        counts[current]+=1
        return ft(text,**kw)
    def observe(value,**kw):
        calls[current]+=1
        topkeys[current]=[k for k in value if isinstance(value[k],(list,dict))]
        with patch.object(previous,"sanitize_text",measure):
            return fn(value,**kw)
    stamps=iter(e['ts'] for e in rows)
    first=rows[0]
    with old.EvidenceWriter(z,run_id=first["run"],worker=first["worker"],project_id=first["project_id"],
             deferred=True,redaction_policy=recorded_policy(rows)) as w, patch.object(events,"_utc_now_iso",lambda:next(stamps)),patch.object(old,"sanitize",observe):
        for test,kind,binding,data in inputs:
            current=kind
            if binding:w.bind_test(test,**binding)
            w.emit(kind,test,**data)
            if kind=="test.end":w.unbind_test(test)
    print(calls,counts, {k:topkeys[k] for k,n in counts.most_common(3)})
'@
"$common`n$body" | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive496'}
$body=@'
def archive(group):
    for root in group:
        for log in sorted(root.glob("run*.jsonl")):
            with log.open("rb") as f: rows=list(map(json.loads,f))
            if rows:yield rows
for group in groups:
    counts=collections.Counter()
    for rows in archive(group):
        if any(e["kind"]=="collection.end" for e in rows):
            counts["archives"]+=1
            counts["default"]+=int(recorded_policy(rows)==recorded_policy([]))
            counts["nonzero_seq"]+=int(any(e['seq']!=1 for e in rows if e["kind"]=="collection.end"))
    print(counts)
'@
"$common`n$body" | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive496'}
$body=@'
def archive(group):
    for root in group:
        for log in sorted(root.glob("run*.jsonl")):
            with log.open("rb") as f: rows=list(map(json.loads,f))
            if rows:yield rows
from statistics import median
for group in groups:
    total=collections.Counter()
    totals=[[0,0] for i in range(8)]
    for rows in archive(group):
        data=[r for r in rows if r["kind"]=="collection.end"]
        if not data:continue
        assert len(data)==1 and "test" not in data[0]
        record=data[0]
        total["cases"]+=len(record["cases"])
        total["records"]+=1
        total["nodeids"]+=len(record["nodeids"])
        total["bytes"]+=len(json.dumps(record,ensure_ascii=False,separators=(",",":")).encode())+1
        inputs=prepare(data)
        policy=recorded_policy(rows)
        hashes=set()
        for index,module in enumerate((old,writer)):
            lib=(previous,san)[index]
            fn=lib.sanitize_text
            def observe(text,**kw):
                total["strings",index]+=1
                return fn(text,**kw)
            with patch.object(lib,"sanitize_text",observe):
                hashes.add(process(module.EvidenceWriter,data,inputs,policy=policy)[1])
        for i in range(-2,8):
            for j in (i%2,1-i%2):
                t,digest=process((old,writer)[j].EvidenceWriter,data,inputs,policy=policy)
                hashes.add(digest)
                if i>=0:totals[i][j]+=t
        assert len(hashes)==1
    a,b=map(median,zip(*totals))
    print(len(group),total,round(a,3),round(b,3),round(100*(1-b/a),2),sum(x>y for x,y in totals),flush=True)
'@
"$common`n$body" | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive496'}
$body=@'
def archive(group):
    for root in group:
        for log in sorted(root.glob("run*.jsonl")):
            with log.open("rb") as f: rows=list(map(json.loads,f))
            if rows:yield rows
for group in groups:
    totals=[[0.,0.] for _ in range(2)]
    n=shards=0
    for rows in archive(group):
        inputs=prepare(rows)
        hashes=set()
        for i in range(2):
            j=(shards+i)%2
            for index in (j,1-j):
                t,digest=process((old,writer)[index].EvidenceWriter,rows,inputs)
                hashes.add(digest)
                totals[i][index]+=t
        assert len(hashes)==1
        n+=len(rows)
        shards+=1
    for a,b in totals:
        print(len(group),shards,n,round(a,3),round(b,3),round(100*(1-b/a),2),flush=True)
'@
"$common`n$body" | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive496'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_collection_redaction.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/evidence/writer.py","tests/test_collection_redaction.py")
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

The live control, regression checks, full suite and examples use separate
fresh directories and logs. Stop at the first failing command.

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
$lab="$z/s496-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_collection_redaction.py tests/test_report_warnings.py tests/test_target_info.py tests/test_export_many.py tests/test_diagnostic_sources.py tests/test_report_script_json.py tests/test_report.py tests/test_redaction_scalars.py tests/test_ledger_redaction.py tests/test_redaction_prefixes.py tests/test_evidence_leaks.py tests/test_evidence_filtering.py tests/test_wait_summary.py tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
