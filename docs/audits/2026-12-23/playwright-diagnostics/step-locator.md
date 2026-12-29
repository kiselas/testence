# S8-465 · Reuse the Playwright locator within one DSL step

Parent `5709ea6fa184ee581f9c78b91b6931d5aa7d658d`. Branch
`codex/outcome-scopes`, 27 December 2026. Windows 11, Python 3.13.11,
Playwright Python 1.62.0. Archived synthetic NextDish revision
`135437be8b459b826ef19cc776fbc177b5686580`. No application, plan, CI,
or release change.

## Scope

[State probes](state-probes.md) show that the archived menu checks
spent 22.39% of their time in explicit pauses. Their generic transport
bucket cannot establish when it would be safe or useful to poll again.
Keep the polling schedule. Instead address repeated Python selector
construction across an action, its checks and green diagnostic.

[The prior study](selector-cost.md) found little reuse between different
steps inside table rows. Within one step, a single Target often reaches
both the action and diagnostic. A bound button can also use it for the
initial visibility wait, state read and final visibility check. All
browser requests still run. In the installed Python binding,
`.venv/Lib/site-packages/playwright/_impl/_locator.py`, the constructor
stores a frame and selector. The element is resolved when a method runs.

* [DSL scope](../../../../src/testence/dsl/steps.py) opens after step.start.
  Nested steps have their own context. Drop references on exit, including
  failure, soft failure, interruption and exceptions in diagnostics.
  Clear the slot itself because a callback can copy its context.
  Keep diagnostics outside the secondary wait capture.
* [Eligibility](../../../../src/testence/engine/_step_locator.py) requires a
  built-in immutable address. A test ID anywhere in the chain can use a
  changing selector attribute. Exclude these and explicit positions.
* [Engine](../../../../src/testence/engine/playwright_cdp.py) requires the
  same target object, engine and main page. Bypass traces, frames and
  unique-depth scans. Flush deferred rendering before lookup. Build the
  replacement before associating it with a new page. No handle, state,
  visibility result, fingerprint or input is stored for reuse.

## Archive evidence

Read `$suite/runs/s8295-ch{y,z,aa,ab,ac,ad}-pairedcss/run.jsonl`.
Last run `s8295-chad-pairedcss`. Existing violations remain CORE-455
s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142. No fresh run ID.

Reconstructed only addresses round-tripping through Target.describe.
Used Playwright's own Python factories with no transport. For each of
six module archives the projection contains 1,232 successful steps,
414 scoped. It requests two locators per click, fill, select, visibility
or unbound enabled check, four per bound state check. Assumes the same
page and target in each step, no trace, every-green diagnostics.
Counts describe the projection, not measured browser calls. Exact
Playwright selector strings agreed on all 15,144 requests per pass.
Distinct returned locators per module fell from 2,524 to 1,232.
Intermediate parent objects are excluded.

The first exploratory projection exposed a slow second archive twice.
Logged Python garbage collection in fresh processes and reversed which
arm ran first for each archive. The generation-two collection in z moved
from reuse (50.449 ms) to rebuilding (45.660 ms). No collections were
forced, disabled or subtracted. These timings include building the
comparison output. Both arms use the current code, with or without a
step slot. This does not measure overhead against the parent on paths
that have no repeat.

| Six archives per pass | Rebuild ms | Reuse ms | Faster pairs |
|---|---:|---:|---:|
| Uninstrumented | 162.817 | 158.167 | 5/6 |
| GC callback, rebuild first in y | 137.895 | 151.807 | 5/6 |
| GC callback, reuse first in y | 177.158 | 107.822 | 4/6 |
| Both GC orders | 315.053 | 259.629 | 9/12 |

The two instrumented orders together took 17.59% less in this small
projection. The uninstrumented difference was 2.86%. High variance,
only a few milliseconds per module and no end-to-end speed claim.
Next inspect allocation and collection timing against live driver and
test boundaries before considering any lifecycle changes.

Ruff checked 551 files, mypy 160 source files and four touched modules.
Corrected a writer double and optional context narrowing in tests.
[26 controls](../../../../tests/test_step_locator.py) by AST, including
replacement, ambiguity and a hidden control. No background pytest,
browser run or synthetic fault execution on this laptop.

## Read-only projection and static checks

Run from D:/Projects/testence-s873. The uninstrumented pass does not
observe GC. Zeros in those collector columns mean unmeasured.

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
$files=@("src/testence/engine/_step_locator.py","src/testence/dsl/steps.py","src/testence/engine/playwright_cdp.py","tests/test_step_locator.py")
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
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
for f in ["src/testence/engine/_step_locator.py","src/testence/dsl/steps.py","src/testence/engine/playwright_cdp.py","tests/test_step_locator.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$code=@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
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
pattern=re.compile("(role|label|text|placeholder|css)="+atom+"(?: name="+atom+r")?( substring)?(?: within=\((.*)\))?")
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
import gc
watch=sys.argv[4]=='gc'
def collection(phase, info):
    if phase=="start":
        marks.append([info["generation"],perf_counter_ns()])
    else:
        marks[-1][1]=round((perf_counter_ns()-marks[-1][1])/1e6,3)
def project(rows,reuse):
    global marks
    marks=[]
    if watch:gc.callbacks.append(collection)
    output=[]
    begin=perf_counter_ns()
    for target,n in rows:
        if reuse:
            assert _step_locator.reusable(target)
            slot=_step_locator.StepLocator(engine,target)
            token=_step_locator.active.set(slot)
        try:
            built=[engine._locate(target) for _ in range(n)]
        finally:
            if reuse:
                slot.clear()
                _step_locator.active.reset(token)
        output.append((tuple(loc._impl_obj._selector for loc in built),len({id(v) for v in built})))
    elapsed=round((perf_counter_ns()-begin)/1e6,3)
    if watch:gc.callbacks.remove(collection)
    return output,(elapsed,[(g,sum(c[0]==g for c in marks),round(sum(c[1] for c in marks if c[0]==g),3)) for g in range(3)])
for i,tag in enumerate(ARCHIVES):
    events=list(read_serial_ledger(suite/"runs"/tag))
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    rows=[]
    for e in events:
        if e["kind"]!="step.end" or e["status"]!="ok" or e.get("fingerprint_kept"):continue
        start=starts[e["proof_id"],e["step"]]
        method=(e.get("operation") or {}).get("method")
        t=address(start.get("target"))
        if not t:continue
        if method in ("expect_enabled","expect_disabled"):n=4
        elif method in ("click","fill","select","expect_visible") or (
            method is None and start["intent"]=="expect "+t.describe()+" enabled"):n=2
        else:continue
        rows.append((t,n))
    first,second=(i%2==1,i%2==0)
    results={flag:project(rows,flag) for flag in (first,second)}
    (a,x),(b,y)=results[False],results[True]
    assert all(v[0]==w[0] for v,w in zip(a,b,strict=True))
    print(tag,len(rows),sum(int(t.within is not None) for t,_ in rows),
          sum(v[1] for v in a),sum(v[1] for v in b),x,y)
'@
foreach($mode in "ordinary","gc"){
    $code | & $tv -B - $suite $z $p $mode
    if($LASTEXITCODE){throw "archive $mode"}
}
$code=$code.Replace('first,second=(i%2==1,i%2==0)','first,second=(i%2==0,i%2==1)')
$code | & $tv -B - $suite $z $p gc
if($LASTEXITCODE){throw 'reverse order'}
```

## Next proof on an authorized host

The paired live comparison disables reuse through the eligibility check
in the control arm. Preserve ten trusted inputs, replacement IDs,
fresh diagnostics, strictness and ten bound assertions for each side.
Use both channels. Check full-suite overhead against the parent in
addition to the isolated comparison. Reject a missed failure, stale
fingerprint, leaked page or new cross-step observation. Compare module
and transition p95 under the [field gates](button-clock.md).
Logs stay under the unique lab path printed below.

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
$lab="$z/s465-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_step_locator.py tests/test_enabled_wait_budget.py tests/test_state_probes.py tests/test_scoped_field_fingerprint.py tests/test_fingerprint_reuse.py tests/test_failure_diagnostics.py tests/test_ui_transitions.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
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
from testence.engine import _step_locator,Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from tests.test_step_locator import actions
allow=_step_locator.reusable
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
                with patch.object(_step_locator,"reusable",allow if arm else lambda target:False):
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
'@ | & $tv -B - $suite $z $p *> "$lab/locators.log"
if($LASTEXITCODE){throw 'live comparison'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
