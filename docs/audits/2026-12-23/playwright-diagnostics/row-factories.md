# S8-520 · Fold intermediate CSS locators in diagnostic row queries

28 December 2026 on Windows 11, CPython 3.13.11 and Playwright 1.62.0.
Testence `codex/outcome-scopes`, parent
`107a6852072e6828407e6b1851b41d5634304be6`. Pinned synthetic NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. No application, UI plan,
claim, assertion, CI, timeout, installed driver or release changes.

## After the initial button

For each of the [six serial captures](step-sources.md), validate ordered
outcomes and command costs. Use the same [entry boundary](path-gaps.md)
per proof. Keep successful leaves ending after that button. Counts span
the six runs and include repeated positions. Durations in ms include
application work.

| Steps | Count | Exclusive time | Selected native operation | Calls | Native time |
|---|---:|---:|---|---:|---:|
| Click | 3,420 | 132,313.741 | click | 3,420 | 117,491.923 |
| Text | 2,850 | 65,858.759 | input_value | 2,244 | 6,337.481 |
| Fill | 1,698 | 17,615.315 | input_value | 1,560 | 4,797.993 |
| Select | 1,122 | 11,177.443 | input_value | 984 | 3,545.202 |
| CSS visible, CORE-443 s48 and s52 | 12 | 109,936.515 | wait_for | 150 | 109,731.611 |
| Other CSS visible | 198 | 6,180.602 | wait_for | 198 | 5,376.236 |

Keep [both participant transitions](presence.md). The installed
coreBundle.js at lines 23446–23459 trims backoff entries above one
fifth of a nonzero budget. A 100 ms probe leaves 20 ms between polls.
Shortening the budget below 100 ms can remove the pause altogether.
The archived call counts cannot establish how much time a shorter
schedule could save. Keep polling unchanged.

Click steps also contain 3,000 input_value calls (10,016.851 ms)
and 414 evaluate_all calls (3,383.202 ms). Those clocks predate
[the newer row lookup](row-scan.md). A diagnostic can obtain a fresh
snapshot from a detached input via input_value. These durations are
not an estimate of Python preparation or removable work.

## Change and scope

The [row builder](../../../../src/testence/engine/outcome_snapshot.py)
used to construct the marker and row separately to recover their CSS,
and a third intermediate locator for a CSS child. They are literal
fragments of the checked original selector. The 1.62.0 sync Page,
implementation Page and Frame forward a bare CSS string unchanged.
The [binding guard](../../../../src/testence/engine/playwright_wait.py)
checks those three types and methods and rejects instance overrides.
Missing internals, other versions and wrapped methods retain native
composition. The final selector still uses Playwright. Locator children
must belong to the same frame. CSS children keep descendant matching
followed by intersection. The original owner, matching mode, row order
and private token are unchanged. There is no DOM or cross-step cache.

Use the default JSON ASCII string encoder directly for string operands,
including the complete fingerprint arm. Installed _impl/_locator.py
lines 252, 392 and 400 use json.dumps with default escaping.
The [controls](../../../../tests/test_row_builders.py) cover escaping,
wrapped factories, frame identity, reassigning the row marker and
private text. Unsupported factories still compose through native calls.
The version-specific shortcut relies on the audited implementation.
An in-place rewrite of a method body that preserves its identity would
not be detected by the guard.

## Projection on archived targets

Reuse the [prior address reconstruction](row-scan.md) across the entire
module, including actions before the initial button. Every address
round-trips through Target.describe. For each eligible leaf, prepare
one diagnostic selector from its native locator. Actual replay may
already hold a snapshot. No browser, dispatcher, original page data,
fixture setup or new test input is used. Compare the parent and current
Python builders in two fresh processes. Reverse group and variant order
for the second. Two warm pairs followed by 24 alternating pairs per
group. Compare every UTF-8 selector and frame, including private fields.
Each process matched 6,984 selectors on every pass.

| Projection | Count | Bytes | Parent → current median ms | Faster pairs | Reverse order ms | Faster pairs |
|---|---:|---:|---:|---:|---:|---:|
| Direct semantic | 4,608 | 867,504 | 22.297 → 19.548 | 20/24 | 30.897 → 29.402 | 12/24 |
| CSS field | 168 | 39,192 | 3.018 → 1.902 | 24/24 | 4.372 → 2.765 | 23/24 |
| Scoped row | 2,208 | 752,376 | 90.456 → 74.884 | 22/24 | 85.811 → 80.476 | 15/24 |

The 966 fills, 828 selections and 414 clicks within rows show a
17.21% and 6.22% reduction, 7.05 and 2.42 ms per thousand projected
queries. The small CSS field group improved by 36.96% and 36.75%.
The direct group is noisy, including a split of 12/24 and one order
with 29.251 → 29.322 ms. Do not extrapolate to a suite of 1,000 tests.
A preliminary 16-pair draft used a narrower factory check. A second
draft with the stronger guard and default json.dumps saved 7.05% and
8.49% on rows. Only the table represents the final combined change.

## Verification

The post-entry tally took 3.78 s in a separate process. Ruff passed
format and lint on 603 files. Mypy passed on 163 source files and
separately on all three changed Python files after narrowing the
factory access. Static enumeration counted 31 new controls. No
pytest, live browser or independent review in this series due to
background device limits and the full delegation queue. No new run
ID. Last input `s8295-chad-pairedcss` has 20 verified cases and four
violations, CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

### Repeat archive inventory, projection and static checks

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
$file='.venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js'
(Get-FileHash $file).Hash
Get-Content $file|Select-Object -Skip 23445 -First 38
Get-Content .venv/Lib/site-packages/playwright/sync_api/_generated.py |Select-Object -Skip 11345 -First 18
Get-Content .venv/Lib/site-packages/playwright/_impl/_page.py|Select-Object -Skip 929 -First 20
Get-Content .venv/Lib/site-packages/playwright/_impl/_frame.py|Select-Object -Skip 649 -First 17
rg -n 'internal:(and|or|chain)' .venv/Lib/site-packages/playwright/_impl/_locator.py
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from step_sources import read_capture,signature,CAPTURES
from dashboard_report import targets
from transition_report import steps
from step_clock_check import validate
from collections import Counter
import statistics
def inputs():
    sig=None
    for tag in CAPTURES:
        name,events,clocks,fp,scan=read_capture(suite,z,tag)
        key=signature(name,events)
        if sig is None:sig=key
        assert sig==key
        cut={events[seq-1]['proof_id']:seq+2 for seq in steps(events,targets(events,name))}
        starts={(r['proof_id'],r['step']):r for r in events if r['kind']=='step.start'}
        for e,own,cmd,rest,_ in validate(events,clocks):
            if e['seq']<=cut[e['proof_id']]:continue
            s=starts[e["proof_id"],e["step"]]
            method=(s.get("operation") or {}).get("method") or ("wrapper" if e["children"] else "untyped")
            yield tag,s,e,method,own,cmd,rest
groups=collections.defaultdict(list)
for tag,s,e,method,own,cmd,rest in inputs():
    if e["status"]!="ok" or e["children"]:continue
    tgt=s.get("target") or ""
    if method=="expect_visible" and tgt.startswith("css="):
        group="participants" if s["case_id"].endswith("-443") and s["step"] in ("s48","s52") else "other CSS"
    elif method in ("click","fill","select","expect_text"):
        group=method
    else:continue
    groups[group].append((own,cmd))
for key,rows in sorted(groups.items()):
    print(key,len(rows),round(sum(total for total,_ in rows)/1e6,3))
    for op in ("input_value","evaluate_all","wait_for","click"):
        selected=[c[op] for _,c in rows if op in c]
        if selected:print(" ",op, sum(n for n,_,_ in selected), round(sum(t for _,t,_ in selected)/1e6,3))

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
assert o.plain_page_locators(page)
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
old=prior("engine/outcome_snapshot","107a6852072e6828407e6b1851b41d5634304be6")
old.page_selector=prior("engine/playwright_wait","107a6852072e6828407e6b1851b41d5634304be6").page_selector
def project(module,rec):
    target,native,route,private=rec
    if route=="direct":
        loc=native
    elif route=="row":
        loc=module.scoped_row(page,native,target,engine._locate)
        assert loc is not None
    else:
        parts=module._LIST.fullmatch(target.value)
        assert module.page_selector(page,native)==target.value
        row,marker,field=parts.groups()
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
    for i in range(-2,24):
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
node=ast.parse(Path("tests/test_row_builders.py").read_text(encoding="utf-8"))
sets={s.targets[0].id:s.value.elts for s in node.body if isinstance(s,ast.Assign) and isinstance(s.value,(ast.List,ast.Tuple))}
print(sum(math.prod(len(sets[d.args[1].id] if isinstance(d.args[1],ast.Name) else d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/outcome_snapshot.py","src/testence/engine/playwright_wait.py","tests/test_row_builders.py")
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
$env:MYPYPATH="$fw/src"
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs --explicit-package-bases @files
if($LASTEXITCODE){throw 'mypy changed'}
```

### Next proof on an authorized interactive host

Run sequentially from the worktree root. Keep the first failure and
logs in `outputs/s8155-20261221/s520-<id>`. Verify replacement and
trusted input counts on both Chromium channels. Require current
fingerprints after each action and complete independent results.
Then separate pointer readiness from input on repeated post-entry
buttons before considering any change to the driver schedule.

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
$lab="$z/s520-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_row_builders.py tests/test_row_scan.py tests/test_settled_identity.py tests/test_fingerprint_scan.py tests/test_nested_row_fingerprint.py tests/test_step_locator.py tests/test_enabled_wait_budget.py tests/test_state_probes.py tests/test_scoped_field_fingerprint.py tests/test_fingerprint_reuse.py tests/test_failure_diagnostics.py tests/test_ui_transitions.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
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
old=prior("engine/outcome_snapshot","107a6852072e6828407e6b1851b41d5634304be6")
old.page_selector=prior("engine/playwright_wait","107a6852072e6828407e6b1851b41d5634304be6").page_selector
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
