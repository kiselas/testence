# S8-518 · Route dispatch and the gap before the menu click

28 December 2026 on Windows 11, CPython 3.13.11, Node 22.22.0,
Playwright 1.62.0. Testence `codex/outcome-scopes`, parent
`bf03c0a212b0f332071f2c932182a47dfbc2d9f6`. Read-only NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. No app, scenario, claim,
assertion, installed driver, CI, polling of click selectors or release changes.

## Route change

The [engine](../../../../src/testence/engine/playwright_cdp.py) used
one evaluation to check for mounted content and a second to dispatch
the route. A MutationObserver set a flag. A timer checked that flag
after zero ms and then every 16 ms. A late mutation could be accepted
even after the nominal 500 ms because time was checked only by the timer.
A thrown push could leave the observer installed. Both navigation methods
also stripped a base path such as `/app` before pushing history. A route
under that base could therefore lead to a different screen.

* For a mounted in-app `open`, the mount check and route now share one
  evaluation. The observer resolves on its first notification. A single
  timeout handles no reaction. The window includes synchronous dispatch.
  Check the observation time even if a busy page delayed the timer.
  Disconnect and clear the timer in a finally block. Transport errors or
  unknown results after possible dispatch fail without a second navigation.
* Both methods pass the complete destination as data. For a subdirectory
  base, ambiguous parent segments and backslashes select a document load.
  Finish a pending render probe before checking the source URL.
  The timer for `open(navigate)` now includes the mount check. The
  [operation allowlist](../../../../src/testence/timing_waits.py) keeps
  `open(unmounted)` separate from router misses in secondary contexts too.
  See [usage and limits](../../../en/engine-capabilities.md).
* Any DOM mutation can be unrelated. Confirm the destination on screen.
  A browser timer cannot bound a blocked renderer or transport. Counts
  of evaluations above follow from source. No elapsed savings measured.

## Which route did the pinned module take?

[181 ledger folders](profile-groups.md) contain 2,606 recorded goto
operations (2,000 scale, 306 NextDish and 300 other). No recorded
`open(navigate)`, `navigate(spa)` or step navigation label. The six
NextDish captures have 17,888.4 ms of goto operations, 360 render
skips and six render waits totaling 1,153.6 ms. These are aggregate
work times. No SPA benefit can be projected onto these runs.

All six waits are in banquets.ru.core-460. Match the two goto calls
by step sequence in step-clock.json. The gap after s1 before s2 with
a target was 0 or 1 ms. The second goto s8 precedes s9 without a target
at test_banquet_template.py line 173. The pinned banquet_first.py
lines 223–225 enter a native context to install a write listener before
clicking the menu. The DSL runs a deferred render probe before emitting
the next targetless step. Gaps below use ledger wall timestamps in ms.

| Archive | s8 end to s9 start | Render wait | s8 end to s10 start |
|---|---:|---:|---:|
| y | 174 | 173.7 | 175 |
| z | 174 | 173.8 | 175 |
| aa | 198 | 197.4 | 199 |
| ab | 214 | 213.4 | 214 |
| ac | 234 | 233.9 | 235 |
| ad | 162 | 161.4 | 163 |
| Total | 1,156 | 1,153.6 | 1,161 |

The timing and source agree to under one ms per visit. There is no
explicit step ID on the aggregate render wait. The two gap columns
overlap and the render time likely falls inside both. Never add them
together. The [earlier three steps](selector-clock.md) total 4,931.001 ms
for these six first visits and omit inter-step gaps. Include the whole
interval in [S8-508](seek-pairs.md), separate from the 138 later visits.
Removing a wait could move its cost inside the click. Keep the native
probe, every write observation and fresh reads until measured.

## Verification

The 181-folder inventory took 5.80 s with shell inspection, and the
six-run join took 2.45 s on its first pass. Archived failures remain
CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142. No new
browser run ID. Ruff format and lint passed across 602 files. Mypy
passed on 163 source files and separately on four changed Python files.
Node syntax check passed for the assembled page function and related
scripts. No runtime JS execution. Static enumeration gives 43 cases
across the two modules including five pre-existing ones. The new
[26 dispatch controls](../../../../tests/test_route_dispatch.py)
and [12 browser cases](../../../../tests/test_open_route.py) await
an authorized foreground lab. Background tests are disabled here.

### Repeat archive and static checks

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
from testence.evidence.writer import EvidenceWriter,ledger_paths
from testence.evidence.sanitize import recorded_policy,sanitize
from collections import Counter
import hashlib
base=z/'pytest-full365'
names=['test_export_and_report_redact_0','test_export_masks_email_next_t0',
 'test_export_applies_the_policy0/with-policy','test_export_applies_the_policy0/plain',
 'test_fragment_policy_is_reappl0']
legacy=[base/name/"runs/r-legacy" for name in names]


paths=[p for group in groups for p in group]
for f in sorted(z.glob('pytest-full*/rerun-consumer*/runs/*/run.jsonl')):
    if any(s.endswith("current") for s in f.parts):continue
    if 'pytest-full155' <= f.parents[3].name <= 'pytest-full365':paths.append(f.parent)
for tag in ("negative-proof0","test_demo_run_accepts_green_an0","test_serial_input_requires_ver*","test_torn_tail_counts_towards_*"):
    paths+=sorted({p.parent for base in (z/"pytest-full365").glob(tag) for p in base.rglob("run*.jsonl")})
assert len(set(paths))==len(paths)==85
base=z/'pytest-full365'
roots=sorted({f.parent for f in base.rglob("run-gw*.jsonl") if not any(s.endswith("current") for s in f.parts)})
from testence.evidence import reader
all_roots=list(dict.fromkeys(paths+legacy+roots))
print("folders",len(all_roots))

from testence.evidence.reconcile import _reconcile
c=Counter()
for i,root in enumerate(all_roots):
    category="scale" if i<2 else "NextDish" if i<8 else "other"
    rows,_=_reconcile(reader.read_run_ledgers(root),copy_events=False)
    for row in rows:
        if row.get("kind")=="step.end" and row.get("navigation"):
            c[category,"step",row["navigation"]]+=1
        if row.get("kind")!="test.waits":continue
        for op,entry in row.get("by_op",{}).items():
            if op in ("goto","open(navigate)","navigate(spa)","wait_until_rendered","wait_until_rendered(skipped)"):
                c[category,op,"n"]+=entry["n"]
                c[category,op,"ms"]+=entry["ms"]
print(c)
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
from testence.evidence import reader
from testence.evidence.reconcile import _reconcile
from datetime import datetime
for root in groups[1]:
    rows,_=_reconcile(reader.read_run_ledgers(root),copy_events=False)
    first=[r for r in rows if r.get("case_id")=="banquets.ru.core-460"]
    steps=[r for r in first if r.get("kind") in ("step.start","step.end")]
    ends={s["step"]:s for s in steps if s["kind"]=="step.end"}
    starts={s["step"]:s for s in steps if s["kind"]=="step.start"}
    stats=next(r["by_op"] for r in rows if r.get("kind")=="test.waits" and "wait_until_rendered" in r.get("by_op",{}))
    clock={n:d for n,t,u,d in json.loads((z/root.name.removesuffix("-pairedcss")/root.name/"step-clock.json").read_text(encoding="utf-8-sig"))}
    assert [s for s,r in ends.items() if "goto" in clock[r["seq"]]]==["s1","s8"]
    for a,b in (("s1","s2"),("s8","s9"),("s8","s10")):
        gap=(datetime.fromisoformat(starts[b]["ts"])-datetime.fromisoformat(ends[a]["ts"])).total_seconds()*1000
        print(root.name[8:].split('-')[0],a,b,"target",starts[b]["target"] is not None,starts[b].get("source_line"),round(gap,2),stats["wait_until_rendered"]["ms"])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
import ast
from pathlib import Path
src=ast.parse(Path("src/testence/engine/playwright_cdp.py").read_text(encoding="utf-8"))
names={"_RENDERED_JS","_PUSH_ROUTE_JS"}
expr={n.targets[0].id:n.value for n in src.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in names}
js=expr["_PUSH_ROUTE_JS"]
print("("+js.func.value.value.replace(js.args[0].value,expr["_RENDERED_JS"].value)+");")
for path in ("src/testence/engine/playwright_cdp.py","tests/test_open_route.py"):
    tree=ast.parse(Path(path).read_text(encoding="utf-8"))
    for v in ast.walk(tree):
        if isinstance(v,ast.Constant) and isinstance(v.value,str) and v.value.strip().startswith(("() => {","(target) => {")) and ("window.stats" in v.value or "__DELAY__" in v.value or "history.pushState" in v.value):
            print("("+v.value.replace("__DELAY__", "501")+");")
'@ | & $tv -B - | node --check -
if($LASTEXITCODE){throw 'javascript syntax'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.Module(body=ast.parse(Path("tests/test_route_dispatch.py").read_text(encoding="utf-8")).body+ast.parse(Path("tests/test_open_route.py").read_text(encoding="utf-8")).body,type_ignores=[])
sets={s.targets[0].id:s.value.elts for s in node.body if isinstance(s,ast.Assign) and isinstance(s.value,(ast.List,ast.Tuple))}
print(sum(math.prod(len(sets[d.args[1].id] if isinstance(d.args[1],ast.Name) else d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/playwright_cdp.py","src/testence/timing_waits.py","tests/test_route_dispatch.py","tests/test_open_route.py")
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

### Next proof

From the worktree root on an authorized interactive host, keep the first
failure and logs under `outputs/s8155-20261221/s518-<id>`. Before crediting
speed, compare the pinned parent and candidate on the same host in both
orders. Measure from opening a mounted route through its verified visible
result, separate synchronous, delayed and fallback paths, count pushes,
reloads and evaluations, and retain p50 and p95. The SPA gate below
checks general browser behavior and does not measure this route directly.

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
$lab="$z/s518-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_route_dispatch.py tests/test_open_route.py tests/test_failure_diagnostics.py tests/test_secondary_waits.py tests/test_timing_aggregate.py tests/test_speed.py tests/test_release_corpus.py --durations=40 --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'route controls'}
    & $tv -B -u bench/spa_latency.py *> "$lab/spa.log"
    if($LASTEXITCODE){throw 'SPA latency'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
