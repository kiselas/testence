# S8-474 · Count raw list matches before applying filters

27 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `bd7494e91184e5d458b2f1f32404cecc53d4354b`.
Archived NextDish revision `135437be8b459b826ef19cc776fbc177b5686580`.
Opt-in lab only. No package, application, CI, timeout or release changes.

## Finding and candidate

[Current grouped reads](../../../../src/testence/engine/row.py) already
build their locator once per operation. Identical replies skip parsing
after validation. Every poll still sends the full selector. For CORE-463
that includes two occurrences of the document and each of five CSS paths.
The first occurrence selects match number two to detect ambiguity. The
second checks content or count and visibility.

In the installed driver bundle
`.venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js`
(SHA-256 `3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66`),
the injected `querySelectorAll` handles each `internal:or` recursively.
The ordinary selector loop passes every distinct current root to
`_queryEngineAll` before advancing to the next part. The Python locator
in `_impl/_locator.py` nests the serialized right-hand selector in
`or_`. The transport in `_impl/_transport.py` serializes messages as JSON.

[Prototype](../../../../bench/row_count_scan.py) for document-level
counted lists with distinct field targets. Mark each raw result in a
synchronous isolated selector engine before any filter, then return the
same node to Playwright. Keep only a seen mask, duplicate mask and flag
list for the query. Reset at the start. Emit duplicates first in the
existing order. Keep the four content matchers, four rendered text
checks, six visibility filters and one attribute read per poll.
Do not merge observations, retry a failed action or cache DOM results.
The candidate deliberately rejects unsupported shapes.

## Evidence and limits

Six archived synthetic NextDish runs `s8295-chy-pairedcss` through
`s8295-chad-pairedcss`. Verified the plan digest, assertion IDs, expected
values, and 2,450 step ends per run against the corresponding
`$z/s8295-ch*/**/step-clock.json`. Both s45 and s92 of CORE-463 were
persistent five-field mismatches. The [archived clocks](row-cost.md)
recorded 2,403 reads including three errors in 12,966.121 ms, plus
2,398 pauses in 106,941.701 ms. Progress on the selector alone cannot
remove the deadline of a persistent mismatch.

Reconstructed only the strings with the installed Python binding, an
inert frame and the bound archived fields. No browser, connection or
dispatcher. The numbers below count the JSON-encoded selector value
alone. They model the same number of reads in both arms. Errors can
occur before a message is sent. Neither transport bytes nor DOM query
time were measured.

| Measurement | Current | Candidate |
| --- | ---: | ---: |
| `internal:or` occurrences per selector | 13 | 7 |
| Encoded selector bytes, s45 or s92 depending on text | 2,343 or 2,351 | 1,956 or 1,964 |
| Projected bytes for all 2,403 reads | 5,639,877 | 4,709,916 |
| Median Python construction time, 12 builds in one batch | 3.9267 ms | 3.3592 ms |

Projected saving 929,961 bytes (16.49%). The construction sample used
16 alternating readings after two warmup rounds. A previous reading
was 3.5916 vs 3.1951 ms. The saving occurs once per build. Do not
multiply it by the number of polls. The marker itself adds a callback
per raw match. Duplicate-heavy documents could regress.

Ruff passed on 561 files. Mypy passed on 160 source files and both lab
modules. Node parsed the selector. AST counted [70 pending cases](../../../../bench/test_row_count_scan.py).
Primary laptop background rules exclude pytest and live Chromium here.
No new browser run ID. Latest NextDish archive still has CORE-455 s131,
CORE-463 s45, CORE-458 s82 and CORE-464 s142 outstanding.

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

import ast,hashlib
from types import SimpleNamespace
from importlib.metadata import version
from playwright.sync_api import Locator
from playwright._impl._locator import Locator as Internal
from testence.engine import row
from testence.engine.protocol import Target,RowCheck
from testence.contracts import load_plan
from testence.together import bind,expected_ui
sys.path.insert(0,str(Path("bench").resolve()))
from row_count_scan import compact
assert version("playwright")=="1.62.0"
class Projection:
    # Construct only selector strings. No dispatcher, browser or transport.
    frame=SimpleNamespace(_loop=None,_connection=SimpleNamespace(_dispatcher_fiber=None))
    def locator(self,value):
        return Locator(Internal(self.frame,value))
scope=Projection()
totals=collections.Counter()
shapes=collections.Counter()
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
        selectors=[fn(scope,scope.locator(root.value),locators,checks)._impl_obj._selector for fn in (row.build_scan,compact)]
        before,after=selectors
        assert before.count(" >> internal:or=")==13 and after.count(" >> internal:or=")==7
        for selector in selectors:
            assert selector.count("internal:has-text=")==selector.count("testence_rendered=x")==4
            assert selector.count("visible=true")==6
        current,new=[len(json.dumps(s).encode()) for s in selectors]
        shapes[current,new]+=1
        n,read,errors=ops['get_attribute']
        k,pause,bad=ops['wait_for_timeout']
        assert bad==0 and errors in (0,1) and 0<k<=n and pause+read<=own
        totals.update(checks=1,n=n,pauses=k,errors=errors,read=read,pause=pause,original=n*current,projected=n*new)
print(shapes,totals)
print("selector reduction %",round(100*(1-totals['projected']/totals['original']),3))
bundle=Path(".venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js")
print("coreBundle",hashlib.sha256(bundle.read_bytes()).hexdigest())

from statistics import median
from time import perf_counter_ns
costs=[[],[]]
for trial in range(18):
    for k in (0,1) if trial%2==0 else (1,0):
        fn=(row.build_scan,compact)[k]
        start=perf_counter_ns()
        for args in rows_to_build:
            fn(*args)
        if trial>=2:costs[k].append((perf_counter_ns()-start)/1e6)
print("12 selector builds ms", *(round(median(cost),4) for cost in costs))

'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("bench/test_row_count_scan.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
& $tv -B -c "import ast,pathlib; module=ast.parse(pathlib.Path('bench/row_count_scan.py').read_text(encoding='utf-8'));print(next(ast.literal_eval(n.value) for n in module.body if isinstance(n,ast.Assign) and getattr(n.targets[0],'id',None)=='SELECTOR'))" | node --check -
if($LASTEXITCODE){throw 'selector syntax'}
$files=@("bench/row_count_scan.py","bench/test_row_count_scan.py")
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

The lab plan `orders`, case `list`, claim `listing`, group `summary`
must retain IDs `heading`, `count`, `doc`, `state` and `sum`. Check
exact raw flags and bound ledger outcomes including a second empty row,
hidden duplicates, shadow roots, frames, remounts and alternating partial
matches. Require no lost or extra verdicts. The paired lab uses 10 warmup
pairs per shape followed by 200 pairs in balanced randomized order per
seed. Reject any flag divergence. Review median and p95 separately for
ready, empty, wrong, duplicate and 32-row inputs. Require repeatable read savings
and no material tail regression before considering integration. The
existing pressure and remount commands below exercise the shipping path
only. A candidate integration will also need its own pressure, remount,
tracing and live suite evidence. Do not enable by default on these data.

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
$lab="$z/s474-$id"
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
