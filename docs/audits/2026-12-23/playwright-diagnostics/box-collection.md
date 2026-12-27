# S8-452 · Measure one ordered list of Playwright nodes

27 December 2026 on Windows 11, CPython 3.13.11. Testence branch
`codex/outcome-scopes`, parent `bb6559a`. Synthetic NextDish checkout
`135437be8b459b826ef19cc776fbc177b5686580`. Playwright Python 1.62.0,
local driver coreBundle.js SHA-256
`3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66`.
No browser execution, new run, change to NextDish, CI, claims or release.

## Risk and scope

The previous [boxes reader](../../../../src/testence/dsl/steps.py)
waited for the requested match, discarded the count returned by the
waiter and counted the list again. It resolved each index independently.
If a card was inserted at the beginning after measuring the first card,
the second index could return that same card again and omit the last.
A shrink after readiness could return fewer matches silently. This is a
code-level finding. No observed product failure is attributed to it.

* The [Playwright engine](../../../../src/testence/engine/playwright_cdp.py)
  keeps the strict attached wait for a positive minimum and takes the
  full list of element handles once. It checks the number of matches
  before measuring. A zero minimum requests an immediate read.
  Direct wait_for_count also rejects a final count below the minimum.
* Each native bounding_box uses Chromium's DOM.getBoxModel border quad
  and frame offset. An element without a box counts as a match but has
  no returned rectangle, preserving the [reader contract](../../../en/engine-capabilities.md).
  The final selector evaluation must find the same nodes in the same
  order. All handles are registered for disposal before measurements
  and released even on failure. No action or assertion is retried.
* This checks membership at the two boundaries. Geometry is sequential.
  Movement or a temporary change reversed before the last check can go
  undetected. Large lists hold more live handles. A complete replacement
  with identical content can now fail explicitly. Third-party adapters
  without the optional collection reader keep the earlier call pattern.
* [Profiling](../../../../src/testence/profiling.py) names boxes separately.
  The recorded duration now includes the initial match wait on the
  Playwright collection path. Old event durations started after readiness.
  Compare end-to-end times across versions.

## Expected command count

The installed Python binding in `.venv/Lib/site-packages/playwright/_impl`
implements Locator.bounding_box via _with_element, which resolves a strict
attached handle, calls boundingBox and disposes the handle. Frame._query_count
sends queryCount. The new path requests querySelectorAll, measures each
handle, runs evalOnSelectorAll once and disposes each handle.

For a positive minimum and N stable matches this predicts 3N + 3 versus
2N + 3 Python-to-driver commands, excluding DSL diagnostics. At N=20
that is 63 versus 43. At minimum zero with a nonempty list the counts
are 3N + 1 and 2N + 2. Both empty reads need one command. These are
source-derived counts. They do not measure protocol traffic inside
Chromium, memory, or elapsed time.

## Observations

In the [six paired CSS archives](field-sample.md), 3,708 successful
leaf clicks took about 180.11 seconds including 164.41 seconds in
click calls. The two visibility waits s48 and s52 in CORE-443
accounted for 109.94 of 116.29 seconds of successful leaf
expect_visible steps. Earlier [presence measurements](presence.md)
place most of that delay before the expected WebSocket update.
Preserve those waits and the checks on both guests. For the larger
click workload prioritize the [seek comparison](click-seek.md).

The two four-worker archives and six NextDish archives contain 2,144
wait events, zero boxes operations. Projecting each saved snapshot
with and without the new profiling label gave identical JSON and
rendered timing output. The archived results remain 1,992 verified and
8 violated for the scale pair, 120 verified and 24 violated for NextDish.
Last archive `s8295-chad-pairedcss` has outstanding CORE-455 s131,
CORE-463 s45, CORE-458 s82 and CORE-464 s142. No end-to-end speed claim.

## Verification

[40 new cases](../../../../tests/test_box_collection.py), including 18
browser cases for document, iframe and shadow DOM. None executed.
Ruff format and lint passed across 540 files. Mypy passed on 158 source
and script files and the five changed Python files. Python 3.10 syntax,
Node syntax for the identity predicate and diff checks passed.
Reproduce static checks and saved evidence analysis at the checkout root.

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
from collections import Counter, defaultdict
data=defaultdict(Counter)
for label in "y z aa ab ac ad".split():
    name="s8295-ch"+label
    run=name+"-pairedcss"
    clock=json.loads((z/name/run/"step-clock.json").read_text())
    with (suite/"runs"/run/"run.jsonl").open("rb") as stream:
        events=list(map(json.loads,stream))
    ends=[e for e in events if e["kind"]=="step.end"]
    assert len(ends)==len(clock)==2450 and [e["seq"] for e in ends]==[r[0] for r in clock]
    for e,r in zip(ends,clock):
        if e["children"] or e["status"]!="ok":continue
        op=(e.get("operation") or {}).get("method") or "other"
        row=data[op]
        row.update(steps=1,ms=e["duration_ms"])
        for key,(n,elapsed,error) in r[-1].items():
            row[key]+=n
            row[key+"_ms"]+=elapsed/1e6
            row["errors"]+=error
for op,r in sorted(data.items(),key=lambda i:-i[1]["ms"]):
    print(op,r["steps"],round(r["ms"]),r["errors"],[(k,v,round(r[k+"_ms"])) for k,v in r.items() if k not in ("steps","errors","ms") and not k.endswith("_ms")])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from collections import Counter, defaultdict
data=defaultdict(Counter)
for label in "y z aa ab ac ad".split():
    name="s8295-ch"+label
    run=name+"-pairedcss"
    clock=json.loads((z/name/run/"step-clock.json").read_text())
    with (suite/"runs"/run/"run.jsonl").open("rb") as stream:
        events=list(map(json.loads,stream))
    ends=[e for e in events if e["kind"]=="step.end"]
    assert len(ends)==len(clock)==2450 and [e["seq"] for e in ends]==[r[0] for r in clock]
    for e,r in zip(ends,clock):
        if e["children"] or e["status"]!="ok":continue
        op=(e.get("operation") or {}).get("method") or "other"
        if op!="expect_visible":continue
        row=data[(e["case_id"],e["step"])]
        row.update(steps=1,ms=e["duration_ms"])
        for key,(n,elapsed,error) in r[-1].items():
            row[key]+=n
            row[key+"_ms"]+=elapsed/1e6
            row["errors"]+=error
for op,r in sorted(data.items(),key=lambda i:-i[1]["ms"])[:16]:
    print(op,r["steps"],round(r["ms"]),r["errors"],r["wait_for"])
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
from testence import profiling,metrics,timing_waits
from testence.evidence.reconcile import _reconcile
from unittest.mock import patch
prior={k:v for k,v in profiling.OP_HINTS.items() if k!="boxes"}
ops=timing_waits.OPERATIONS-{"boxes"}
for ds in groups:
    counts=collections.Counter()
    for path in ds:
        rows,ends=_reconcile(metrics.read_raw_run(path),copy_events=False)
        counts["events"]+=len(rows)
        counts.update(e.get("assurance") for e in rows if e["kind"]=="test.end")
        for e in rows:
            if e["kind"]=="test.waits":
                counts["waits"]+=1
                counts["boxes"]+=e.get("by_op",{}).get("boxes",{}).get("n",0)
        def report():
            doc=timing._from_reconciled(path,rows,ends)
            return json.dumps(doc,allow_nan=False),timing.render(doc)
        with patch.object(profiling,"OP_HINTS",prior),patch.object(timing_waits,"OPERATIONS",ops):
            expected=report()
        assert report()==expected
    print(len(ds),counts,flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,subprocess
src=ast.parse(Path("src/testence/engine/playwright_cdp.py").read_text(encoding="utf-8"))
js=next(ast.literal_eval(n.value) for n in src.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=="_SAME_BOX_TARGETS")
subprocess.run(["node","--check","-"],input="("+js+")",text=True,check=True)
print("JS parsed")
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/playwright_cdp.py","src/testence/dsl/steps.py","src/testence/profiling.py","bench/box_collection.py","tests/test_box_collection.py")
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
for f in ["src/testence/engine/playwright_cdp.py","src/testence/dsl/steps.py","src/testence/profiling.py","bench/box_collection.py","tests/test_box_collection.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proof

Run on a permitted interactive host. The [paired comparison](../../../../bench/box_collection.py)
first audits actual command order, strictness and counts outside the
timed blocks. For each of 1, 3, 20 and 100 matches in the main document
and iframe, require all coordinates to match the synthetic layout.
Six alternating ABBA/BAAB blocks per group report individual times,
median, p95 and paired differences. Review any geometry mismatch,
missed replacement, slow tail or unexpected command before promotion.
The initial controls, comparison and remaining gates run sequentially.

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
$lab="$z/s452-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_box_collection.py tests/test_dsl_readers.py tests/test_list_sample.py tests/test_failure_diagnostics.py tests/test_settled_identity.py tests/test_profiling.py tests/test_wait_outcomes.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'geometry controls'}
    & $tv -B bench/box_collection.py > "$lab/boxes.jsonl" 2> "$lab/boxes.err"
    if($LASTEXITCODE){throw 'geometry comparison'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
