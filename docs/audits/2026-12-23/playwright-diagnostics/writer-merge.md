# S8-487 · Update the ordered event with masked fields

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `556b59a125c6cc32fc90c1d9011f687b9bf64810`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the browser, UI actions, plans, claims, CI or release.

## Change and safety

[The writer](../../../../src/testence/evidence/writer.py) already builds a
private ordered mapping for each event. Reuse its slots instead of making
another dictionary in Python. Insert masked binding values first, then
the sanitized dynamic fields, including explicit overrides. Keep the
original field selection and separate plan and claim copies. Check that
the redactor returned the same field names before updating the mapping
so an omitted value cannot silently retain its unmasked original.
A mismatch fails before stamping, queueing or notifying listeners.

An experiment caching the dynamic key list as well gave a small overall
benefit but required special paths for overrides and changing assertion
inventory. Kept only the update of existing slots and the field guard.
No extra persistent state or change to durability.

## Verification

Same [deferred writer comparison](writer-keys.md) over all 96,988 archived
events. Rebuild bindings, use the recording's timestamps and compare
SHA-256 of concatenated queue bytes per shard. Both orders matched on
all journals. Each row sums one pass per journal with pair order varied
by shard and journal. Both comparisons use separate processes in the
two orders. The combined comparison loads the earlier writer and
sanitizer from `42acf66e176e2f7ff0e82ffb6b2199a8e9cb6357`.

| Change | Archive group | Flag | Parent ms | Candidate ms | Reduction |
| --- | --- | ---: | ---: | ---: | ---: |
| S8-487 | Two large runs | 1 | 6757.63 | 6591.23 | 2.46% |
| S8-487 | Two large runs | 0 | 6825.77 | 6490.46 | 4.91% |
| S8-487 | Six NextDish runs | 1 | 6149.10 | 6040.89 | 1.76% |
| S8-487 | Six NextDish runs | 0 | 4225.24 | 4250.50 | −0.60% |
| S8-486 + S8-487 | Two large runs | 0 | 9048.88 | 7425.06 | 17.94% |
| S8-486 + S8-487 | Two large runs | 1 | 8491.37 | 7193.56 | 15.28% |
| S8-486 + S8-487 | Six NextDish runs | 0 | 5123.34 | 4845.92 | 5.41% |
| S8-486 + S8-487 | Six NextDish runs | 1 | 4636.04 | 4239.80 | 8.55% |

The isolated change is uncertain on NextDish. The combined comparison
saved 649–812 ms per 1,000 cases averaged over the two large journals
r-20261225-202752-a55b62 and r-20261225-202943-b3043e. This is serial
preparation of sanitized inputs in memory. It excludes disk, flushing,
listener callbacks, actual concurrency, browser and application. No
projection to wall time on a production suite.

## Next Playwright target

For every passing attempt matched a single test.waits by proof_id.
The two large archives had 1,992 passing attempts, including 3,984
successful expect_text calls totaling 57,447.8 ms and 1,992 successful
clicks totaling 55,510.3 ms. In the six NextDish runs, 120 passing
attempts had 558 successful expect_visible calls totaling 147,698.0 ms,
3,000 successful clicks totaling 133,909.4 ms and 2,262 successful
expect_text calls totaling 44,333.5 ms. Separate app readiness from
driver polling before proposing any change. An operation total cannot
identify avoidable work.

Ruff passed on 574 files and mypy on 161 source files and two touched
files after adding a listener list annotation. AST counted
[28 new cases](../../../../tests/test_writer_field_order.py). Pytest,
synthetic damage controls and Chromium remain pending under the primary
laptop background policy. No new UI ID. Last saved run s8295-chad-pairedcss
has 20 verified cases and violations at CORE-455 s131, CORE-463 s45,
CORE-458 s82 and CORE-464 s142.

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

'@
$pair=@'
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
$modules=@'
old=prior("evidence/writer","556b59a125c6cc32fc90c1d9011f687b9bf64810")

'@
foreach($reverse in 1,0){
    "REVERSE=$reverse`n$common`n$modules`n$pair" | & $tv -B - $suite $z $p
    if($LASTEXITCODE){throw 'writer pair'}
}
$modules=@'
old=prior("evidence/writer","42acf66e176e2f7ff0e82ffb6b2199a8e9cb6357")
previous=prior("evidence/sanitize","42acf66e176e2f7ff0e82ffb6b2199a8e9cb6357")
for key in ("_SecretHistory","_LedgerMemo","_sanitize","sanitize","sanitize_text"):
    setattr(old,key,getattr(previous,key))

'@
foreach($reverse in 0,1){
    "REVERSE=$reverse`n$common`n$modules`n$pair" | & $tv -B - $suite $z $p
    if($LASTEXITCODE){throw 'writer pair'}
}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from testence import metrics,timing_waits
from collections import Counter
for group in groups:
    counts=Counter()
    tenths=Counter()
    tests=0
    outcomes=Counter()
    elapsed=Counter()
    for root in group:
        events=metrics.read_raw_run(root)
        good={e["proof_id"] for e in events if e.get("kind")=="test.end" and e["status"]=="passed"}
        tests+=len(good)
        waits=[e for e in events if e["kind"]=="test.waits" and e["proof_id"] in good]
        assert len(waits)==len(good)==len({e["proof_id"] for e in waits})
        for row in waits:
            for op,data in row["by_op"].items():
                name=op if op in timing_waits.OPERATIONS else "other"
                if name in ("expect_visible","expect_text","click","goto"):
                    for status,bucket in data["outcomes"].items():
                        outcomes[name,status]+=bucket["n"]
                        elapsed[name,status]+=round(bucket["ms"]*10)
                counts[name]+=data["n"]
                tenths[name]+=round(data["ms"]*10)
    print(tests,sum(counts.values()),tenths.total()/10,[(k,counts[k],v/10,round(v/(10*counts[k]),2)) for k,v in tenths.most_common(9)])
    print([(k,v,elapsed[k]/10) for k,v in outcomes.items()])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_writer_field_order.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/evidence/writer.py","tests/test_writer_field_order.py")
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
$lab="$z/s487-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
