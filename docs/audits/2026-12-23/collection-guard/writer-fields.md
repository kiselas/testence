# S8-469 · Repeated evidence fields within a test attempt

27 December 2026 on Windows 11, CPython 3.13.11. Testence
`codex/outcome-scopes` against `367ef285d4689cb9164aaba4c01e19e67acdfcd5`.
Archived NextDish `135437be8b459b826ef19cc776fbc177b5686580`.
No application, CI, browser or release change.

## Scope of reuse

After [binding the stable plan fields](writer-binding.md) each event
still had to redact its parameters, targets, fingerprints and assertion
details. Apply the [report masking technique](ledger-redaction.md) to
the [writer](../../../../src/testence/evidence/writer.py) while holding
its lock. A single slot retains decisions for the current bound test.
Discard it at bind, unbind, a fresh start, end, switch to another
eligible test, registration of a new secret and close. A direct policy
with mutable sets takes the full sanitization path, including bindings.

[The recursive walk](../../../../src/testence/evidence/sanitize.py)
still checks key sensitivity and surrounding name/value pairs before
text reuse. Store at most 512 key decisions for keys up to 96 characters
and 2,048 unchanged native strings up to 512 characters. Never reuse
mutable output, changed strings, embedded JSON, custom string subclasses
or attachments with other limits. The existing limit on ledger strings,
listener isolation, assertion validation, flush and sync rules remain.

## Evidence

Archived synthetic data only. Two 1,000-case runs on four workers,
`r-20261225-202752-a55b62` and `r-20261225-202943-b3043e` under
`$z/scale306/{0-full,0-shell}/runs`. Each includes 996 verified cases
and four violations. Six 24-case NextDish runs in
`$suite/runs/s8295-ch{y,z,aa,ab,ac,ad}-pairedcss` with 20 verified
and four violations each. Last ID `s8295-chad-pairedcss` still has
CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142 outstanding.

1. Isolate the per-event fields by excluding fixed identity, plan, claims
   and envelope fields. Keep the recorded order in each shard. Compare
   JSON strings from full masking and bounded reuse, alternating ABBA
   and BAAB by archive. The timer only covers constructing the cleaned
   payloads. For 54,008 bound events over two passes per method, summed
   time fell from 15,009.50 to 8,409.38 ms (43.97%). For 42,690 NextDish
   events over two passes it fell from 19,339.81 to 7,328.94 ms (62.10%).
   Every comparison matched.
2. Reconstruct bindings from test.start and process all physical events
   using deferred writers. Compare the parent _emit from git with the
   current implementation. Use the same timestamp stream from disk.
   Measure bind, emit, event construction, assertion checks, JSON,
   UTF-8 encoding, queueing and unbind. Compare SHA-256 of concatenated
   queued bytes per shard outside the measurement. All 96,988 input
   events were processed per method in each order. All hashes matched
   between implementations. Timings below are summed ms per group.
   The second process reversed every pair.

| Input | Order | Parent ms | Candidate ms | Reduction |
|---|---|---:|---:|---:|
| Two 1,000-case archives | Forward | 17,367.97 | 13,871.31 | 20.13% |
| Two 1,000-case archives | Reverse | 24,651.38 | 17,765.41 | 27.93% |
| Six NextDish archives | Forward | 16,693.94 | 7,914.65 | 52.59% |
| Six NextDish archives | Reverse | 18,981.57 | 9,959.69 | 47.53% |

The candidate took less time in all 16 archive pairs. Host load varied.
The fields were already sanitized. Runtime secrets and their registration
history cannot be reconstructed from them. The projections exclude disk
writes, sync, callbacks, real concurrent workers, browser and application.
The two experiments overlap. No estimate for a six-hour suite follows.

## Checks and next proof

Ruff checked 555 files. Mypy passed on 160 source files and three touched
modules. AST counted [27 new cases](../../../../tests/test_writer_event_redaction.py).
No pytest or browser run under primary laptop background rules.
Verify context changes, runtime secrets, alias changes, concurrent callbacks,
mutable parameters, ordered listener delivery and both durability settings
on an authorized host. Compare full four-worker wall time and p95 step time
with the same assertions, violations and proof coverage before projecting
any saving to real runs.

## Reproduction from D:/Projects/testence-s873

The two process commands differ only in the order of the writer pair.
The scripts read the saved synthetic records without activating the writers.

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

import time
from testence.evidence.sanitize import recorded_policy,sanitize
from testence.evidence.writer import EvidenceWriter,_BOUND_STRINGS
exclude=_BOUND_STRINGS | set("plan claims worker event_id seq ts v kind test run".split())
def records(path):
    for log in sorted(path.glob("run*.jsonl")):
        with log.open("rb") as f:
            events=list(map(json.loads,f))
        policy=recorded_policy(events)
        items=[(e["test"],e["kind"],{k:v for k,v in e.items() if k not in exclude})
               for e in events if e.get("test") and e.get("case_id")]
        if items:yield policy,items
def project(policy,items,candidate):
    with EvidenceWriter(z,run_id="archive",deferred=True,redaction_policy=policy) as writer:
        assert writer._fixed_policy
        secrets=writer._redact_values
        start=time.perf_counter_ns()
        if candidate:
            output=[writer._masked_fields(test,kind,data) for test,kind,data in items]
        else:
            output=[sanitize(data,secrets=secrets,policy=policy) for test,kind,data in items]
        elapsed=time.perf_counter_ns()-start
        return elapsed/1e6,json.dumps(output,ensure_ascii=False,separators=(',',':'))
for group in groups:
    total=collections.Counter()
    for i,path in enumerate(group):
        pair=[0.,0.]
        count=0
        for policy,items in records(path):
            count+=len(items)
            baseline=None
            for k in (0,1,1,0):
                arm=(k+i)%2
                duration,body=project(policy,items,arm)
                if baseline is None:baseline=body
                assert body==baseline
                pair[arm]+=duration
            del baseline,body
        print(path.name,count,*(round(v,3) for v in pair),flush=True)
        total.update(rows=count,old=pair[0],new=pair[1])
    print(total,round(100*(1-total["new"]/total["old"]),2),flush=True)

'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
foreach($direction in "forward","reverse"){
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

import hashlib,subprocess,textwrap,time
from unittest.mock import patch
from testence.evidence import writer,events
from testence.evidence.sanitize import recorded_policy
code=subprocess.check_output(["git","show","367ef285d4689cb9164aaba4c01e19e67acdfcd5:src/testence/evidence/writer.py"]).decode().replace("\r\n","\n")
scope=vars(writer).copy()
src=code[code.index("    def _emit("):code.index("    def _write_run_manifest(")]
exec(compile("from __future__ import annotations\n"+textwrap.dedent(src),"parent.py","exec"),scope)
class Parent(writer.EvidenceWriter):
    _emit=scope["_emit"]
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
for group in groups:
    total=collections.Counter()
    for i,path in enumerate(group):
        pair=[0.,0.]
        n=0
        for log in sorted(path.glob("run*.jsonl")):
            with log.open("rb") as f:rows=list(map(json.loads,f))
            if not rows:continue
            inputs=prepare(rows)
            n+=len(rows)
            hashes=set()
            for a in ((i%2,1-i%2) if sys.argv[4]=="forward" else (1-i%2,i%2)):
                elapsed,digest=process((Parent,writer.EvidenceWriter)[a],rows,inputs)
                hashes.add(digest)
                pair[a]+=elapsed
            assert len(hashes)==1
        print(path.name,n,*(round(v,3) for v in pair),flush=True)
        total.update(rows=n,old=pair[0],new=pair[1])
    print(total,round(100*(1-total["new"]/total["old"]),2),flush=True)

'@ | & $tv -B - $suite $z $p $direction
if($LASTEXITCODE){throw 'archive'}
}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_writer_event_redaction.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/evidence/writer.py","src/testence/evidence/sanitize.py","tests/test_writer_event_redaction.py")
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

## Sequential controls on an authorized host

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
$lab="$z/s469-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_writer_event_redaction.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_leaks.py tests/test_evidence_durability.py tests/test_ledger_redaction.py tests/test_redaction.py tests/test_redaction_policy.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'writer controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
