# S8-478 · Prepare grouped checks and text collections in Python

27 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `74cb7ab84f84517b1a69cdf6eb016acc5053ceca`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the application, approved plan, claim IDs, assertion IDs,
CI settings or release.

## What changes

In the installed Python binding at
`.venv/Lib/site-packages/playwright/_impl/_locator.py`, or_ validates
the frame and JSON-encodes the entire right operand. Each intermediate
locator contains the previous prefix. On the audited native main
page, [scan_arms](../../../../src/testence/engine/playwright_wait.py)
checks ownership of each locator and joins the same encoded operands
once. A foreign or wrapped operand keeps native composition for the
whole group. Other versions, FrameLocator and missing visibility
filter support retain the original scan calls. No retry after dispatch.

* [Row checks](../../../../src/testence/engine/row.py) retain raw
  second matches before visibility, the special unfiltered document
  root for headings, ordered rendered text, button state and count.
* [Outcomes](../../../../src/testence/engine/outcome_snapshot.py)
  retain alternating duplicate and visible markers. Both wake and
  confirmation still use the same live arms.
* [Text collections](../../../../src/testence/engine/rendered_text.py)
  retain raw frame exclusions and nested JSON quoting. Candidates
  still reach native strictness before rendered-text filtering.

The selector scripts, browser read count, timeouts, deadline accounting,
poll cadence and diagnostics are unchanged. No DOM replies are cached.

## Offline evidence

Used the native Python binding without a dispatcher. Loaded the three
original function bodies from the parent revision. Reconstructed
addresses from the two 1,000-case archives `r-20261225-202752-a55b62`
and `r-20261225-202943-b3043e` and the [six NextDish archives](reader-clock.md)
`s8295-ch{y,z,aa,ab,ac,ad}-pairedcss`. Verified identical frame and
UTF-8 selector bytes in order, preserving repeated observations.

For CORE-463 s45 and s92, checked the plan digest, all five assertion
bindings and the failed expectations before building each group.
Each retained all 13 or_ operands and six explicit visibility filters.
For the outcome projection only, reused the five archived addresses
as choices, without attributing outcome waits to NextDish.

| Prepared query | Count | Bytes per pass | Parent ms | Candidate ms | Faster pairs | Locator objects per build |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Scale collection | 2,000 | 388,000 | 32.540 | 15.831 | 15/16 | 5 → 1 |
| NextDish collection | 2,850 | 1,070,736 | 49.956 | 22.314 | 16/16 | 5 → 1 |
| NextDish row | 12 | 25,764 | 2.396 | 1.507 | 15/16 | 53 → 11 |
| Projected five outcomes, arms only | 12 | 11,508 | 1.518 | 0.571 | 16/16 | 36 → 1 |

Medians of 16 alternating pairs after two warm pairs. Timing starts
with prepared input locators and ends at the resulting Python objects.
Counted internal Locator constructors in a separate process. Counts
exclude other allocations such as marker tuples. The two collection
groups saved 8.35 and 9.70 ms per thousand builds. Row preparation
saved 74 µs per group. It runs once before polling. The [2,403 archived
reads](row-cost.md) do not multiply that saving. No live speed claim.

Ruff passed on 565 files and mypy on 160 source files and the five
changed modules. AST counted [31 new cases](../../../../tests/test_scan_arms.py).
No background browser or pytest run on the primary laptop. No new UI ID.
Latest s8295-chad-pairedcss still has 20 verified cases and four
violations at CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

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
foreach($mode in "time","objects"){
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
from testence.evidence import read_serial_ledger
from testence.engine import Target, _step_locator
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from playwright.sync_api import Page
from playwright._impl._page import Page as Impl
from playwright._impl._frame import Frame
from types import SimpleNamespace
from time import perf_counter_ns
import ast, re
# Build lazy Python descriptions only, with no dispatcher or network.
frame=object.__new__(Frame)
frame._loop=frame._dispatcher_fiber=None
frame._connection=SimpleNamespace(_dispatcher_fiber=None)
scope=object.__new__(Impl)
scope._main_frame=frame
scope._loop=scope._dispatcher_fiber=None
engine=PlaywrightCdpEngine()
engine._scope=engine._page=Page(scope)
atom=r"""('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")"""
pattern=re.compile("(testid|role|text|placeholder|css)="+atom+"(?: name="+atom+r")?( substring)?(?: within=\((.*)\))?")
def address(s):
    if not s or len(s)>1024:return None
    m=pattern.fullmatch(s)
    if not m:return None
    kind,value,name,sub,scope=m.groups()
    parent=address(scope)
    if scope and not parent:return None
    t=Target(kind,ast.literal_eval(value),ast.literal_eval(name) if name else None,
             exact=not sub,within=parent)
    return t if t.describe()==s else None

from testence.engine.playwright_wait import visible_only
from testence.engine.rendered_text import rendered_text,text_collection
from playwright.sync_api import Locator
from statistics import median
import importlib.metadata
assert importlib.metadata.version("playwright")=="1.62.0"
def controls_from_archive(path):
    events=metrics.read_raw_run(path)
    cases=[]
    starts={(e.get('proof_id'),e['step']):e for e in events if e['kind']=='step.start'}
    for e in events:
        if e['kind']!='assertion' or e.get("oracle_kind")!='ui':continue
        exp=e["expected"]
        if "text" not in exp:continue
        assert exp["exact"] is True
        t=address(exp["target"])
        assert t is not None
        op=starts[e["proof_id"],e["step"]]["operation"]
        assert op["method"]==("expect_together" if exp.get("together") else "expect_text")
        cases.append((t,exp["text"],bool(exp.get("together"))))
    return cases
import subprocess, importlib
from testence.engine import row, outcome_snapshot, playwright_wait
from testence.contracts import load_plan
from testence.together import bind,expected_ui
scope=engine._page
rev="74cb7ab84f84517b1a69cdf6eb016acc5053ceca"
def parent(mod,name):
    module=importlib.import_module("testence.engine."+mod)
    env={**vars(module),"visible_only":visible_only}
    tree=ast.parse(subprocess.check_output(["git","show",rev+":src/testence/engine/"+mod+".py"]))
    node,=[f for f in tree.body if isinstance(f,ast.FunctionDef) and f.name==name]
    exec(compile(ast.Module(body=[node],type_ignores=[]),rev,"exec"),env)
    return env[name]
def compare(label,functions,cases):
    samples=[[],[]]
    reference=None
    for i in range(-2,16):
        for v in (i%2,1-i%2):
            fn=functions[v]
            t=perf_counter_ns()
            result=[fn(*args)._impl_obj for args in cases]
            elapsed=perf_counter_ns()-t
            assert all(x._frame is frame for x in result)
            encoded=[x._selector.encode() for x in result]
            if reference is None:reference=encoded
            assert encoded==reference
            del result
            if i>=0:samples[v].append(elapsed/1e6)
    a,b=map(median,samples)
    print(label,len(cases),sum(map(len,reference)),a,b,100*(1-b/a),sum(x>y for x,y in zip(*samples)),1000*(a-b)/len(cases),flush=True)
    return reference
if sys.argv[4]=="objects":
    from playwright._impl._locator import Locator as Internal
    from unittest.mock import patch
    def compare(label,functions,cases):
        objects=[]
        reference=None
        for fn in functions:
            count=0
            original=Internal.__init__
            def observe(self,*args,**kwargs):
                nonlocal count
                count+=1
                original(self,*args,**kwargs)
            with patch.object(Internal,"__init__",observe):
                encoded=[fn(*args)._impl_obj._selector.encode() for args in cases]
            if reference is None:reference=encoded
            assert encoded==reference and count%len(cases)==0
            objects.append(count//len(cases))
        print(label,len(cases),objects)
        return reference
assert playwright_wait._driver_version=="1.62.0" and playwright_wait._VISIBLE_FILTER
prior_text=parent("rendered_text","text_collection")
for group in groups:
    cases=[]
    for path in group:
        for t,text,grouped in controls_from_archive(path):
            if grouped:continue
            candidate=playwright_wait.text_candidate(engine._locate(t),text,exact=True)
            cases.append((scope,t,candidate,text,True))
    compare("text",(prior_text,text_collection),cases)
rows_to_build=[]
for path in groups[1]:
    rows=metrics.read_raw_run(path)
    f,=z.glob(f"{path.name.split('-pairedcss')[0]}*/**/step-clock.json")
    clocks=json.loads(f.read_text())
    ends=[e for e in rows if e["kind"]=="step.end"]
    assert [r[0] for r in clocks]==[e["seq"] for e in ends] and len(ends)==2450
    start,=[e for e in rows if e["kind"]=="test.start" and e["case_id"]=="banquets.ru.core-463"]
    plan=load_plan(suite/start["plan"]["path"])
    assert start["plan_digest"]==plan.digest
    for e,(_,ns,own,ops) in zip(ends,clocks,strict=True):
        if e.get('proof_id')!=start["proof_id"] or e["step"] not in ('s45','s92'):continue
        obs=[a for a in rows if a['kind']=='assertion' and a['proof_id']==e['proof_id'] and a.get('step')==e['step']]
        name=obs[0]['expected']['together']
        targets={a['assertion_id']:Target('css',ast.literal_eval(a["expected"]["target"].removeprefix('css='))) for a in obs}
        root,checks=bind(plan,name,targets)
        assert len(checks)==5 and root==Target("css","html")
        for a,c in zip(obs,checks,strict=True):
            assert c.assertion_id==a['assertion_id'] and a["outcome"]=="failed"
            assert expected_ui(name,c.method,c.target.describe(),c.expected)==a["expected"]
        locators={c.target:scope.locator(c.target.value) for c in checks}
        rows_to_build.append((scope,scope.locator(root.value),locators,checks))
assert len(rows_to_build)==12
data=compare("rows",(parent("row","build_scan"),row.build_scan),rows_to_build)
assert all(s.count(b" >> internal:or=")==13 and s.count(b"visible=true")==6 for s in data)
# Only a selector projection: reuse the same five archived child addresses as arms.
arms=[(page,list(children.values())) for page,_,children,_ in rows_to_build]
compare("ordered arms",(parent("outcome_snapshot","_arms"),outcome_snapshot._arms),arms)
'@ | & $tv -B - $suite $z $p $mode
if($LASTEXITCODE){throw 'archive'}
}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_scan_arms.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/row.py","src/testence/engine/outcome_snapshot.py","src/testence/engine/playwright_wait.py","src/testence/engine/rendered_text.py","tests/test_scan_arms.py")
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

Use matching paths and installed browsers. Verify strictness, hidden
duplicates, frame changes, conflicting outcomes and live remounts.
The counted-row comparison exercises a separate lab prototype.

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
$lab="$z/s478-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src;$fw/bench"
    & $tv -B -m pytest -q bench/test_row_count_scan.py --testence-headless --basetemp="$lab/counted" --tb=short *> "$lab/counted.log"
    if($LASTEXITCODE){throw 'counted scan parity'}
    foreach($seed in 474,475,476){
        & $tv -B bench/row_count_scan.py --seed $seed --pairs 200 *> "$lab/pairs-$seed.log"
        if($LASTEXITCODE){throw 'live selector comparison'}
    }
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_scan_arms.py tests/test_collection_text.py tests/test_text_candidate.py tests/test_outcome_snapshot.py tests/test_playwright_wait.py tests/test_row_cost.py tests/test_row_samples.py tests/test_ui_together.py tests/test_wait_outcomes.py tests/test_inspect_timing.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'row controls'}
    $t='docs/audits/2026-12-23/together'
    & $tv -B "$t/pressure.py" *> "$lab/pressure.log"
    if($LASTEXITCODE){throw 'duplicate and permanent mismatch'}
    foreach($seed in 225,226,227){
        & $tv -B "$t/remount.py" --burst --seed $seed *> "$lab/remount-$seed.log"
        if($LASTEXITCODE){throw 'remount'}
    }
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
