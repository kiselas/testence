# S8-510 · Prepare the diagnostic query after a row action

28 December 2026 on Windows 11, CPython 3.13.11 and Playwright Python
1.62.0. Testence branch `codex/outcome-scopes`, parent
`493e2c1181775ec379b9c810458d446489ad7c36`. Archived synthetic NextDish
`135437be8b459b826ef19cc776fbc177b5686580`, one Chromium Headless Shell
worker. No application, approved plan, claim, CI or release change.

## Scope of the improvement

[Click clocks](click-stack.md) show 14.266 s of secondary commands over
3,708 click steps. Of these clicks, 414 were scoped role actions. The
[previous capture](row-ancestors.md) used evaluate_all for their 3.383 s
of reads, before the current row lookup existed. Neither figure estimates
the benefit of this change.

The [row builder](../../../../src/testence/engine/outcome_snapshot.py)
now checks the whole original selector, including its CSS owner, against
the child from Playwright. It no longer allocates a separate locator
just to check the owner prefix. It refuses to rebuild a locator from a
different page, even with identical text. A direct CSS row rewrite also
requires the actual locator to belong to the requested page and match the CSS.
The [frame guard](../../../../src/testence/engine/playwright_wait.py)
compares the implementation frame directly on the pinned sync binding.
An overridden main frame property keeps the public comparison.

In the installed Python binding, sync_api/_generated.py maps
Page.main_frame via from_impl. The implementation property in
_impl/_page.py returns the fixed main frame. In _impl/_locator.py,
and_ JSON-encodes the entire right operand. A Locator child uses
internal:chain with JSON encoding. A plain string child uses a literal
descendant. Preserve the native row order, including the final CSS
intersection for direct fields. Keep native composition for unrecognized
row operands. No browser call, actionability check, selector resolution,
diagnostic sample, timeout or privacy marker is removed. No DOM data is cached.

## Archived projection

Inputs were all 2,450 step ends per [serial archive](step-sources.md)
in `$suite/runs/s8295-ch{y,z,aa,ab,ac,ad}-pairedcss`. Reconstructed
addresses must round-trip through Target.describe. For each eligible
successful leaf, project one diagnostic query from a prepared original
locator. This includes possible candidates for which a snapshot or
existing fingerprint might avoid the separate query today. Count the
projection only. Scoped rows include 414 clicks, 966 fills and 828
selections. The direct group includes 3,018 clicks. Every field in the
direct CSS group is an expect_text step.

In a first draft the scoped median improved by only 0.79% with 8/16
pairs faster. After removing the wrapper conversion, a repeat still split
8/16. Removing the redundant owner locator gave the following two fresh
processes. The second reverses route and initial variant order. Each
uses two warm pairs and 16 measured alternating pairs. Each pair compares
all final selector bytes including duplicates, scan tokens and ordering,
and checks frame identity. Median elapsed ms for a whole group includes
UTF-8 extraction. No garbage collection settings were changed.

| Query group | Queries | Bytes | Parent → current ms | Faster pairs | Reversed parent → current ms | Faster pairs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Semantic, unscoped | 4,608 | 867,504 | 35.860 → 31.674 | 11/16 | 24.465 → 22.557 | 15/16 |
| Direct CSS with field | 168 | 39,192 | 5.460 → 4.736 | 12/16 | 5.900 → 4.289 | 15/16 |
| Scoped to row | 2,208 | 752,376 | 126.568 → 105.543 | 13/16 | 115.458 → 94.582 | 16/16 |

All 6,984 selectors matched in every pass. The scoped reduction was
9.45–9.52 ms per 1,000 projected queries. A 16.61–18.08% reduction
in Python preparation time has no measured translation to wall time.
Keep the [complete navigation, click and result](seek-pairs.md) as the
higher priority for live measurement.

## Checks and reproducibility

Ruff format and lint passed across 593 files. Mypy passed 162 source
files and the three changed Python files. Static expansion counted
[29 cases](../../../../tests/test_row_scan.py). No pytest, browser
benchmark or independent review in this series. The primary laptop is
reserved for coordination. No new run ID. Last input
`s8295-chad-pairedcss` has 20 verified cases and four violations,
CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142. The
[older full suite](reader-schedule.md) ran as `r-20261226-192432-415196`.
It predates these changes.

From D:/Projects/testence-s873, read only the archived ledger inputs.
The projection uses the Playwright Python factories with no dispatcher.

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
$code=@'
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
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
old=prior("engine/outcome_snapshot","493e2c1181775ec379b9c810458d446489ad7c36")
old.page_selector=prior("engine/playwright_wait","493e2c1181775ec379b9c810458d446489ad7c36").page_selector
def project(module,rec):
    target,native,route,private=rec
    if route=="direct":
        loc=native
    elif route=="row":
        loc=module.scoped_row(page,native,target,engine._locate)
        assert loc is not None
    else:
        parts=module._LIST.fullmatch(target.value)
        if module is o:assert module.page_selector(page,native)==target.value
        row,marker,field=parts.groups()
        if module is old:
            rows=module._rows(page,row,marker)
            loc=rows.locator(field).and_(page.locator(field)) if field else rows
        else:
            loc=module._rows(page,row,marker,child=field)
    token="testence_scan=private" if private else "testence_scan=fingerprint"
    scan=module._fingerprint_scan(page,loc,token)
    assert scan._impl_obj._frame is frame
    return scan._impl_obj._selector.encode("utf-8")
cases=collections.defaultdict(list)
for path in groups[1]:
    rows=metrics.read_raw_run(path)
    starts={(e["proof_id"],e["step"]):e for e in rows if e["kind"]=="step.start"}
    ends=[e for e in rows if e["kind"]=="step.end"]
    assert len(ends)==2450
    for e in ends:
        if e["status"]!="ok" or e.get("children"):continue
        t=address(starts[e["proof_id"],e["step"]].get("target"))
        if not t:continue
        method=(e.get("operation") or {}).get("method")
        loc=engine._locate(t)
        if t.within and old.scoped_row(page,loc,t,engine._locate) is not None:
            route="row"
        elif not t.within and t.kind=="css" and t.nth is None and is_scan_css(loc,t.value) and (parts:=old._LIST.fullmatch(t.value)):
            route="field" if parts[3] else "list"
        elif t.within is None and t.kind!="testid" and old.supports(t):
            route="direct"
        else:continue
        cases[route].append((t,loc,route,method in ("fill","expect_value","select"),method))
for route,records in sorted(cases.items()):
    requests=[r[:-1] for r in records]
    print(route,len(records),collections.Counter(r[-1] for r in records))
    samples=[[],[]]
    reference=None
    for i in range(-2,16):
        for v in (i%2,1-i%2):
            mod=(old,o)[v]
            start=perf_counter_ns()
            actual=[project(mod,r) for r in requests]
            elapsed=perf_counter_ns()-start
            if reference is None:reference=actual
            assert actual==reference
            del actual
            if i>=0:samples[v].append(elapsed/1e6)
    a,b=map(median,samples)
    print(sum(map(len,reference)),a,b,100*(1-b/a),sum(x>y for x,y in zip(*samples)),1000*(a-b)/len(records))
    print("order splits",[(median(samples[0][i::2]),median(samples[1][i::2])) for i in [0,1]])
'@
$code | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$code=$code.Replace("sorted(cases.items())","sorted(cases.items(), reverse=True)").Replace("for v in (i%2,1-i%2)","for v in (1-i%2,i%2)")
$code | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'reverse'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_row_scan.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/outcome_snapshot.py","src/testence/engine/playwright_wait.py","tests/test_row_scan.py")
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

## Next serial proof on the test host

Compare both browsers using the [replacement control](fingerprint-scan.md).
Require ten trusted clicks, ten bound checks and updated fingerprint IDs
after every replacement. Keep the negative controls for frame mismatch,
wrong owner, duplicate ordering, private text and shadow boundaries.
Inspect each channel's paired durations and tails in scans.log. A smaller
construction time alone does not establish a faster full action.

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
$lab="$z/s510-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_row_scan.py tests/test_settled_identity.py tests/test_fingerprint_scan.py tests/test_nested_row_fingerprint.py tests/test_step_locator.py tests/test_enabled_wait_budget.py tests/test_state_probes.py tests/test_scoped_field_fingerprint.py tests/test_fingerprint_reuse.py tests/test_failure_diagnostics.py tests/test_ui_transitions.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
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
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
old=prior("engine/outcome_snapshot","493e2c1181775ec379b9c810458d446489ad7c36")
old.page_selector=prior("engine/playwright_wait","493e2c1181775ec379b9c810458d446489ad7c36").page_selector
variants=(old,o)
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
                with patch("testence.engine.playwright_cdp.outcome_snapshot",variants[arm]):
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
