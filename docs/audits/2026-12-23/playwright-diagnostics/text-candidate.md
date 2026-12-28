# S8-475 · Avoid recompiling literal text for Playwright

27 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `fca5a45a28a1897908669211b390c552eb4f7b69`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the application, approved plan, CI configuration or release.

## Implementation and safety boundary

[Text assertions](../../../../src/testence/engine/playwright_cdp.py)
and [simultaneous checks](../../../../src/testence/engine/row.py) passed a
Python regex to Locator.filter. The installed binding uses the source
and flags for the browser. With a normal escaped string and no flags
besides Python's default Unicode flag, the suffix is empty.
`_impl/_locator.py` appends the same separator for a nested string
locator as it does for the internal text filter.
`_impl/_str_utils.py` applies additional quoting and escapes selector
chains. Recorded SHA-256 values for the installed Python binding:

* `_locator.py` — `ffac4718e1a33a29d1dad723016f8e8d697e558d1e1621481d697eb805357636`
* `_str_utils.py` — `0ff1b72ae6d0dfefc92939fca4cc0c2dcb7efe4fd8e520c72c630a6bd94b0fe3`

[The helper](../../../../src/testence/engine/playwright_wait.py) keeps
the anchored, whitespace-tolerant expression and Python literal escaping.
It appends the serialized content filter directly only for native
Playwright 1.62.0 locators and nonempty built-in strings without quotes,
backticks, slashes, greater-than signs, C0 controls, DEL, line separators
or surrogates. Leave other strings and versions, wrappers and substring
checks on Locator.filter. No text cache, recovery attempt or diagnostic
payload. The browser still checks uniqueness, visibility and rendered
text on live nodes. The [counted-list lab](../../../../bench/row_count_scan.py)
uses the same helper in both arms. The experimental counting engine is
still confined to the lab.

## Archived selector comparison

Used the installed Python locator factories on an inert page without a
driver or network. Reconstructed only archived addresses that round-trip
through Target.describe. All 4,898 exact text observations were eligible
for the comparison. The helper used the shortcut on 4,634 and delegated
264 to Playwright. Selector strings matched in every pass. For the 48
grouped text fields the timed projection ends at each visible field.
Separately verified all 12 complete group selectors (60 fields) against
the parent in CORE-463 s45 and s92. Also verified all 12 archived
`test_conflicting_targets_stop_*` failures from
`r-20261226-192432-415196` retained three unique-depth guards and the
same final selector for claim `state` and assertion `ready`.

Twelve warm readings per method and archive with alternating order.
Medians in milliseconds include construction of the underlying target
and the collection selector or grouped field. The regular expression
cache was not cleared. The large archives each repeat a single text.
Each NextDish archive has 144 distinct strings.

| Archive | Text observations | Parent ms | Candidate ms |
| --- | ---: | ---: | ---: |
| r-20261225-202752-a55b62 | 1,000 | 27.371 | 21.994 |
| r-20261225-202943-b3043e | 1,000 | 30.686 | 26.623 |
| s8295-chy-pairedcss | 483 | 18.132 | 14.556 |
| s8295-chz-pairedcss | 483 | 17.783 | 15.271 |
| s8295-chaa-pairedcss | 483 | 22.122 | 17.327 |
| s8295-chab-pairedcss | 483 | 17.934 | 14.311 |
| s8295-chac-pairedcss | 483 | 20.529 | 16.589 |
| s8295-chad-pairedcss | 483 | 16.924 | 15.045 |

Summed medians fell from 58.06 to 48.62 ms (16.26%) for the two large
archives and from 113.42 to 93.10 ms (17.92%) for NextDish. This saves
about 4.72 and 7.01 ms per 1,000 text checks respectively. This is
selector preparation cost only. Waits, transport and browser execution
are outside this measurement.

Ruff passed on 562 files. Mypy passed on 160 source files and the five
touched modules. AST counted [68 additional cases](../../../../tests/test_text_candidate.py).
No background pytest or Chromium on the primary laptop. No new UI run ID.
Latest NextDish archive still has CORE-455 s131, CORE-463 s45, CORE-458
s82 and CORE-464 s142 outstanding.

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
def original(loc,text):
    return loc.filter(has_text=re.compile(rf"^\s*{re.escape(text)}\s*$"))
def complete(filtering,cases):
    result=[]
    for target,text,grouped in cases:
        candidate=filtering(engine._locate(target),text)
        if grouped:
            query=visible_only(candidate.locator(rendered_text(text,True))).first
        else:
            query=text_collection(engine._scope,target,candidate,text,True)
        result.append(query._impl_obj._selector)
    return result

from testence.engine.playwright_wait import text_candidate, _driver_version, _TEXT_SELECTOR_META
import hashlib,subprocess
assert _driver_version=="1.62.0"
revision="fca5a45a28a1897908669211b390c552eb4f7b69"
for f,n in (("playwright_cdp",2),("row",1)):
    parent=subprocess.check_output(["git","show",revision+":src/testence/engine/"+f+".py"]).decode()
    assert parent.count(r're.compile(rf"^\s*{re.escape(text)}\s*$")')==n
for f in ("_str_utils","_locator"):
    path=Path(".venv/Lib/site-packages/playwright/_impl")/(f+".py")
    print(f,hashlib.sha256(path.read_bytes()).hexdigest())
def candidate(loc,text):
    return text_candidate(loc,text,exact=True)
for group in groups:
    total=collections.Counter()
    for path in group:
        cases=controls_from_archive(path)
        baseline=complete(original,cases)
        assert baseline==complete(candidate,cases)
        readings=[[],[]]
        for i in range(12):
            for j in (0,1) if i%2==0 else (1,0):
                method=(original,candidate)[j]
                t=perf_counter_ns()
                out=complete(method,cases)
                readings[j].append((perf_counter_ns()-t)/1e6)
                assert baseline==out
        a,b=[median(s) for s in readings]
        total.update(rows=len(cases),fast=sum(bool(t) and not _TEXT_SELECTOR_META.search(t) for _,t,_ in cases),
            grouped=sum(g for _,_,g in cases),before=a,after=b)
        print(path.name,len(cases),len({t for _,t,_ in cases}),round(a,3),round(b,3),round(100*(1-b/a),2),flush=True)
    print(total,"reduction",round(100*(1-total["after"]/total["before"]),2))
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
def original(loc,text):
    return loc.filter(has_text=re.compile(rf"^\s*{re.escape(text)}\s*$"))
def complete(filtering,cases):
    result=[]
    for target,text,grouped in cases:
        candidate=filtering(engine._locate(target),text)
        if grouped:
            query=visible_only(candidate.locator(rendered_text(text,True))).first
        else:
            query=text_collection(engine._scope,target,candidate,text,True)
        result.append(query._impl_obj._selector)
    return result

from testence.engine import row
from testence.engine.playwright_wait import text_candidate
from testence.together import bind
from testence.contracts import load_plan
from types import ModuleType
import subprocess
revision="fca5a45a28a1897908669211b390c552eb4f7b69"
before=ModuleType("testence.engine.previous_row")
before.__package__="testence.engine"
sys.modules[before.__name__]=before
exec(compile(subprocess.check_output(["git","show",revision+":src/testence/engine/row.py"]),"previous_row.py","exec"),vars(before))
stats=collections.Counter()
for path in groups[1]:
    rows=metrics.read_raw_run(path)
    start,=[e for e in rows if e["kind"]=="test.start" and e["case_id"]=="banquets.ru.core-463"]
    plan=load_plan(suite/start["plan"]["path"])
    assert start["plan_digest"]==plan.digest
    for step in ("s45","s92"):
        obs=[a for a in rows if a['kind']=='assertion' and a['proof_id']==start['proof_id'] and a.get('step')==step]
        name=obs[0]['expected']['together']
        targets={a['assertion_id']:address(a['expected']['target']) for a in obs}
        root,checks=bind(plan,name,targets)
        children={c.target:engine._locate(c.target) for c in checks}
        selectors=[mod.build_scan(engine._scope,engine._locate(root),children,checks)._impl_obj._selector for mod in (before,row)]
        assert selectors[0]==selectors[1]
        stats["groups"]+=1
        stats["fields"]+=len(checks)
paths=sorted((z/'pytest-full365').glob('test_conflicting_targets_stop_*/*/run.jsonl'))
assert len(paths)==12
for f in paths:
    events=metrics.read_raw_run(f.parent)
    obs,=[e for e in events if e['kind']=='assertion']
    exp=obs["expected"]
    assert exp.get("unique") is True and exp.get("exact") is True
    assert next(e for e in events if e['kind']=='step.end')["status"]=="fail"
    t=address(exp["target"])
    assert t.within.within is not None
    loc=engine._locate(t,unique_depth=0)
    text=exp["text"]
    def final(filtered):
        rendered=visible_only(filtered.locator(rendered_text(text,True)))
        return engine._scope.locator("testence_rendered=begin").or_(rendered)._impl_obj._selector
    a=final(original(loc,text))
    b=final(text_candidate(loc,text,exact=True))
    assert a==b and a.count("testence_rendered=d")==3
    stats["unique"]+=1
print(stats)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_text_candidate.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/playwright_wait.py","src/testence/engine/playwright_cdp.py","src/testence/engine/row.py","bench/row_count_scan.py","tests/test_text_candidate.py")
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

## Next proof on an authorized host

Check exact native selectors in the page and frame. Reject a longer
number, regex lookalikes, hidden replacement text and duplicates at each
depth. Confirm no replay on errors and no deadline changes. Run the
[counted-list controls](row-count-scan.md) and current-path pressure
and remount checks serially. Raw logs go under the fresh lab directory.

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
$lab="$z/s475-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_text_candidate.py tests/test_text_wait_budget.py tests/test_collection_text.py tests/test_unique_text.py tests/test_text_probes.py tests/test_rendered_fragments.py --testence-headless --basetemp="$lab/text" --tb=short *> "$lab/text.log"
    if($LASTEXITCODE){throw 'text selector parity'}
    $env:PYTHONPATH="$fw/src;$fw/bench"
    & $tv -B -m pytest -q bench/test_row_count_scan.py --testence-headless --basetemp="$lab/counted" --tb=short *> "$lab/counted.log"
    if($LASTEXITCODE){throw 'counted scan parity'}
    foreach($seed in 474,475,476){
        & $tv -B bench/row_count_scan.py --seed $seed --pairs 200 *> "$lab/pairs-$seed.log"
        if($LASTEXITCODE){throw 'live selector comparison'}
    }
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_row_cost.py tests/test_row_samples.py tests/test_ui_together.py tests/test_wait_outcomes.py tests/test_inspect_timing.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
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
