# S8-461 · Private fingerprints inside a CSS scope

Parent `f787afeedc9f742ab9f931bd716b5ea358698852`, branch
`codex/outcome-scopes`, 27 December 2026. Windows 11, CPython 3.13.11,
Node 22.22.0, Playwright 1.62.0, archived NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. No NextDish, CI, timeout
policy for actions or release changes.

## Observation and decision

Joined all 2,450 step ends per run with [step clocks](step-clock.md)
and matched starts by proof and step. Six saved synthetic runs
`s8295-ch{y,z,aa,ab,ac,ad}-pairedcss`. Exactly 23 title fills and
23 template choices per run had the scope `form.banquet-panel`, one evaluate_all each, no transport
errors and empty recorded text. Each group has 138 observations.

| Operation | Step self ms | evaluate_all ms | Read median ms | Read p95 ms |
|---|---:|---:|---:|---:|
| Fill by label | 1,349.400 | 502.824 | 3.738 | 4.609 |
| Select by label on named combobox | 1,166.807 | 499.777 | 3.497 | 5.021 |

1,002.601 ms is the total cost of the old reads, not a saving.
As in [private fingerprints](private-fingerprints.md), the archived
description cannot establish the exact live locator or frame.

Locally installed coreBundle.js SHA-256
`3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66`.
Lines 20394 and 23252 show evalOnSelectorAll materializing a main-world
array handle and evaluating an expression on it. At 23632 inputValue
uses the selector callback. Reuse the [detached input](post-action.md)
for this diagnostic. This avoids the separate main-world evaluation
on the selected array. Both paths make one Python call to the driver.
There is no claim about the exact number of CDP exchanges.

The [eligibility check](../../../../src/testence/engine/outcome_snapshot.py)
requires a native locator on the same main frame in 1.62.0, one simple
CSS scope, exact label or named textbox or combobox and no positions.
Compare the original selector with the driver's own escaped field
selector inside the declared scope. Use the original locator on success.
[The engine](../../../../src/testence/engine/playwright_cdp.py) only
takes this path for private diagnostics outside tracing. Keep the
existing [row optimization](nested-fingerprint.md). Never read or
return option text or initial textarea text as the fingerprint text.
The selector still has to resolve the accessible name. The diagnostic
has a 500 ms limit and no fallback after dispatch. A navigation or
replacement can change what a fresh diagnostic sees. Neither path
proves which node handled the action. Keep strict actions and separate
assertions on their visible results.

## Verification

Ruff checked 548 files. Mypy checked 159 and the three touched files.
Python 3.10 syntax and Node parsing passed. 17 [controls](../../../../tests/test_scoped_field_fingerprint.py)
by static count. Last archive s8295-chad-pairedcss retains the existing
first failures CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.
No new pytest, browser run, failure trace or measured speedup.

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

$files=@("src/testence/engine/outcome_snapshot.py","src/testence/engine/playwright_cdp.py","tests/test_scoped_field_fingerprint.py")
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
for f in ["src/testence/engine/outcome_snapshot.py","src/testence/engine/playwright_cdp.py","tests/test_scoped_field_fingerprint.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
import ast,pathlib
tree=ast.parse(pathlib.Path("tests/test_scoped_field_fingerprint.py").read_text(encoding="utf-8"))
for e in ast.walk(tree):
    if isinstance(e,ast.Call) and isinstance(e.func,ast.Attribute) and e.func.attr=="evaluate":
        code=ast.literal_eval(e.args[0])
        print("("+code+");")
'@ | & $tv -B - | node --check -
if($LASTEXITCODE){throw 'js syntax'}
$core=".venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js"
(Get-FileHash $core).Hash
$src=Get-Content $core
$src[20393..20402]
$src[23251..23268]
$src[23631..23645]
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from poll_context import ARCHIVES
import statistics
data=collections.defaultdict(list)
for tag in ARCHIVES:
    clock=json.loads((z/tag.split("-pairedcss")[0]/tag/"step-clock.json").read_bytes())
    rows=list(map(json.loads,(suite/"runs"/tag/"run.jsonl").read_bytes().splitlines()))
    starts={(e["proof_id"],e["step"]):e for e in rows if e["kind"]=="step.start"}
    ends=[e for e in rows if e["kind"]=="step.end"]
    assert len(ends)==2450 and [e["seq"] for e in ends]==[r[0] for r in clock]
    counts=collections.Counter()
    for e,(_,_,own,metrics) in zip(ends,clock):
        method=(e.get("operation") or {}).get("method")
        if method not in ("select","fill") or "evaluate_all" not in metrics:
            continue
        description=starts[e["proof_id"],e["step"]]["target"]
        assert description.endswith(" within=(css='form.banquet-panel')")
        assert description.startswith("label=" if method=="fill" else "role='combobox' name=")
        assert not any(token in description for token in ("nth=", "exact=False"))
        assert e["status"]=="ok" and e["fingerprint"]["text"]==""
        n,ns,failed=metrics["evaluate_all"]
        assert (n,failed)==(1,0)
        data[method].append((own/1e6,ns/1e6))
        counts[method]+=1
    assert counts=={"fill":23,"select":23}
for method,values in data.items():
    own,duration=zip(*values)
    print(method,len(values),round(sum(own),3),round(sum(duration),3),statistics.median(duration),sorted(duration)[-7])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proof on an available host

Require identical private fingerprints, exactly one input event per
action, strict duplicate failure, live replacement, empty diagnostics
after removal, no second read on transport failure and unchanged
unsupported paths. For both Chromium channels, compare the parent
method with the candidate using one warm-up and 12 alternating pairs
of 23 fresh reads per target. Measure the full field steps separately
on NextDish before extrapolation. Compare the next action too, since
a faster diagnostic can move pending work there.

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
$lab="$z/s461-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_scoped_field_fingerprint.py tests/test_fingerprint_reuse.py tests/test_diagnostic_preview.py tests/test_failure_diagnostics.py tests/test_wait_outcomes.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'field controls'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import statistics,time,textwrap,subprocess
sys.path.insert(0,str(Path("src").resolve()))
from testence.engine import playwright_cdp as engine, outcome_snapshot
from testence.engine._fingerprint import private_target
from tests.test_scoped_field_fingerprint import FIELDS,TITLE,CHOICE
before=subprocess.check_output(["git","show","f787afeedc9f742ab9f931bd716b5ea358698852:src/testence/engine/playwright_cdp.py"]).decode()
a=before.index("    def element_fingerprint(")
b=before.index("    def candidate_elements(",a)
scope=vars(engine).copy()
exec(compile("from __future__ import annotations\n"+textwrap.dedent(before[a:b]),"old.py","exec"),scope)
for channel in ("chromium","chromium-headless-shell"):
    browser=engine.PlaywrightCdpEngine(headed=False,debug_port=0,browser_channel=channel)
    try:
        browser.start()
        page=browser.native_page()
        page.set_content("<!doctype html><form class=panel>"+FIELDS+"</form>")
        arms=[scope["element_fingerprint"],type(browser).element_fingerprint]
        for target in (TITLE,CHOICE):
            locator=browser._locate(target)
            assert outcome_snapshot.private_field_scope(page,locator,target)
            reference=locator.evaluate_all(browser._PRIVATE_FIRST_FINGERPRINT)
            assert reference["id"] and reference["text"]==""
            token=private_target.set(target)
            times=[[],[]]
            try:
                for pair in range(13):
                    for arm in ((0,1) if pair%2==0 else (1,0)):
                        t=time.perf_counter_ns()
                        results=[arms[arm](browser,target) for _ in range(23)]
                        duration=(time.perf_counter_ns()-t)/1e6
                        assert results==[reference]*23
                        if pair: times[arm].append(duration)
                print(channel,target.kind,times,[statistics.median(v) for v in times],
                      "percent saved",100*(1-sum(times[1])/sum(times[0])))
            finally:
                private_target.reset(token)
    finally:
        browser.stop()
'@ | & $tv -B - $suite $z $p *> "$lab/fields.log"
if($LASTEXITCODE){throw 'field comparison'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
