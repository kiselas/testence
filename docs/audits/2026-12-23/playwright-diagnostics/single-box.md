# S8-511 · Keep the visible handle until the native box is confirmed

28 December 2026 on Windows 11, CPython 3.13.11 and Playwright Python 1.62.0.
Testence `codex/outcome-scopes`, parent
`d233a950dc483198f771e39c33176bef6e9b35ca`. Synthetic Chromium Headless
Shell evidence from [NextDish](step-sources.md) at
`135437be8b459b826ef19cc776fbc177b5686580` and [four-worker archives](scale.md).
No change to the application, approved scenarios, evidence policy, CI or release.

## What we can safely remove

The installed driver returns early with omitReturnValue before the transfer
to the main context and the retry on adoption failure. Preserve that transfer
on ordinary visible waits, as in the [earlier study](../../2026-12-19/assertion-costs/README.md).
The [settlement check](settled-identity.md) already used the visible handle
to observe two consecutive eligible frames. The previous box reader then
discarded it, waited again, and resolved a third handle by attachment.
A replacement could supply the box even though the original passed settlement.
The last lookup could also read an element hidden after visibility.

* The [DSL](../../../../src/testence/dsl/steps.py) can use the combined
  settled reader. Third-party adapters lacking it keep both public calls.
  Subclasses of the Playwright engine retain their overrides.
* On the [native path](../../../../src/testence/engine/playwright_cdp.py)
  keep the strict visible handle of the same locator through the native
  boundingBox command, including frame offsets. Check the original selector
  again after measuring. It must match exactly the original node, still
  visible with positive dimensions. For a settled read, compare the local
  rectangle with the last eligible animation frame, including the viewport
  margin and the existing 0.01 px tolerance. A changed node fails even when
  its coordinates are identical. An opacity change alone is not hidden.
* Settlement and measurement retain separate timing entries and budgets.
  The latter includes any visibility wait, measurement and final check.
  Native handle and evaluation calls may block beyond the deadline. Reject
  late success. Release the handle once even if the operation fails between
  phases. Missing and malformed boxes, including non-finite coordinates,
  must fail inside the measured operation. The [profile](../../../../src/testence/profiling.py)
  and [deadline reader](../../../../src/testence/timing_deadlines.py)
  now recognize box independently of boxes.
* Unpinned versions and wrapped locators keep the public separate lookups
  with the remaining measurement time. They lack the same-node guarantee.
  The checks are sequential. A change reversed between samples can escape
  detection. Moving an enclosing frame can change page coordinates without
  changing the local rectangle. A geometry read cannot prove a successful tap.

## Expected protocol work

Derived from the installed _impl/_locator.py, _frame.py, _element_handle.py
and _js_handle.py. These are Python-to-driver commands. No CDP traffic
or elapsed improvement has been measured.

| Read | Command sequence | Count |
| --- | --- | ---: |
| Parent plain | visible wait, attached wait, boundingBox, dispose | 4 |
| Current plain | visible wait, boundingBox, evalOnSelectorAll, dispose | 4 |
| Parent settled | visible wait, evalOnSelectorAll, dispose, parent plain | 7 |
| Current settled | visible wait, evalOnSelectorAll, boundingBox, evalOnSelectorAll, dispose | 5 |

The [paired benchmark](../../../../bench/settled.py) with --box compares
the current separate methods against the combined read on a stable panel.
Both arms check the native page coordinates and the final identity. The
separate arm reacquires the visible node between phases. Inspect wire order
outside the timed blocks. Check the median paired difference, p95 and
direction in twelve ABBA or BAAB blocks each on a page and inside an iframe.
Keep the original benchmark without --box as a separate control.

## Verification

Compared all 2,439 test.waits summaries containing 22,821 recorded operations
across 181 saved folders to the parent. All matched. No box, boxes or
expect_settled entry was present, including in the six NextDish runs with
648 expect_visible calls. Do not extrapolate this change to that workload.
Retain [S8-508](seek-pairs.md) as the priority for real navigation latency.
The last saved module `s8295-chad-pairedcss` has 20 verified cases and four
violations at CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.
No new execution ID. Earlier full run `r-20261226-192432-415196` in
[S8-364](reader-schedule.md) predates the changes.

Ruff passed on 594 files and mypy on 162 source files and six changed
files. The first changed-file pass used conflicting module roots. After
removing that flag, fixed two invalid clock callback expressions by using a function
with an explicit return. Node syntax and Python AST checks passed.
[New tests](../../../../tests/test_single_box.py) expand statically to 49
cases including 24 browser combinations. Mutation checks require the
pinned binding. Other versions exercise only the independent coordinate
comparison. No pytest, browser run or independent review in this series.

## Replay archived results and static checks

Run in D:/Projects/testence-s873. The archive comparison does not run
a browser or manufacture new step events.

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
from collections import Counter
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
from testence import timing_waits as current
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
rev="d233a950dc483198f771e39c33176bef6e9b35ca"
old=prior("timing_waits",rev)
old.timing_deadlines=prior("timing_deadlines",rev)
old.OPERATIONS=(old.OPERATIONS-set(current.OP_HINTS))|set(prior("profiling",rev).OP_HINTS)
def summary(module,event):
    waits=module.WaitOutcomes()
    waits.observe(event)
    return module.wait_row([waits],complete=True)
for name,archive in zip(("scale","NextDish","other"),[*groups,all_roots[8:]]):
    ops=Counter()
    waits=events=0
    for root in archive:
        rows=reader.read_run_ledgers(root)
        events+=len(rows)
        for row in rows:
            if row.get("kind")=="test.waits" and "by_op" in row:
                waits+=1
                compare(summary(old,row),summary(current,row),"wait summary")
                for op,entry in row["by_op"].items():
                    ops[op]+=entry["n"]
    print(name,len(archive),events,waits,sum(ops.values()),{k:ops[k] for k in ("box","boxes","expect_settled","expect_visible")})

'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import ast
tree=ast.parse(Path("src/testence/engine/playwright_cdp.py").read_text(encoding="utf-8"), feature_version=(3,10))
expr,=[ast.literal_eval(s.value) for s in tree.body if isinstance(s,ast.Assign) and getattr(s.targets[0],"id","")=="_CONFIRM_BOX_JS"]
print("const confirmBox = ("+expr+");")
'@ | & $tv -B - | node --check -
if($LASTEXITCODE){throw 'JavaScript'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_single_box.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/playwright_cdp.py","src/testence/dsl/steps.py","src/testence/profiling.py","src/testence/timing_deadlines.py","bench/settled.py","tests/test_single_box.py")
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

Use the pinned binding. Retain all negative cases, including exact clone,
duplicate, disappearance, hidden and shifted target. Inspect the event
ledger, latencies and command receipts before any speed claim.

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
$lab="$z/s511-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_single_box.py tests/test_box_collection.py tests/test_settled_identity.py tests/test_dsl_readers.py tests/test_dsl_actions.py tests/test_wait_deadlines.py tests/test_state_budget.py tests/test_release_corpus.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'readiness controls'}
    & $tv -B -m bench.settled > "$lab/settled.json" 2> "$lab/settled.log"
    if($LASTEXITCODE){throw 'settled wait'}
    & $tv -B -m bench.settled --box > "$lab/box.json" 2> "$lab/box.log"
    if($LASTEXITCODE){throw 'settled box'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
