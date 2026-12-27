# S8-476 · Cost of describing the target of a successful step

27 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `a7a2d06c44ef04a289278ca4f96fcbb37ede4523`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No application, CI, approved plan, claim, assertion or release changes.

## Which part of the step matters?

Aligned all 2,450 step ends per [NextDish archive](reader-clock.md)
with the sequence in step-clock.json. Six one-worker Chromium Headless
Shell runs `s8295-ch{y,z,aa,ab,ac,ad}-pairedcss` had 11,520 successful
leaf steps with a target and 10,686 nonempty fingerprints. In the
3,708 clicks, step durations totalled 180,111.1 ms. The step clock
recorded 164,409.65 ms of click time. The [outer host
clock](click-stack.md) uses different boundaries. Each click had
one additional Playwright call and no call errors in this sample.

| Click address | Steps | Fingerprint present | Secondary calls ms |
| --- | ---: | ---: | ---: |
| Direct role | 3,012 | 2,490 | 10,063.94 |
| Scoped role | 414 | 414 | 3,383.20 |
| CSS | 276 | 270 | 805.53 |
| Label | 6 | 6 | 13.48 |

All 414 scoped calls used evaluate_all, averaging 8.17 ms.
A missing fingerprint alone cannot identify its cause. Keep the
fresh read and the distinction between absence and failure.
The other 1,435 ms includes scheduling and instrumentation. The
recorder does not isolate all writer work within click steps.
For comparison, 2,850 expect_text steps recorded 1,289.6 ms of
writer calls and 7,610.7 ms in input_value and evaluate combined.
The latter categories cannot establish the purpose of each call.
These historical clocks predate later reader and writer changes.
Next group scoped reads by eligibility under the current engine.

## Bounded Python change

[Target.describe](../../../../src/testence/engine/protocol.py)
now appends at most four optional fields directly to its string.
No extra list or cached target data. The same custom exactness and
parent methods run in the same order. No Playwright operations change.

Reconstructed one address per successful targeted leaf step from
step.start, preserving order and repeats. Default exactness used where
indistinguishable from an explicit setting. Matched parent and new
strings to every stored address, including nested scopes. Timed list
construction and formatting only. Two warm pairs followed by twenty
alternating pairs. The number of descriptions in actual runs is unknown.

| Sample | Steps | Distinct addresses | Parent median ms | New median ms | Faster pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Two 1,000-case archives, four workers each | 5,992 | 2 | 4.794 | 4.084 | 18/20 |
| Six NextDish archives | 11,520 | 232 | 18.039 | 15.958 | 17/20 |

Large run IDs `r-20261225-202752-a55b62` and `r-20261225-202943-b3043e`.
The isolated reduction of 14.81% and 11.54% corresponds to only
0.12 and 0.18 ms per thousand descriptions respectively. No measured
end-to-end improvement. Ruff passed for 563 files, mypy for 160
source files and both changed modules. AST counted [11 new
cases](../../../../tests/test_target_description.py). No pytest or
browser run on the primary laptop in the background. No new UI run ID.
Latest archive s8295-chad-pairedcss still has 20 verified cases and
four violations at CORE-455 s131, CORE-463 s45, CORE-458 s82 and
CORE-464 s142.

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
from testence import application,metrics
from testence.engine import Target
import ast,re
atom=r"""('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")"""
pattern=re.compile("(testid|role|label|text|placeholder|css)="+atom+"(?: name="+atom+r")?(?: nth=(-?\\d+))?( substring)?(?: within=\((.*)\))?")
def address(s):
    if not s or len(s)>1024:return None
    m=pattern.fullmatch(s)
    if not m:return None
    kind,value,name,nth,sub,scope=m.groups()
    parent=address(scope)
    if scope and not parent:return None
    t=Target(kind,ast.literal_eval(value),ast.literal_eval(name) if name else None,
             nth=int(nth) if nth else None,exact=not sub,within=parent)
    return t if t.describe()==s else None


for group in groups:
    counts=collections.Counter()
    calls=collections.defaultdict(collections.Counter)
    for path in group:
        rows=metrics.read_raw_run(path)
        starts={(e.get("proof_id"),e["step"]):e for e in rows if e["kind"]=="step.start"}
        ends=[e for e in rows if e["kind"]=="step.end"]
        if group is groups[1]:
            f,=z.glob(f"{path.name.split('-pairedcss')[0]}*/**/step-clock.json")
            clocks=json.loads(f.read_text())
            assert [r[0] for r in clocks]==[e["seq"] for e in ends] and len(ends)==2450
        for i,e in enumerate(ends):
            if e.get("status")!="ok" or e.get("children"):continue
            s=starts[e.get("proof_id"),e["step"]].get("target")
            if not s:continue
            counts["target"]+=1
            counts["fp"]+=bool(e.get("fingerprint"))
            counts["parsed"]+=address(s) is not None
            if group is groups[1]:
                method=(e.get("operation") or {}).get("method")
                row=calls[method]
                row["steps"]+=1
                row["duration_ms"]+=e["duration_ms"]
                for key,(n,elapsed,error) in clocks[i][-1].items():
                    row[key]+=elapsed/1e6
    print(counts)
    for k,row in calls.items():
        print(k,{a:round(b,2) for a,b in row.items() if b})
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
from testence import application,metrics
from testence.engine import Target
import ast,re
atom=r"""('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")"""
pattern=re.compile("(testid|role|label|text|placeholder|css)="+atom+"(?: name="+atom+r")?(?: nth=(-?\\d+))?( substring)?(?: within=\((.*)\))?")
def address(s):
    if not s or len(s)>1024:return None
    m=pattern.fullmatch(s)
    if not m:return None
    kind,value,name,nth,sub,scope=m.groups()
    parent=address(scope)
    if scope and not parent:return None
    t=Target(kind,ast.literal_eval(value),ast.literal_eval(name) if name else None,
             nth=int(nth) if nth else None,exact=not sub,within=parent)
    return t if t.describe()==s else None


for group in groups[1:]:
    counts=collections.Counter()
    calls=collections.defaultdict(collections.Counter)
    for path in group:
        rows=metrics.read_raw_run(path)
        starts={(e.get("proof_id"),e["step"]):e for e in rows if e["kind"]=="step.start"}
        ends=[e for e in rows if e["kind"]=="step.end"]
        if group is groups[1]:
            f,=z.glob(f"{path.name.split('-pairedcss')[0]}*/**/step-clock.json")
            clocks=json.loads(f.read_text())
            assert [r[0] for r in clocks]==[e["seq"] for e in ends] and len(ends)==2450
        for i,e in enumerate(ends):
            if e.get("status")!="ok" or e.get("children"):continue
            s=starts[e.get("proof_id"),e["step"]].get("target")
            if not s:continue
            counts["target"]+=1
            counts["fp"]+=bool(e.get("fingerprint"))
            counts["parsed"]+=address(s) is not None
            if (e.get("operation") or {}).get("method")!="click":continue
            t=address(s)
            row=calls[(t.kind,bool(t.within),bool(e.get("fingerprint")))]
            row["steps"]+=1
            row["duration_ms"]+=e["duration_ms"]
            for key,(n,elapsed,error) in clocks[i][-1].items():
                row[key]+=elapsed/1e6
                row["reads"]+=n if key!="click" else 0
                row["errors"]+=error
    for k,row in calls.items():
        print(k,{a:round(b,2) for a,b in row.items()})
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
from testence import application,metrics
from testence.engine import Target
import ast,re
atom=r"""('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")"""
pattern=re.compile("(testid|role|label|text|placeholder|css)="+atom+"(?: name="+atom+r")?(?: nth=(-?\\d+))?( substring)?(?: within=\((.*)\))?")
def address(s):
    if not s or len(s)>1024:return None
    m=pattern.fullmatch(s)
    if not m:return None
    kind,value,name,nth,sub,scope=m.groups()
    parent=address(scope)
    if scope and not parent:return None
    t=Target(kind,ast.literal_eval(value),ast.literal_eval(name) if name else None,
             nth=int(nth) if nth else None,exact=None if bool(sub)==(kind=='text') else not sub,within=parent)
    return t if t.describe()==s else None


import subprocess
from unittest.mock import patch
from statistics import median
from time import perf_counter_ns
rev='a7a2d06c44ef04a289278ca4f96fcbb37ede4523'
tree=ast.parse(subprocess.check_output(["git","show",rev+":src/testence/engine/protocol.py"]))
cls,=[n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="Target"]
fn,=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="describe"]
env={}
exec(compile(ast.Module(body=[fn],type_ignores=[]),rev,"exec"),env)
versions=[env["describe"],Target.describe]
for group in groups:
    targets=[]
    labels=[]
    for path in group:
        rows=metrics.read_raw_run(path)
        starts={(e.get("proof_id"),e["step"]):e for e in rows if e["kind"]=="step.start"}
        for e in rows:
            if e["kind"]!="step.end" or e.get("status")!="ok" or e.get("children"):continue
            s=starts[e.get("proof_id"),e["step"]].get("target")
            if not s:continue
            t=address(s)
            assert t is not None
            targets.append(t)
            labels.append(s)
    print(len(labels),len(set(labels)),collections.Counter((t.kind,bool(t.within)) for t in targets))
    samples=[[],[]]
    for i in range(-2,20):
        for v in (i%2,1-i%2):
            with patch.object(Target,"describe",versions[v]):
                start=perf_counter_ns()
                result=[t.describe() for t in targets]
                elapsed=perf_counter_ns()-start
            assert result==labels
            del result
            if i>=0:samples[v].append(elapsed/1e6)
    a,b=map(median,samples)
    print(a,b,100*(1-b/a),sum(x>y for x,y in zip(*samples)),1000*(a-b)/len(labels))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_target_description.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/protocol.py","tests/test_target_description.py")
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

## Next serial proof on an authorized lab host

Use matching paths and installed browsers. Compare trusted clicks,
replacement IDs, assertions and diagnostics before considering timing.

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
$lab="$z/s476-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_target_description.py tests/test_text_candidate.py tests/test_step_locator.py tests/test_enabled_wait_budget.py tests/test_state_probes.py tests/test_scoped_field_fingerprint.py tests/test_fingerprint_reuse.py tests/test_failure_diagnostics.py tests/test_ui_transitions.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'locator controls'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch
from testence.engine import Target
import ast,subprocess
rev='a7a2d06c44ef04a289278ca4f96fcbb37ede4523'
tree=ast.parse(subprocess.check_output(["git","show",rev+":src/testence/engine/protocol.py"]))
cls,=[n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="Target"]
fn,=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="describe"]
env={}
exec(compile(ast.Module(body=[fn],type_ignores=[]),rev,"exec"),env)
versions=[env["describe"],Target.describe]

from testence.engine.playwright_cdp import PlaywrightCdpEngine
from tests.test_step_locator import actions
for channel in ("chromium","chromium-headless-shell"):
    browser=PlaywrightCdpEngine(headed=False,debug_port=0,browser_channel=channel)
    try:
        browser.start()
        page=browser.native_page()
        target=Target("role","button",name="Save",within=Target("css","section.panel"))
        times=[[],[]]
        for pair in range(13):
            for arm in ((0,1) if pair%2==0 else (1,0)):
                page.set_content("""<section class=panel><button id=b0>Save</button></section>
                <script>window.hits=0;document.onclick=e=>{
                  if(e.isTrusted && e.target.tagName==='BUTTON'){
                    e.target.outerHTML='<button id=b'+(++window.hits)+'>Save</button>'
                  }
                }</script>""")
                ex,events=actions(browser)
                with patch.object(Target,"describe",versions[arm]):
                    start=perf_counter_ns()
                    for i in range(10):
                        ex.click(target)
                        ex.expect_enabled(target,assertion_id=f"a{i}",claim_id="result")
                    elapsed=(perf_counter_ns()-start)/1e6
                ends=[e for e in events if e["kind"]=="step.end"]
                checks=[e for e in events if e["kind"]=="assertion"]
                assert len(ends)==20 and all(e["status"]=="ok" for e in ends)
                assert [e["fingerprint"]["id"] for e in ends]==[f"b{i}" for i in range(1,11) for _ in range(2)]
                assert len(checks)==10 and all(e["outcome"]=="passed" for e in checks)
                assert page.evaluate("() => window.hits")==10
                if pair:times[arm].append(elapsed)
        print(channel,times,[median(a) for a in times],100*(1-sum(times[1])/sum(times[0])))
    finally:
        browser.stop()
'@ | & $tv -B - $suite $z $p *> "$lab/target.log"
if($LASTEXITCODE){throw 'live comparison'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
