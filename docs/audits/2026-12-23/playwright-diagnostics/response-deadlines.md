# S8-515 · A late HTTP result cannot confirm a reviewed write

28 December 2026 on Windows 11, CPython 3.13.11 and Playwright 1.62.0.
Testence `codex/outcome-scopes`, parent
`932a83c685ca4723a61c8289d4ee74363ded9f13`. Same sanitized
[archive set and run IDs](profile-groups.md), NextDish revision
`135437be8b459b826ef19cc776fbc177b5686580`. No app, scenario, CI,
driver interval or release changes.

## Finding and decision

Two independent code paths could accept an unconfirmed response.

1. The [Playwright wait](../../../../src/testence/engine/playwright_cdp.py)
   returned on a matching status before checking the clock. A slow driver
   turn or even a slow predicate on an already buffered request could
   overrun the budget. The timer now includes deferred page preparation.
   A status must be available and the predicate accepted by the inclusive
   deadline. The response callback still publishes status after eligible
   body capture. A synchronous callback already in progress may return late.
   The guard rejects that success and records actual elapsed time.
2. [PersistenceTracker](../../../../src/testence/persistence.py) ignored
   the wait result. A status update on the original object could rescue a
   timeout. Counting matching rows alone also let another object take its
   place. Require the exact returned object at the original position, one
   matching write inside the click and no duplicate through the last scan.
   Reject an invalid interval, truncated window, capture loss, ambiguous
   mock or failure metadata and invalid status types before emitting
   persistence.write. A fresh read and the reviewed UI result remain required.

The response scan now iterates previously selected live records and then
new arrivals without creating a generator per turn. Both limits are fixed
before calling a predicate. URL and method filtering still happens once per
record. Pending status, body and predicate results are revisited. A lost
request with no timely result still makes evidence unknown. No change to
the negative request observation window, action count or timeout defaults.
For the [WebSocket wait](ws-delivery.md), a complete captured frame already
has a timestamp. An HTTP duration ends before body capture and cannot
establish when response identity was confirmed.

## Evidence and limits

Across 181 directories, the smaller archives had 27 network summaries
with 29 mutations in total. That set includes 19 persistence.write
events and 18 successful response waits totaling 1,134.6 ms. These
aggregates cannot locate the predicate relative to its deadline. None
of the 144 NextDish summaries include a Testence response wait. Last
archive `s8295-chad-pairedcss` retains CORE-455 s131, CORE-463 s45,
CORE-458 s82 and CORE-464 s142. No claim that these cases hit either bug.

For each of 1,224 NextDish mutation rows, projected method and sanitized
path from its test into the two fields used for lookup. Compared the
parent list comprehension and position check with the new index scan.
Both used preloaded rows and a precomputed path. The full window spans the
whole test. A second calculation starts at each row, places the stop just
after it and still checks the suffix for duplicates. These are analytical
windows. Grouped paths can collapse different IDs and the stored events
do not establish the live click boundaries. The same label occurring twice
does not by itself prove a double submission.

All 2,448 position or rejection results matched. One warm pair and 12
alternating measured pairs in each of two fresh processes, reversing the
order for the second. Each sample averages ten passes. Median milliseconds
per 1,224 lookups, excluding driver, log acquisition and oracle reads.

| Window | Rejected | Parent A | New A | Parent B | New B |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full test | 624 | 3.5012 | 2.09735 | 3.1302 | 1.77695 |
| Per row and suffix | 522 | 2.59885 | 1.5782 | 2.38955 | 1.4030 |

The new scan was faster in all 48 pairs. No browser or suite gain inferred.
The [NextDish event clock](network-comparison.md) covers a different path.

## Verification and handoff

The [39 new controls](../../../../tests/test_response_deadlines.py) by
static expansion include before, exactly at and after deadline, interleaved
arrivals, capture loss, a single DSL action and a status change after timeout.
The [older adapter fixture](../../../../tests/test_persistence.py) now
returns the captured object on success, in line with the Engine contract.
Its original outcome assertions remain. A separate control rejects None
with a successful status. Ruff format and lint passed across src, tests,
bench, scripts and examples. Mypy passed on src and scripts and the five
changed Python files. Primary laptop background limits leave pytest, live
SPA and persistence checks pending. No new run ID. Compare single POST,
visible result, fresh read and whole path latency before any polling change.

### Offline reproduction on the archived host from the worktree root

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
fields=collections.Counter()
for i,root in enumerate(all_roots):
    category="scale" if i<2 else "NextDish" if i<8 else "other"
    rows,_=_reconcile(reader.read_run_ledgers(root),copy_events=False)
    for row in rows:
        kind=row["kind"]
        if kind in ("net","persistence.write","persistence.read"):
            c[category,kind]+=1
            if kind=="net":
                w=row.get("mutations",[])
                c[category,"writes"]+=len(w)
                for entry in w:
                    fields[tuple(sorted(entry))]+=1
                    if type(entry.get("path")) is str and type(entry.get("method")) is str:
                        c[category,"unique" if sum(x.get('method')==entry["method"] and x.get('path')==entry["path"] for x in w)==1 else "repeat"]+=1
        if kind=="test.waits" and "wait_for_response" in row.get("by_op",{}):
            metrics=row["by_op"]["wait_for_response"]
            c[category,"response_ms"]+=metrics["ms"]
            for key,counts in metrics["outcomes"].items():c[category,key]+=counts["n"]
print(c)
print(fields.most_common(5))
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
from testence.persistence import _write_position
from testence.evidence import reader
from testence.evidence.reconcile import _reconcile
from types import SimpleNamespace
from time import perf_counter_ns
from statistics import median
import subprocess, ast, textwrap
parent="932a83c685ca4723a61c8289d4ee74363ded9f13"
src=subprocess.check_output(["git","show",parent+":src/testence/persistence.py"]).decode()
part=src[src.index("        matching = [",src.index("    def begin(")):].split("        if pending_ms")[0]
assert "matching[0][0] >= stop" in part
exec("def original(rows,mark,stop,method,endpoint):\n"+part.split("            return ReadGuard(")[0].replace("engine.network_log()","rows").replace("rule.method","method").replace("self.base + rule.write","endpoint")+"            return None\n        return matching[0][0]")
def project(entries):
    return [SimpleNamespace(method=r["method"],url=r["path"]) for r in entries]
batches=[[],[]]
for roots in groups:
    for root in roots:
        rows,_=_reconcile(reader.read_run_ledgers(root),copy_events=False)
        for e in rows:
            if e.get("kind")!="net":continue
            entries=project(e["mutations"])
            for i,record in enumerate(entries):
                for batch,first,stop in zip(batches,(0,i),(len(entries),i+1),strict=True):
                    batch.append((entries,first,stop,record.method,record.url))
for batch in batches:
    controls=[original(*row) for row in batch]
    assert controls==[_write_position(*row) for row in batch]
    print(len(batch),controls.count(None),flush=True)
    times=[[],[]]
    for i in range(-1,12):
        for v in (i%2,1-i%2):
            read=(original,_write_position)[v]
            start=perf_counter_ns()
            for _ in range(10):
                out=[read(*row) for row in batch]
            elapsed=round((perf_counter_ns()-start)/1e7,4)
            assert out==controls
            if i>=0:times[v].append(elapsed)
    print(times,list(map(median,times)),sum(a>b for a,b in zip(*times)))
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
from testence.persistence import _write_position
from testence.evidence import reader
from testence.evidence.reconcile import _reconcile
from types import SimpleNamespace
from time import perf_counter_ns
from statistics import median
import subprocess, ast, textwrap
parent="932a83c685ca4723a61c8289d4ee74363ded9f13"
src=subprocess.check_output(["git","show",parent+":src/testence/persistence.py"]).decode()
part=src[src.index("        matching = [",src.index("    def begin(")):].split("        if pending_ms")[0]
assert "matching[0][0] >= stop" in part
exec("def original(rows,mark,stop,method,endpoint):\n"+part.split("            return ReadGuard(")[0].replace("engine.network_log()","rows").replace("rule.method","method").replace("self.base + rule.write","endpoint")+"            return None\n        return matching[0][0]")
def project(entries):
    return [SimpleNamespace(method=r["method"],url=r["path"]) for r in entries]
batches=[[],[]]
for roots in groups:
    for root in roots:
        rows,_=_reconcile(reader.read_run_ledgers(root),copy_events=False)
        for e in rows:
            if e.get("kind")!="net":continue
            entries=project(e["mutations"])
            for i,record in enumerate(entries):
                for batch,first,stop in zip(batches,(0,i),(len(entries),i+1),strict=True):
                    batch.append((entries,first,stop,record.method,record.url))
for batch in reversed(batches):
    controls=[original(*row) for row in batch]
    assert controls==[_write_position(*row) for row in batch]
    print(len(batch),controls.count(None),flush=True)
    times=[[],[]]
    for i in range(-1,12):
        for v in (1-i%2,i%2):
            read=(original,_write_position)[v]
            start=perf_counter_ns()
            for _ in range(10):
                out=[read(*row) for row in batch]
            elapsed=round((perf_counter_ns()-start)/1e7,4)
            assert out==controls
            if i>=0:times[v].append(elapsed)
    print(times,list(map(median,times)),sum(a>b for a,b in zip(*times)))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_response_deadlines.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/playwright_cdp.py","src/testence/engine/protocol.py","src/testence/persistence.py","tests/test_persistence.py","tests/test_response_deadlines.py")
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
$lab="$z/s515-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_response_deadlines.py tests/test_network_candidates.py tests/test_speed.py tests/test_network_window.py tests/test_expect_request_and_auth_export.py tests/test_save_and_verify.py tests/test_delete_oracle.py tests/test_expected_state.py tests/test_route_mocking.py tests/test_debug_cycle.py tests/test_persistence.py tests/test_parallel_evidence.py tests/test_release_corpus.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'response controls'}
    & $tv -B -u bench/spa_latency.py *> "$lab/spa.log"
    if($LASTEXITCODE){throw 'SPA latency'}
    & $tv -B -u bench/persistence_proof.py --group all --out "$lab/persistence" *> "$lab/persistence.log"
    if($LASTEXITCODE){throw 'persistence'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
