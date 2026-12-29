# S8-514 · WebSocket delivery, deadline and ledger integrity

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes`, parent
`9f9e915cf379402c3ea57d4e1bef09f9d23617ca`. Same sanitized
[archives and run IDs](profile-groups.md) at NextDish revision
`135437be8b459b826ef19cc776fbc177b5686580`. No app, scenario, CI,
driver polling interval or release changes.

## Finding and decision

The [engine](../../../../src/testence/engine/playwright_cdp.py) returned
None on a WebSocket timeout without setting the timing outcome. The DSL
then raised an assertion failure while the wait appeared successful.
A frame captured in the last dispatcher turn could also match after the
budget expired. Literal engine calls could match a truncated prefix or
the placeholder for a binary frame.

* Compare the monotonic host capture timestamp against the inclusive
  deadline. Keep messages already buffered since the mark, including ones
  captured during the action. A timely frame can be returned after the
  driver resumes. Capture time does not establish server send time.
* Use the same [matcher](../../../../src/testence/engine/ws_match.py)
  for both forms. Keep the existing DSL mark before the action. Direct
  engine calls now reject blank filters and non-positive or non-integer
  budgets. A record or byte cap without a match raises for either form.
  Existing omissions remain visible until reset. Return snapshots to
  protect captured timestamps and payloads from caller mutation.
* Record one failed wait on timeout and keep returning None to the caller.
  A later wait can consider a late frame under its own mark and budget.
  Existing reports are unchanged. An older success alone cannot establish
  a WebSocket match.
* Check the record cap before encoding. Encode at most 8,193 characters
  of text for the 8,192-byte cap and count actual complete UTF-8 bytes.
  Reuse the JSON decoder with duplicate-key and non-JSON constant checks,
  and compile the Socket.IO header pattern once.

## What was measured

Across 181 archived directories, 2,439 test.waits summaries contained
zero wait_for_ws entries. No direct estimate of live savings or incidence.
The [earlier loopback series](../../2026-12-13/realtime/README.md) predates this patch.

For decoder cost only, used existing sanitized JSON lines up to 8,192 bytes.
Compared a fresh configured json.loads to the shared decoder on the same
decoded strings. Compact re-encoded streams matched in file order over
96,716 records. Excluded 8 and 264 larger records respectively. One warm
pair then ten alternating pairs on 5,000 evenly spaced records per batch.

| Input | Records compared | Parent median ms | New median ms | Pairs faster |
| --- | ---: | ---: | ---: | ---: |
| 2 × 1,000 tests | 54,086 | 103.833 | 96.636 | 7/10 |
| 6 × NextDish | 42,630 | 138.0055 | 116.954 | 9/10 |

Stream digests in batch order were
`e178767ad38fcc5cd0fcdec05bb3eea6f4212b70bbed1bf2ec64e54d205ff0a4`
and `0f4c95eae0613af9128d2960e5ddf04610f0a79fae0fac2a2e32d2b8fd32b6fc`.
Input was ledger JSON, with no transfer, browser or matcher timing.
No change to the actual ledger decoder.

## Verification and next proof

[31 delivery controls](../../../../tests/test_ws_delivery.py) by static
expansion plus [one network comparison](../../../../tests/test_timing_network.py).
The [loopback bench](../../../../bench/ws_wait_latency.py) now checks the
exact sequence of failures and successes in addition to the wrong-ID control.
Ruff format and lint passed. Mypy passed on src and scripts and on all six
changed Python files after typing bench collections and resolving its
namespace package from the worktree.

No new live run ID. Pytest and loopback are pending under the primary
laptop background policy. Last NextDish archive `s8295-chad-pairedcss`
retains CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.
For a live comparison retain the 30 missing-message windows and 30 paired
wrong/right IDs. Check each outcome and end-to-end p50 and p95 before
changing the poll schedule. For NextDish use the independent
[HTTP event clock](network-comparison.md) and [menu comparison](seek-pairs.md).

### Offline reproduction from the worktree root on the archived host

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
c=collections.Counter()
for i,root in enumerate(all_roots):
    category="scale" if i<2 else "NextDish" if i<8 else "other"
    rows,_=_reconcile(reader.read_run_ledgers(root),copy_events=False)
    for row in rows:
        kind=row["kind"]
        if kind=="test.waits":
            c[category,kind]+=1
            by_op=row.get("by_op",{})
            for name in ("wait_for_ws","wait_for_request","wait_for_response"):
                if name in by_op:
                    c[category,name]+=by_op[name]["n"]
                    if name=="wait_for_ws":print(i,by_op[name])
        if "websocket" in kind:c[category,kind]+=1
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
from testence.engine.ws_match import _DECODE, _unique, _invalid_constant
from time import perf_counter_ns
from statistics import median
import hashlib
def before(txt):
    return json.loads(txt,object_pairs_hook=_unique,parse_constant=_invalid_constant)
def digest(txts,read):
    h=hashlib.sha256()
    for txt in txts:
        h.update(json.dumps(read(txt),ensure_ascii=False,separators=(",",":"),allow_nan=False).encode())
        h.update(b"\n")
    return h.hexdigest()
for roots in groups:
    total=large=0
    data=[]
    for root in roots:
        for path in sorted(root.glob("run*.jsonl")):
            for raw in path.read_bytes().split(b"\n"):
                line=raw.rstrip(b"\r")
                if not line: continue
                total+=1
                if len(line)>8192:large+=1
                else:data.append(line.decode("utf-8"))
    sample=data[::max(1,len(data)//5000)][:5000]
    h=digest(data,before)
    assert h==digest(data,_DECODE)
    print(total,large,len(sample),h,flush=True)
    results=[[],[]]
    for i in range(-1,10):
        for v in (i%2,1-i%2):
            read=(before,_DECODE)[v]
            t=perf_counter_ns()
            for item in sample:read(item)
            elapsed=round((perf_counter_ns()-t)/1e6,3)
            if i>=0:results[v].append(elapsed)
    print(results,list(map(median,results)),sum(a>b for a,b in zip(*results)),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_ws_delivery.py").read_text(encoding="utf-8"))
sets={s.targets[0].id:s.value.elts for s in node.body if isinstance(s,ast.Assign) and isinstance(s.value,ast.Tuple)}
print(sum(math.prod(len(sets[d.args[1].id] if isinstance(d.args[1],ast.Name) else d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/playwright_cdp.py","src/testence/engine/protocol.py","src/testence/engine/ws_match.py","tests/test_ws_delivery.py","tests/test_timing_network.py","bench/ws_wait_latency.py")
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
$lab="$z/s514-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_ws_delivery.py tests/test_ws_match.py tests/test_ws_gate.py tests/test_timing_network.py tests/test_condition_waits.py tests/test_mcp.py tests/test_release_corpus.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'WebSocket controls'}
    & $tv -B -m bench.ws_wait_latency --repeats 30 --budget 120 --output "$lab/ws.json" *> "$lab/ws.log"
    if($LASTEXITCODE){throw 'WebSocket latency'}
    $ws=Get-Content "$lab/ws.json" -Raw | ConvertFrom-Json
    if(-not $ws.ok -or $ws.ws_waits.failed -ne 30 -or $ws.ws_waits.ok -ne 60){throw 'wait outcomes'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
