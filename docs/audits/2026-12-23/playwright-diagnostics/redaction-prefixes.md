# S8-491 · Redaction of repeated names and token prefixes

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `f3fe3968602517b3bc58a3142df93c8532a66920`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the browser, plan, test verdicts, CI or release.

## Profile and change

A cProfile pass over the largest shard of the first scale archive
recorded 149,336 calls to _sanitize for 6,922 events. The first
NextDish archive had 165,925 calls for 7,149 events. The recursive walk
included 44,612 and 17,688 free-text checks respectively. The
[redactor](../../../../src/testence/evidence/sanitize.py) now starts a
provider match at a fixed literal. Its negative lookbehind then checks
the character just before that same literal. At position zero neither
the old nor the new lookbehind can find a preceding word character or
hyphen. The card expression consumes its first digit before the same
boundary check. That digit cannot be a newline. No change to the
remaining digits, checksum, right boundary, replacement span or order.
A static comparison matched all twelve expanded alternatives, flags
and the rest of the card expression against the parent.

Repeated names in assignments also consume time. On the scale shard
4,024 of 10,377 candidate names were sha256. On NextDish 1,691 of
8,774 were css and 557 were label. Seven fixed names now go through the
same default-policy classification at import as the other static keys.
Additional project keys still bypass this shortcut. No dynamic names
are retained. The change leaves the treatment of enclosing fields,
embedded documents, registered secrets and value slots intact.

## Measurements

Captured already sanitized inputs passed to sanitize_text during
in-memory reconstruction. Timed each substitution separately on those
original strings, with the length gate for cards. These lists approximate
the work inside a single stage since earlier substitutions can change
later inputs. Compared every output. Two warm pairs and twelve alternating
measured pairs. Times in ms, medians, one sample per archive group.

| Stage | Shard | Strings | Parent | Current | Less time | Faster pairs |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Provider | scale gw3 | 44,612 | 42.092 | 28.935 | 31.26% | 12 |
| Card | scale gw3 | 22,077 | 31.574 | 26.475 | 16.15% | 10 |
| Assignments | scale gw3 | 9,353 | 148.982 | 136.771 | 8.20% | 10 |
| Provider | NextDish y | 17,688 | 23.979 | 13.349 | 44.33% | 12 |
| Card | NextDish y | 11,290 | 16.945 | 8.429 | 50.26% | 12 |
| Assignments | NextDish y | 3,902 | 84.622 | 72.263 | 14.61% | 11 |

An initial prefix-only change had mixed effects on whole-writer time.
Two scale passes ranged from 5.00% slower to 2.22% faster. NextDish
ranged from 4.76% slower to 1.67% faster. Repeating on the two individual
shards gave 6.16% and 1.28% lower median loop times over eight pairs.
Median thread time including digest improved 4.41% on the large shard
and regressed 0.84% on NextDish. The commands below measure the final
combination including the additional names. Do not add these percentages.

[Deferred writer protocol](writer-merge.md). Bind, emit, validate,
serialize, encode, queue and unbind in one process. Alternate order by
archive and shard, then invert. Digest every shard outside the loop.
All queued byte digests agreed over 96,988 archived events per pass.

| Archives | Order | Parent ms | Current ms | Less time |
| --- | ---: | ---: | ---: | ---: |
| Two scale runs | 0 | 8,648.39 | 8,162.60 | 5.62% |
| Two scale runs | 1 | 8,471.43 | 8,382.81 | 1.05% |
| Six NextDish runs | 0 | 4,828.44 | 4,751.65 | 1.59% |
| Six NextDish runs | 1 | 7,133.52 | 6,220.89 | 12.79% |

Each scale pair represents two thousand cases. This corresponds to
44–243 ms saved per thousand in serial in-memory processing. NextDish
has wide variability, including slower individual runs. The timer
excludes disk, sync, browser and parallel scheduling. The input archives
already have masked fields and cannot demonstrate absence of leaks.
No measured end-to-end gain. Next isolate the scalar and container costs
within the recursive walk, preserving every field and name check.

Ruff passed on 578 files. Mypy passed on 162 source files and three
changed files. Added [44 prefix and boundary cases](../../../../tests/test_redaction_prefixes.py)
and [seven project key cases](../../../../tests/test_evidence_key_checks.py).
The 20 project key cases now also check assignment strings. Pytest,
synthetic controls and Chromium are pending under the primary laptop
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

'@
$body=@'
from cProfile import Profile
from pstats import Stats
import io
for group in groups:
    log=max(group[0].glob("run*.jsonl"),key=lambda f:f.stat().st_size)
    with log.open("rb") as f:rows=list(map(json.loads,f))
    inputs=prepare(rows)
    print(group[0].name,log.name,len(rows),flush=True)
    stats=Profile()
    stats.runcall(process,writer.EvidenceWriter,rows,inputs)
    stream=io.StringIO()
    Stats(stats,stream=stream).strip_dirs().sort_stats("tottime").print_stats(18)
    print(stream.getvalue(),flush=True)
'@
"$common`n$body" | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'profile491'}
$body=@'
import importlib
san=importlib.import_module("testence.evidence.sanitize")
revision="f3fe3968602517b3bc58a3142df93c8532a66920"
previous=prior("evidence/sanitize",revision)
old=prior("evidence/writer",revision)
for key in ("_SecretHistory","_LedgerMemo","_sanitize","sanitize","sanitize_text"):
    setattr(old,key,getattr(previous,key))
import ast,re
tree=ast.parse(Path("src/testence/evidence/sanitize.py").read_text(encoding="utf-8"))
token=next(s.value for s in tree.body if isinstance(s,ast.Assign) and getattr(s.targets[0],"id","")=="_TOKEN_PREFIX")
table=ast.literal_eval(token.args[0].args[0].generators[0].iter)
assert all(prefix and "\n" not in prefix for prefix,_ in table)
prefixes=[(re.escape(p),t) for p,t in table]
assert san._TOKEN_PREFIX.pattern=="|".join(s+r"(?<![\w-]"+s+")"+t for s,t in prefixes)
raw=previous._TOKEN_PREFIX.pattern
start=r"(?<![\w-])(?:"
assert raw.startswith(start) and raw.endswith(")")
before=raw[len(start):-1]
branch=next(part for part in before.split("|") if part.startswith("[sr]"))
branch=branch+"|test)_[A-Za-z0-9]{10,}"
assert before.count(branch)==1
before=before.replace(branch,branch.replace("[sr]","s")+"|"+branch.replace("[sr]","r"))
canonical="|".join(s.replace(r"\-","-")+t for s,t in prefixes)
assert before==canonical
assert previous._TOKEN_PREFIX.flags==san._TOKEN_PREFIX.flags
assert previous._CARD.pattern.replace(r"(?<![\w-])[2-6]",r"[2-6](?<![\w-].)")==san._CARD.pattern
assert previous._CARD.flags==san._CARD.flags
print(len(prefixes),"expanded branches and card body unchanged")
'@
"$common`n$body" | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'equiv491'}
$body=@'
import importlib
san=importlib.import_module("testence.evidence.sanitize")
revision="f3fe3968602517b3bc58a3142df93c8532a66920"
previous=prior("evidence/sanitize",revision)
old=prior("evidence/writer",revision)
for key in ("_SecretHistory","_LedgerMemo","_sanitize","sanitize","sanitize_text"):
    setattr(old,key,getattr(previous,key))
from statistics import median
for group in groups:
    log=max(group[0].glob("run*.jsonl"),key=lambda f:f.stat().st_size)
    with log.open("rb") as f:rows=list(map(json.loads,f))
    inputs=prepare(rows)
    texts=[]
    original=san.sanitize_text
    def capture(text,**kwargs):
        texts.append(text)
        return original(text,**kwargs)
    with patch.object(san,"sanitize_text",capture),patch.object(writer,"sanitize_text",capture):
        process(writer.EvidenceWriter,rows,inputs)
    print(group[0].name,len(texts),sum(map(len,texts)),flush=True)
    for attr,values,sub in (("_TOKEN_PREFIX",texts,san.REDACTED),("_CARD",[v for v in texts if len(v)>=13],san._card)):
        def elapsed(pattern):
            t=time.perf_counter_ns()
            output=[pattern.sub(sub,value) for value in values]
            return (time.perf_counter_ns()-t)/1e6,output
        pairs=[]
        for i in range(14):
            pair=[None,None]
            for j in (i%2,1-i%2):pair[j]=elapsed(getattr((previous,san)[j],attr))
            assert pair[0][1]==pair[1][1]
            if i>=2:pairs.append((pair[0][0],pair[1][0]))
        a,b=map(median,zip(*pairs))
        print(attr,len(values),round(a,3),round(b,3),round(100*(1-b/a),2),sum(x>y for x,y in pairs),flush=True)
'@
"$common`n$body" | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'isolate491'}
$body=@'
import importlib
san=importlib.import_module("testence.evidence.sanitize")
revision="f3fe3968602517b3bc58a3142df93c8532a66920"
previous=prior("evidence/sanitize",revision)
old=prior("evidence/writer",revision)
for key in ("_SecretHistory","_LedgerMemo","_sanitize","sanitize","sanitize_text"):
    setattr(old,key,getattr(previous,key))
from statistics import median
for group in groups:
    log=max(group[0].glob("run*.jsonl"),key=lambda f:f.stat().st_size)
    with log.open("rb") as f:rows=list(map(json.loads,f))
    inputs=prepare(rows)
    texts=[]
    original=san.sanitize_text
    def capture(text,**kwargs):
        texts.append(text)
        return original(text,**kwargs)
    with patch.object(san,"sanitize_text",capture),patch.object(writer,"sanitize_text",capture):
        process(writer.EvidenceWriter,rows,inputs)
    print(group[0].name,len(texts),sum(map(len,texts)),flush=True)
    hits=collections.Counter()
    labels=collections.Counter()
    for text in texts:
        if ":" not in text and "=" not in text:continue
        hits["scans"]+=1
        for match in san._ASSIGNMENT.finditer(text):
            key=match.group("name")
            hits["names"]+=1
            if key in san._ORDINARY_FIELDS:
                hits["fixed"]+=1
            elif san.is_sensitive_key(key):
                hits["sensitive"]+=1
            else:
                hits["other"]+=1
                labels[key]+=1
    print(hits,len(labels),[n for _,n in labels.most_common(5)])
    print([(k,labels[k]) for k in ("http","https","localhost","C","D","c","d","r","s","tests","test","pytest","case","path","URL","file","file_path","time","sha256","data","title","css","id","role","label","exact","text","data-testid","placeholder","timeout","button","name","testid","nth","class","visible") if labels[k]])
    selected=[text for text in texts if ":" in text or "=" in text]
    def elapsed(module):
        t=time.perf_counter_ns()
        out=[module._redact_assignments(s,module.DEFAULT_POLICY) for s in selected]
        return (time.perf_counter_ns()-t)/1e6,out
    pairs=[]
    for i in range(14):
        pair=[None,None]
        for j in (i%2,1-i%2):pair[j]=elapsed((previous,san)[j])
        assert pair[0][1]==pair[1][1]
        if i>=2:pairs.append((pair[0][0],pair[1][0]))
    a,b=map(median,zip(*pairs))
    print(len(selected),round(a,3),round(b,3),round(100*(1-b/a),2),sum(x>y for x,y in pairs),flush=True)
'@
"$common`n$body" | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'isolateNames491'}
$body=@'
import importlib
san=importlib.import_module("testence.evidence.sanitize")
revision="f3fe3968602517b3bc58a3142df93c8532a66920"
previous=prior("evidence/sanitize",revision)
old=prior("evidence/writer",revision)
for key in ("_SecretHistory","_LedgerMemo","_sanitize","sanitize","sanitize_text"):
    setattr(old,key,getattr(previous,key))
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
if($LASTEXITCODE){throw 'perf491'}
$work=@'
import importlib
san=importlib.import_module("testence.evidence.sanitize")
revision="f3fe3968602517b3bc58a3142df93c8532a66920"
previous=prior("evidence/sanitize",revision)
old=prior("evidence/writer",revision)
for key in ("_SecretHistory","_LedgerMemo","_sanitize","sanitize","sanitize_text"):
    setattr(old,key,getattr(previous,key))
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
node=ast.parse(Path("tests/test_redaction_prefixes.py").read_text(encoding="utf-8"))
src=ast.parse(Path("tests/test_evidence_key_checks.py").read_text(encoding="utf-8"))
test=next(f for f in src.body if isinstance(f,ast.FunctionDef) and f.name.startswith('test_fixed_fields_'))
print("key cases",len(test.decorator_list[0].args[1].elts))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/evidence/sanitize.py","tests/test_redaction_prefixes.py","tests/test_evidence_key_checks.py")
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
$lab="$z/s491-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_redaction_prefixes.py tests/test_evidence_leaks.py tests/test_evidence_filtering.py tests/test_wait_summary.py tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
