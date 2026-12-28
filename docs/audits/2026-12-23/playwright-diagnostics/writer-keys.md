# S8-486 · Evidence key checks on passing steps

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `42acf66e176e2f7ff0e82ffb6b2199a8e9cb6357`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to UI actions, plans, claims, CI, browser or release.

## What changed

The [sanitizer](../../../../src/testence/evidence/sanitize.py) sees a
mixture of fixed reporting fields and arbitrary labels, including names
inside text assignments. For an exact built-in lower-case alphanumeric
ASCII string, the normalized key and only word are the string itself.
Keep allow rules, internal fields, sensitive names, project keys, fragments
and whole-word checks. Other spellings still need the full normalization
and splitting rules. More fixed field names are classified once with
the default policy. Projects with additional sensitive keys bypass that
shortcut. No dynamic names enter the static set.

An ordinary dictionary now checks name slots directly without creating a
generator. A non-sensitive name does not rule out a later sensitive field.
The typed target exception and the masking of value slots are unchanged.

## Measurements

Used the [S8-469 deferred writer methodology](../collection-guard/writer-fields.md).
Reconstruct bindings and replay recorded payloads in memory at the original
timestamps. Include bind, emit, assertion checks, JSON and UTF-8 encoding,
queueing and unbind. Compare SHA-256 of all concatenated queued bytes per
shard outside timing. The comparison is between implementations, using
the same reconstructed inputs. The raw archives have already been masked.
Run-time secret registration history, disk, synchronization, browser,
callbacks and concurrent worker execution are outside this measurement.

The initial comparison imported the old sanitizer separately but left
secret preparation on the current class. That could force repeated
conversion in the old reader. Discarded it. The commands below switch
the secret preparation class as well as both sanitizer entry points, the
recursive walk and the memo. Each of two processes alternates the order
by journal and shard. All 96,988 input events matched in both orders.

| Group | Order flag | Parent ms | Candidate ms | Reduction |
| --- | ---: | ---: | ---: | ---: |
| Two 1,000-case journals | 1 | 8209.20 | 7195.65 | 12.35% |
| Two 1,000-case journals | 0 | 7979.55 | 6649.18 | 16.67% |
| Six NextDish journals | 1 | 4619.62 | 4197.39 | 9.14% |
| Six NextDish journals | 0 | 4888.49 | 4914.18 | −0.53% |

The large pair r-20261225-202752-a55b62 and r-20261225-202943-b3043e
had 54,094 events. Its 1,992 passing attempts contributed 7,968 step
starts, 7,968 ends and 1,992 assertions. The six NextDish journals had
42,894 events. Their 120 passing attempts contributed 11,784 starts,
11,784 ends and 5,082 assertions. The NextDish total is noisy. In order
0 the first NextDish journal went from 900.21 to 1126.09 ms.

For a separate focused comparison, keep the first 20 passing attempts
on each active shard, just the two attempt boundaries, step starts,
step ends and assertions. This changes the workload and the reuse
opportunities. One warm pair and six alternating timed pairs gave these
medians. Every paired digest matched.

| Journal | Tests | Steps | Assertions | Parent ms | Candidate ms | Faster pairs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First large | 80 | 320 | 80 | 132.51 | 99.42 | 6/6 |
| s8295-chad-pairedcss | 20 | 1964 | 847 | 683.05 | 657.12 | 5/6 |

For all events of passing attempts in the first active shard of each
of these journals, counted calls separately. On 6,588 events the full
key checks went from 17,080 to 5,612 and word splitting from 16,592 to
2,196. On 5,728 NextDish events the counts went from 7,731 to 6,889 and
7,437 to 1,252. These reductions cannot predict total suite duration.

## Verification and next action

Ruff passed on 573 files and mypy on 161 source files and two touched
files. AST counted [49 new cases](../../../../tests/test_evidence_key_checks.py).
The synthetic redaction controls, pytest and live Chromium remain pending
under the primary laptop background policy. There is no new UI run ID.
Latest archived NextDish run s8295-chad-pairedcss still has 20 verified
cases and four violations at CORE-455 s131, CORE-463 s45, CORE-458 s82
and CORE-464 s142. Next measure merging mutable event fields with fixed
bindings while preserving explicit overrides, order and isolation.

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
import importlib
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
old=prior("evidence/sanitize","42acf66e176e2f7ff0e82ffb6b2199a8e9cb6357")
san=importlib.import_module("testence.evidence.sanitize")
interfaces=["_SecretHistory","_LedgerMemo","_sanitize","sanitize","sanitize_text"]

'@
$body=@'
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
            mod=(old,san)[a]
            with patch.multiple(writer,**{k:getattr(mod,k) for k in interfaces}):
                elapsed,digest=process(writer.EvidenceWriter,rows,inputs)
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
foreach($reverse in 1,0){
    "REVERSE=$reverse`n$common`n$body" | & $tv -B - $suite $z $p
    if($LASTEXITCODE){throw 'writer pair'}
}
$body=@'
from statistics import median
for path in [groups[0][0],groups[1][-1]]:
    parts=[]
    for log in sorted(path.glob("run*.jsonl")):
        with log.open("rb") as f:raw=list(map(json.loads,f))
        good=[e["proof_id"] for e in raw if e.get("kind")=="test.end" and e.get("status")=="passed"][:20]
        if not good: continue
        rows=[e for e in raw if e.get("proof_id") in good and e["kind"] in {"test.start","step.start","step.end","assertion","test.end"}]
        parts.append((rows,prepare(rows)))
    results=[[],[]]
    refs={}
    for i in range(-1,6):
        for a in (i%2,1-i%2):
            mod=(old,san)[a]
            ms=0.
            with patch.multiple(writer,**{k:getattr(mod,k) for k in interfaces}):
                for j,(rows,inputs) in enumerate(parts):
                    elapsed,digest=process(writer.EvidenceWriter,rows,inputs)
                    assert refs.setdefault(j,digest)==digest
                    ms+=elapsed
            if i>=0:results[a].append(ms)
    a,b=map(median,results)
    print(path.name,collections.Counter(e["kind"] for rows,_ in parts for e in rows),round(a,2),round(b,2),round(100*(1-b/a),2),sum(x>y for x,y in zip(*results)),flush=True)
'@
"$common`n$body" | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$body=@'
for path in [groups[0][0],groups[1][-1]]:
    for log in sorted(path.glob("run*.jsonl")):
        with log.open("rb") as f:raw=list(map(json.loads,f))
        good={e["proof_id"] for e in raw if e.get("kind")=="test.end" and e.get("status")=="passed"}
        rows=[e for e in raw if e.get("proof_id") in good]
        if rows:break
    results=[]
    for mod in (old,san):
        count=collections.Counter()
        def wrap(name):
            original=getattr(mod,name)
            def counted(*args,**kwargs):
                count[name]+=1
                return original(*args,**kwargs)
            return counted
        calls={name:wrap(name) for name in ("_sensitive_key","_normalized_key","_key_parts")}
        with patch.multiple(mod,**calls),patch.multiple(writer,**{k:getattr(mod,k) for k in interfaces}):
            results.append(process(writer.EvidenceWriter,rows,prepare(rows))[1])
        print(path.name,len(good),len(rows),count,flush=True)
    assert results[0]==results[1]
'@
"$common`n$body" | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_evidence_key_checks.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/evidence/sanitize.py","tests/test_evidence_key_checks.py")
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
$lab="$z/s486-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
