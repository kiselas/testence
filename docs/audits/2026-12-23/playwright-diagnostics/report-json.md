# S8-493 · Prepare the HTML report's event data

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `2ef1e5c201f5f3dc3346017e1e182a6ca8d2d82d`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the browser, UI actions, CI or release.

## Cost and design

The [report](../../../../src/testence/report/html.py) previously used
str.translate for every character of the serialized ledger. Five literal
characters require JSON escapes inside the script block. None of their
replacements contains a trigger. Scan for each character before making
an expanding replacement. Retain the original Unicode serialization,
whitespace, slashes, separators and key order.

The first candidate replaced unconditionally. Encoding the first scale
ledger regressed 4.06% by median. Isolated the final escaping stage on
the actual JSON. One warm pass and six rotating comparisons, median ms.

| Input | Characters | Triggers | translate | Unconditional | Search first |
| --- | ---: | ---: | ---: | ---: | ---: |
| Scale full, ASCII | 38,959,546 | 0 | 37.24 | 56.17 | 7.02 |
| NextDish y, Unicode | 10,819,968 | 633 | 1,621.45 | 67.74 | 65.40 |

On the same two inputs, measured the final complete _script_json call
including json.dumps. Two warm pairs followed by six alternating pairs.
The median dropped from 527.18 to 454.45 ms on scale (5/6 wins) and
1,757.26 to 238.52 ms on NextDish (6/6). Thread time fell by 13.43%
and 86.94% respectively. These inputs differ in more than language.
The new approach may allocate several successive strings when multiple
triggers occur. Peak memory and dense escaping costs remain unmeasured.

## Recheck the full data path

Rotated three configurations per archive. S8-491 uses the earlier
redactor from `2d066483bfaed84457ade357ed7236629e0ffdad`. S8-492 uses
[the scalar changes](redaction-scalars.md). S8-493 also changes script
serialization. Each pass reads and reconciles the physical ledgers,
reapplies the recorded policy and prepares the embedded JSON. Totals
in ms across each group. Excludes template insertion, disk output,
browser rendering, validation and the integration projection.

| Group | Revision | Load | Redact | JSON | Total |
| --- | --- | ---: | ---: | ---: | ---: |
| Two scale | 491 | 1,715.12 | 5,108.13 | 951.75 | 7,774.99 |
| Two scale | 492 | 1,968.85 | 4,456.19 | 1,055.64 | 7,480.68 |
| Two scale | 493 | 2,003.60 | 4,111.72 | 914.76 | 7,030.08 |
| Six NextDish | 491 | 1,510.06 | 4,300.76 | 10,698.98 | 16,509.80 |
| Six NextDish | 492 | 1,380.54 | 3,483.00 | 11,161.32 | 16,024.86 |
| Six NextDish | 493 | 1,472.67 | 3,551.72 | 1,267.36 | 6,291.76 |

The S8-492 redaction stage fell by 12.76% and 19.01% versus S8-491.
The S8-493 combined observation fell 6.02% and 60.74% versus S8-492.
The total is a single pass per configuration and includes variation
in stages unchanged by this commit. No elapsed test execution gain.

## Evidence integrity

Checked exact escape tables, absence of literal triggers, JSON round
trip, serialized byte length and digest. Compared the post-redaction
LoadedRun objects including all events, proof identities, steps,
attempt outcomes and integrity notices. Both scale runs
`r-20261225-202752-a55b62` and `r-20261225-202943-b3043e` retain
1,000 distinct variants, 996 verified and four violated. Each NextDish
archive retains 20 verified and four violated. Last archive
`s8295-chad-pairedcss` has first violations at CORE-455 s131, CORE-463
s45, CORE-458 s82 and CORE-464 s142.

Independent reads of the five [legacy archives](../collection-guard/ledger-redaction.md)
initially differed only in ledger.damage.ts, generated at read time.
Use one loaded snapshot per damaged archive across all three versions
and preserve the timestamp. All five produced identical bytes, one
redaction, one damage notice, one inconclusive failed test and an
incomplete run. Their times are excluded. Browser display of warnings
remains unverified. Next check that a target-change notice survives
an incomplete-run notice in the same page.

Ruff passed on 580 files. Mypy passed on 162 source files and two touched
files after using an ordinal translation map in the reference check.
AST counted [24 new cases](../../../../tests/test_report_script_json.py).
Pytest, Chromium and rendered output remain pending under the primary
laptop background policy. No new UI ID.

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
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from testence.metrics import load_run
from testence.export import LoadedRun
from testence.evidence.reconcile import _reconcile
from testence.report import html
from time import perf_counter_ns as clock
from collections import Counter
import hashlib,importlib
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
san=importlib.import_module("testence.evidence.sanitize")
old=prior("evidence/sanitize","2d066483bfaed84457ade357ed7236629e0ffdad")
base=z/'pytest-full365'
names=['test_export_and_report_redact_0','test_export_masks_email_next_t0',
 'test_export_applies_the_policy0/with-policy','test_export_applies_the_policy0/plain',
 'test_fragment_policy_is_reappl0']
legacy=[base/name/"runs/r-legacy" for name in names]

from statistics import median
from time import thread_time_ns
before=prior("report/html","2ef1e5c201f5f3dc3346017e1e182a6ca8d2d82d")

def prior_scan(text):
    return text.translate(before._SCRIPT_SAFE)
def replace(text):
    for k,v in html._SCRIPT_ESCAPES:
        text=text.replace(k,v)
    return text
def guarded(text):
    for k,v in html._SCRIPT_ESCAPES:
        if k in text:
            text=text.replace(k,v)
    return text
for index,paths in enumerate(groups):
    raw=json.dumps(san.redact_events(load_run(paths[0])),ensure_ascii=False)
    print(paths[0].name,len(raw),raw.isascii(),flush=True)
    by=[]
    for i in range(7):
        order=[(i+j)%3 for j in (0,1,2)]
        if (i//3+index)%2:order.reverse()
        all_ms=[0]*3
        sha=[]
        for j in order:
            fn=(prior_scan,replace,guarded)[j]
            t=clock()
            output=fn(raw)
            all_ms[j]=(clock()-t)/1e6
            sha.append(hashlib.sha256(output.encode()).digest())
            del output
        assert len(set(sha))==1
        if i:by.append(all_ms)
    print([round(median(v),2) for v in zip(*by)],flush=True)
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
from testence.metrics import load_run
from testence.export import LoadedRun
from testence.evidence.reconcile import _reconcile
from testence.report import html
from time import perf_counter_ns as clock
from collections import Counter
import hashlib,importlib
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
san=importlib.import_module("testence.evidence.sanitize")
old=prior("evidence/sanitize","2d066483bfaed84457ade357ed7236629e0ffdad")
base=z/'pytest-full365'
names=['test_export_and_report_redact_0','test_export_masks_email_next_t0',
 'test_export_applies_the_policy0/with-policy','test_export_applies_the_policy0/plain',
 'test_fragment_policy_is_reappl0']
legacy=[base/name/"runs/r-legacy" for name in names]
def snapshot(folder,mask,encode,shared=None):
    t0=clock()
    rows=load_run(folder) if shared is None else shared
    t1=clock()
    clean=mask(rows)
    t2=clock()
    doc=encode(clean)
    t3=clock()
    stamps=[(t1-t0)/1e6,(t2-t1)/1e6,(t3-t2)/1e6,(t3-t0)/1e6]
    raw=doc.encode("utf-8")
    sha=hashlib.sha256(raw).digest()
    size=len(raw)
    assert not any(c in doc for c in "<>&\u2028\u2029")
    assert json.loads(doc)==clean
    del raw,doc,rows
    attempts=Counter((e["status"],e.get("assurance")) for e in clean if e["kind"]=="test.end")
    damaged=sum(e["kind"]=="ledger.damage" for e in clean)
    exported=LoadedRun._from_reconciled(_reconcile(clean,copy_events=False)[0],folder)
    return stamps,size,sha,attempts,damaged,exported
before=prior("report/html","2ef1e5c201f5f3dc3346017e1e182a6ca8d2d82d")
variants=[(old.redact_events,before._script_json),(san.redact_events,before._script_json),(san.redact_events,html._script_json)]
assert dict(html._SCRIPT_ESCAPES)=={chr(k):v for k,v in before._SCRIPT_SAFE.items()}
assert all(not set(out).intersection(dict(html._SCRIPT_ESCAPES)) for _,out in html._SCRIPT_ESCAPES)
for family,paths in enumerate([legacy,*groups]):
    group=[[0.0]*4 for _ in variants]
    for i,folder in enumerate(paths):
        shared=load_run(folder) if family==0 else None
        ref=None
        order=[(i+j)%3 for j in (0,1,2)]
        if (i//3+family)%2:order.reverse()
        for a in order:
            stamp,size,sha,attempts,damaged,run=snapshot(folder,*variants[a],shared)
            group[a]=[x+y for x,y in zip(group[a],stamp,strict=True)]
            if ref is None:ref=(size,sha,attempts,damaged,run)
            assert ref==(size,sha,attempts,damaged,run)
            assert Counter((t.status,t.assurance) for t in run.tests)==attempts
            if family==0:
                assert damaged==len(run.integrity_errors)==1 and run.run_status=="incomplete"
                assert attempts=={("failed","inconclusive"):1}
                content=json.dumps(run.events)
                assert content.count("<redacted>")==1 and "legacy-clear-authtoken-77" not in content
                assert "legacy-field-83" not in content
                if folder==legacy[-1]:assert "view=compact" in content
            else:
                assert not damaged and not run.integrity_errors and run.run_status=="failed"
                assert attempts=={("passed","verified"):996 if family==1 else 20,("failed","violated"):4}
                assert len({t.proof_id for t in run.tests})==len(run.tests)
                if family==1:assert len({t.variant_id for t in run.tests})==1000
            del run
        print(folder.name,size,sha.hex()[:12],flush=True)
        del ref
    for j,line in enumerate(group):print(family,j,[round(v,2) for v in line],flush=True)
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
from testence.metrics import load_run
from testence.export import LoadedRun
from testence.evidence.reconcile import _reconcile
from testence.report import html
from time import perf_counter_ns as clock
from collections import Counter
import hashlib,importlib
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
san=importlib.import_module("testence.evidence.sanitize")
old=prior("evidence/sanitize","2d066483bfaed84457ade357ed7236629e0ffdad")
base=z/'pytest-full365'
names=['test_export_and_report_redact_0','test_export_masks_email_next_t0',
 'test_export_applies_the_policy0/with-policy','test_export_applies_the_policy0/plain',
 'test_fragment_policy_is_reappl0']
legacy=[base/name/"runs/r-legacy" for name in names]

from statistics import median
from time import thread_time_ns
before=prior("report/html","2ef1e5c201f5f3dc3346017e1e182a6ca8d2d82d")
for paths in groups:
    events=san.redact_events(load_run(paths[0]))
    raw=json.dumps(events,ensure_ascii=False)
    print(paths[0].name,len(raw),raw.isascii(),[raw.count(k) for k,v in html._SCRIPT_ESCAPES],flush=True)
    del raw
    both=[[],[]]
    for i in range(8):
        elapsed=[0.0,0.0]
        used=[0.0,0.0]
        digests=[]
        for j in (i%2,1-i%2):
            fn=(before._script_json,html._script_json)[j]
            t=thread_time_ns()
            t0=clock()
            output=fn(events)
            elapsed[j]=(clock()-t0)/1e6
            used[j]=(thread_time_ns()-t)/1e6
            digests.append(hashlib.sha256(output.encode()).digest())
            del output
        assert digests[0]==digests[1]
        if i>=2:
            both[0].append(elapsed)
            both[1].append(used)
    for name,pairs in zip(("wall","thread"),both):
        a,b=map(median,zip(*pairs))
        print(name,round(a,2),round(b,2),round(100*(1-b/a),2),sum(x>y for x,y in pairs),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_report_script_json.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/report/html.py","tests/test_report_script_json.py")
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
$lab="$z/s493-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_report_script_json.py tests/test_report.py tests/test_redaction_scalars.py tests/test_ledger_redaction.py tests/test_redaction_prefixes.py tests/test_evidence_leaks.py tests/test_evidence_filtering.py tests/test_wait_summary.py tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
