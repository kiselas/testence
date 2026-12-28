# S8-439 · Measure the visible node in two eligible frames

27 December 2026, Windows 11, Python 3.13.11, Node 22.22.0,
Playwright Python 1.62.0. Testence parent
`4697400f232e804e78012bb7dc71e95e8b50183d` on `codex/outcome-scopes`.
The driver coreBundle.js SHA-256 was
`3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66`.
No change to the installed binding, reviewed tests, claims, plans or CI.

## What could pass incorrectly

* In [expect_settled](../../../../src/testence/engine/playwright_cdp.py)
  a strict visible wait could observe A, then a strict attached lookup
  could return B. Even a hidden replacement could keep the same rectangle.
* After handle resolution, visibility:hidden can leave the dimensions
  unchanged. The old frame callback used geometry alone. Only the second
  frame had to lie inside the viewport. The equality tolerance of 0.01 px
  can bridge the viewport margin of 0.5 px, e.g. x = −0.505 then −0.5.

## Driver contract and changes

The installed Locator.wait_for discards Frame.wait_for_selector's
handle. Page.wait_for_selector delegates to its main frame, supports
strict visible lookup and returns the handle. The [binding guard](../../../../src/testence/engine/playwright_wait.py)
requires native classes, the pinned version, the same underlying main
frame and the full selector. This retains encoded frame transitions
and positions. Wrappers and other versions keep the separate lookup.
An absent handle or command error after dispatch fails without retry.

The measurement uses Locator.evaluate_all on the same locator. Its
main-world query must produce exactly one node identical to the visible
handle passed in the argument. A removal, replacement or duplicate
at measurement start fails. During the animation the handle remains
fixed. Changes to the selector's match set after sampling begins are
not monitored. No DOM state is reused across assertions.

Each frame must have positive dimensions, be inside the viewport,
belong to this document and pass the Chromium visibility predicates.
An ineligible frame clears the preceding measurement. The geometry
contract retains Playwright's treatment of opacity. It cannot prove
that a control is clickable or that the user saw text. Callback errors
reject the observation and cancel pending work. The original host
deadline covers receipt of the reply. A slow renderer can still delay
the call. Release the handle even on a late reply, exception or mismatch.

## Performance hypothesis

Expected Python to driver command sequences from binding inspection

| Path | Commands in order |
|---|---|
| Separate | waitForSelector visible, waitForSelector attached, evaluateExpression, dispose |
| Reuse | waitForSelector visible, evalOnSelectorAll, dispose |

The second selector resolution is still required. One less command
does not establish the number of CDP exchanges or a latency improvement.
The [paired study](../../../../bench/settled.py) checks strictness and
the command order in an untimed control. Then it removes instrumentation
and alternates ABBA and BAAB in twelve blocks each for page and iframe.
Both arms use the strengthened frame checks. Each has 24 wall samples
per scope. Report paired time per call, p95 and direction by block.
Investigate regressions in either scope before recommending this path.
The comparison isolates handle acquisition under the new contract.
It cannot estimate the total cost of the new frame checks vs the parent.

Six [NextDish archives](poll_context.py) from checkout
`135437be8b459b826ef19cc776fbc177b5686580`, one worker, Chromium Headless
Shell. Confirmed sequence alignment for all 14,700 ended steps.
144 test.waits summaries recorded 648 expect_visible, zero expect_settled
and zero box or boxes. Last ID `s8295-chad-pairedcss`. No extrapolation
to NextDish. Continue the [visibility](dashboard-return.md) and
[menu click](click-seek.md) experiments for high-frequency waits.

## Verification so far

Ruff format and lint on 523 files. Mypy on 157 source and script files
and separately on the four edited Python files after fixing two missing
benchmark annotations. Node syntax checks on the page expressions and
fixtures. Python 3.10 syntax checked. AST count of [new cases](../../../../tests/test_settled_identity.py)
is 36, including 16 host-side cases and 20 Chromium cases. No execution
or collection of these tests here. No new run ID, measured savings or
independent review. The previous [time budget controls](state-budget.md)
remain required. From the worktree root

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

$pw='.venv/Lib/site-packages/playwright'
$bundle="$pw/driver/package/lib/coreBundle.js"
Get-FileHash -Algorithm SHA256 $bundle | Select-Object -ExpandProperty Hash
Get-Content "$pw/_repo_version.py" | Select-Object -Last 4
Select-String -Path "$pw/_impl/_locator.py" -Pattern 'async def wait_for\(|async def element_handle\(|async def evaluate_all\(' -Context 0,10
Select-String -Path "$pw/_impl/_frame.py" -Pattern 'async def wait_for_selector\(|async def eval_on_selector_all\(' -Context 0,14
Select-String -Path "$pw/_impl/_page.py" -Pattern 'async def wait_for_selector\(' -Context 0,10
Select-String -Path "$pw/_impl/_js_handle.py" -Pattern 'async def dispose|async def evaluate\(' -Context 0,11
$src=Get-Content $bundle
$s=$src[19474]
$i=$s.IndexOf("function isElementStyleVisibilityVisible")
if($i -lt 0){throw "driver changed"}
$s.Substring($i,1690)
$src | Select-String -Pattern '^\s+async (queryArrayInMainWorld|_evalOnSelectorAll)\(' -Context 0,9
@'
import ast,sys
from pathlib import Path
src=ast.parse(Path("src/testence/engine/playwright_cdp.py").read_text(encoding="utf-8"))
def body(e):
    if isinstance(e,ast.Name): return parts[e.id]
    if isinstance(e,ast.BinOp) and isinstance(e.op,ast.Add): return body(e.left)+body(e.right)
    return ast.literal_eval(e)
parts={}
for n in src.body:
    if isinstance(n,ast.Assign) and getattr(n.targets[0],"id","") in {"_SETTLED_JS","_SETTLED_MATCH_JS"}:
        parts[n.targets[0].id]=body(n.value)
assert len(parts)==2
for name,content in parts.items(): print("const "+name+" = "+content+";")
'@ | & $tv -B - | node --check
if($LASTEXITCODE){throw "JS syntax"}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
for f in ["src/testence/engine/playwright_cdp.py","src/testence/engine/playwright_wait.py","bench/settled.py","tests/test_settled_identity.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from poll_context import ARCHIVES
totals=collections.Counter()
for name in ARCHIVES:
    clock=json.loads((z/name.removesuffix("-pairedcss")/name/"step-clock.json").read_text())
    with (suite/"runs"/name/"run.jsonl").open("rb") as stream:
        events=list(map(json.loads,stream))
    ends=[e for e in events if e["kind"]=="step.end"]
    assert len(ends)==len(clock)==2450 and [e['seq'] for e in ends]==[r[0] for r in clock]
    waits=[e for e in events if e["kind"]=="test.waits"]
    assert len(waits)==24
    counts=collections.Counter()
    for e in waits:
        counts.update({k:v["n"] for k,v in e["by_op"].items()})
    print(name,len(ends),len(waits),counts["expect_settled"],counts["box"],counts["boxes"])
    totals.update(counts)
print("ops",totals["expect_settled"],totals["expect_visible"],totals["box"],totals["boxes"])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/playwright_cdp.py","src/testence/engine/playwright_wait.py","tests/test_settled_identity.py","bench/settled.py")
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
$files=@("src/testence/engine/playwright_cdp.py","src/testence/engine/playwright_wait.py","tests/test_settled_identity.py","bench/settled.py")
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy changed'}
@'
import ast
from pathlib import Path
src=ast.parse(Path("tests/test_settled_identity.py").read_text(encoding="utf-8"))
for node in ast.walk(src):
    if isinstance(node,ast.Constant) and isinstance(node.value,str) and "=>" in node.value:
        print("("+node.value+");")
'@ | & $tv -B - | node --check
if($LASTEXITCODE){throw "fixture JS"}
```

## Next proof on an authorized interactive machine

Use the pinned installation. Inspect the first unexpected exception and
the two command receipts before interpreting latency. Keep the original
output even if a later stage fails. The controlled page mutation between
wait and measurement must fail on clone, rename, duplicate and removal.
A hidden intermediate frame must delay completion until frame four.
The viewport edge case needs three frames and opacity alone needs two.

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
$lab="$z/s439-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_settled_identity.py tests/test_expect_settled.py tests/test_state_budget.py tests/test_state_deadline.py tests/test_playwright_wait.py tests/test_release_corpus.py --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'geometry checks'}
    & $tv -B bench/settled.py > "$lab/settled.json" 2> "$lab/settled-error.log"
    if($LASTEXITCODE){throw 'paired live benchmark'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
