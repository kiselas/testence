# S8-477 · Build one Playwright locator for a fingerprint scan

27 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `892341676ffb30cfa10d1e2a914452f54f032b06`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the application, approved plan, claim IDs, assertion IDs,
CI settings or release.

## Which scopes remain expensive?

Aligned step-clock.json and step.end by sequence across the six
[NextDish archives](reader-clock.md) `s8295-ch{y,z,aa,ab,ac,ad}-pairedcss`.
All 414 successful scoped leaf clicks from the [prior
analysis](target-description.md) resolve through scoped_row in today's
code on an untraced main page. Their 3,383.202 ms of evaluate_all calls
were captured **before** the [container rewrite](row-ancestors.md).
No estimate of savings from replacing those calls follows from these
archives. Keep the existing scope restrictions.

## Change and compatibility

[The fingerprint scan](../../../../src/testence/engine/outcome_snapshot.py)
used a sample locator, first, a diagnostic child and or_.
In the installed Python binding at
`.venv/Lib/site-packages/playwright/_impl/_locator.py`, first appends
` >> nth=0`, a string child appends ` >> ` and its token, and or_
JSON-encodes the entire right arm after checking frame identity.
Build this same string once from Playwright's own selector. The
[page_selector guard](../../../../src/testence/engine/playwright_wait.py)
requires the native 1.62.0 binding and the exact main frame of the
owning Page. Other versions, wrapped objects, foreign frames and
non-plain selectors keep native composition. No retry on failure.

The query still samples the first matching node, including hidden
matches, or an empty result. The private token suppresses field text.
Each diagnostic still executes input_value with the same 500 ms timeout.
No new cache, page script, extra read or action change.

## Offline comparison

Use one candidate per successful targeted leaf step. Assume the
main page, no trace and a fresh separate fingerprint when eligible.
Fill, select and expect_value use private sampling. This projection
includes steps that could reuse same-observation inline samples.
The sample size cannot establish a live call count.

| Projected route | Public | Private |
| --- | ---: | ---: |
| Scale semantic | 2,000 | 0 |
| NextDish semantic | 3,516 | 1,092 |
| NextDish CSS | 2,526 | 414 |
| NextDish row | 414 | 1,794 |
| NextDish exact field | 0 | 276 |

Large archives `r-20261225-202752-a55b62` and `r-20261225-202943-b3043e`
each contain 1,000 cases across four workers. Of 5,992 targeted steps,
3,992 use other routes. NextDish covers 10,032 of 11,520 targeted steps.
In both groups compared every UTF-8 selector to the previous native
chain in order, preserving duplicates and asserting frame ownership.
Used real Python locator objects without a dispatcher or browser.
Medians include constructing the final locator from a prepared address
and extracting its bytes. Two warm pairs followed by 16 alternating pairs.

| Group | Selector bytes | Parent ms | Candidate ms | Faster pairs | ms saved per 1,000 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Scale | 228,000 | 26.638 | 13.494 | 16/16 | 6.57 |
| NextDish | 2,091,978 | 137.376 | 79.225 | 16/16 | 5.80 |

Isolated reductions of 49.34% and 42.33% only concern preparation.
Browser execution, transfer, parsing of replies and end-to-end time
remain unmeasured.

Ruff passed on 564 files. Mypy passed on 160 source files and two
changed modules after adding an explicit type assertion for the reply.
AST counted [31 new cases](../../../../tests/test_fingerprint_scan.py).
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
from testence.engine import outcome_snapshot as o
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


from playwright.sync_api import Locator
from testence.engine.playwright_wait import is_simple_css,is_scan_css
from statistics import median
from importlib.metadata import version
assert version("playwright")=="1.62.0"
page=engine._page
def prior(locator,token):
    return page.locator("testence_scan=sample").or_(locator.first.locator(token))
def current(locator,token):
    return o._fingerprint_scan(page,locator,token)
def selector(loc):
    assert loc._impl_obj._frame is frame
    return loc._impl_obj._selector.encode("utf-8")
def project(t,private):
    loc=engine._locate(t)
    if t.within is None and t.kind=="css":
        if is_simple_css(loc,t.value) or not is_scan_css(loc,t.value):return
        parts=o._LIST.fullmatch(t.value) if ":has(" in t.value else None
        if parts:
            row,marker,field=parts.groups()
            rows=o._rows(page,row,marker)
            loc=rows.locator(field).and_(page.locator(field)) if field else rows
        return "css",loc
    if (t.within or t.kind!="testid") and o.supports(t):return "semantic",loc
    if t.within:
        scoped=o.scoped_row(page,loc,t,engine._locate)
        if scoped is not None:return "row",scoped
        if private and o.private_field_scope(page,loc,t):return "field",loc
for group in groups:
    scans=[]
    routes=collections.Counter()
    clicks=collections.Counter()
    total=0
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
            t=address(s)
            assert t
            total+=1
            method=(e.get("operation") or {}).get("method")
            private=method in ("fill","expect_value","select")
            projected=project(t,private)
            if not projected:continue
            route,loc=projected
            routes[(route,private)]+=1
            if group is groups[1] and method=="click" and t.within:
                assert route=="row" and t.kind=="role"
                clicks["count"]+=1
                clicks["ms"]+=clocks[i][-1]["evaluate_all"][1]/1e6
            assert type(o.page_selector(page,loc)) is str
            scans.append((loc,"testence_scan=private" if private else "testence_scan=fingerprint"))
    print(total,len(scans),routes,clicks)
    samples=[[],[]]
    reference=None
    for i in range(-2,16):
        for v in (i%2,1-i%2):
            build=(prior,current)[v]
            start=perf_counter_ns()
            actual=[selector(build(loc,tok)) for loc,tok in scans]
            elapsed=perf_counter_ns()-start
            if reference is None:reference=actual
            assert actual==reference
            del actual
            if i>=0:samples[v].append(elapsed/1e6)
    a,b=map(median,samples)
    print(sum(map(len,reference)),a,b,100*(1-b/a),sum(x>y for x,y in zip(*samples)),1000*(a-b)/len(scans))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_fingerprint_scan.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/outcome_snapshot.py","tests/test_fingerprint_scan.py")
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
$lab="$z/s477-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_fingerprint_scan.py tests/test_nested_row_fingerprint.py tests/test_step_locator.py tests/test_enabled_wait_budget.py tests/test_state_probes.py tests/test_scoped_field_fingerprint.py tests/test_fingerprint_reuse.py tests/test_failure_diagnostics.py tests/test_ui_transitions.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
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
from testence.engine import outcome_snapshot as o,Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from tests.test_step_locator import actions
def prior(page,locator,token):
    return page.locator("testence_scan=sample").or_(locator.first.locator(token))
variants=(prior,o._fingerprint_scan)
for channel in ("chromium","chromium-headless-shell"):
    browser=PlaywrightCdpEngine(headed=False,debug_port=0,browser_channel=channel)
    try:
        browser.start()
        page=browser.native_page()
        target=Target("role","button",name="Save",within=Target("css",'section:has(.source span:text-is("Item 1"))'))
        times=[[],[]]
        for pair in range(13):
            for arm in ((0,1) if pair%2==0 else (1,0)):
                page.set_content("""<section class=panel><div class=source><span>Item 1</span></div><button id=b0>Save</button></section>
                <script>window.hits=0;document.onclick=e=>{
                  if(e.isTrusted && e.target.tagName==='BUTTON'){
                    e.target.outerHTML='<button id=b'+(++window.hits)+'>Save</button>'
                  }
                }</script>""")
                ex,events=actions(browser)
                with patch.object(o,"_fingerprint_scan",variants[arm]):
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
'@ | & $tv -B - $suite $z $p *> "$lab/scans.log"
if($LASTEXITCODE){throw 'live comparison'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
