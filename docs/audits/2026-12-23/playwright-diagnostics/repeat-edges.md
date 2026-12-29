# S8-513 · Keep weakened actions out of repeat cost estimates

28 December 2026 on Windows 11, CPython 3.13.11 and Playwright Python 1.62.0.
Testence `codex/outcome-scopes`, parent
`82ee76d7fbd72e2e46c70c7282e7c3ab8365200f`. Same sanitized Chromium
[archive set and run IDs](profile-groups.md), NextDish revision
`135437be8b459b826ef19cc776fbc177b5686580`.

## Why this matters

The previous [repeat observer](../../../../src/testence/_repeated_steps.py)
could combine a click that skipped actionability checks with a regular click
under one label. It checked the closing method alone except for select.
A different opening method could therefore contribute time to the wrong
group. This was a code finding. None of the archived inputs reproduced it.

Check weakening metadata at either boundary using the same acceptance rule
as assurance. Require nonblank method strings when operations are present.
Keep wrappers without an operation eligible. Separate historical end-only
methods from methods confirmed at both ends. Retain the select mode rule,
capacity, sample privacy and ordering. An excluded successful pair counts
once in omitted_steps and still contributes to general timing. Failed steps
do not count as successful omissions. This diagnostic cannot award proof,
change UI execution or establish that a step can safely be removed.

## Evidence

All 23,033 successful pairs observed at the repeat observer were strict
under the recorded flags. Both methods matched for 14,752 pairs and both
were absent for 8,281. No malformed pairs or omissions observed. Compared
typed reports, rendered text and all repeat rows up to capacity against
the parent on 107,639 logical events in 181 directories.

| Batch | Events | Repeat groups | Samples in groups | Omissions |
| --- | ---: | ---: | ---: | ---: |
| 2 × 1,000 tests | 54,086 | 6 | 5,992 | 0 |
| 6 × NextDish | 42,894 | 1,554 | 12,186 | 0 |
| 173 other archives | 10,659 | 84 | 340 | 0 |

All matched. No new browser run, CI, application changes or release. The last
NextDish archive still records CORE-455 s131, CORE-463 s45, CORE-458 s82 and
CORE-464 s142. The new [29 regression cases](../../../../tests/test_repeat_edges.py)
exercise the missing negative examples, capacity, redaction, end-only methods
and retained individual costs. Count from static expansion. Ruff format,
lint and both mypy checks passed. Pytest and the live checks are pending
under the primary laptop's background work limits.

### Cost on preloaded data

One warm pair followed by 16 alternating pairs for the observer alone,
including failures and top 15 rows. The initial implementation increased
paired median time by 5.35 and 10.15 ms for the two batches. The final code
reuses a compiled worker pattern, skips missing metadata and only updates
the maximum when needed.

| Batch | Calls | Parent median ms | Candidate median ms | Median paired delta ms |
| --- | ---: | ---: | ---: | ---: |
| Scale | 8,000 | 37.46 | 35.22 | −1.45 |
| NextDish | 14,700 | 74.43 | 78.89 | +3.98 |

The full timing projection with text and a second result at capacity took
488.12 → 458.63 ms and 348.47 → 346.07 ms by median in six alternating
pairs after warm-up. Individual large-batch times spanned 437–832 ms.
Treat these as noisy diagnostics. No claim of faster execution. The
remaining cost on the NextDish batch buys separation of strict actions.

### Reproduce on the archived host from the worktree root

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

from testence._repeated_steps import RepeatedSteps
from testence.assurance import strict_step_edge
from testence.profiling import summarize
from testence.evidence.reconcile import _reconcile
c=collections.Counter()
class Inspect(RepeatedSteps):
    def add(self,start,end,self_ms):
        if end.get("status")!="ok":return
        a,b=start.get("operation"),end.get("operation")
        op=lambda x: x.get("method") if isinstance(x,dict) else None
        form=lambda r:"absent" if "operation" not in r else "method" if op(r["operation"]) else "unknown"
        strict=strict_step_edge(start) and strict_step_edge(end)
        c[category,form(start),form(end),op(a)==op(b),strict]+=1
        super().add(start,end,self_ms)
for i,root in enumerate(all_roots):
    category="scale" if i<2 else "NextDish" if i<8 else "other"
    rows,_=_reconcile(reader.read_run_ledgers(root),copy_events=False)
    r=Inspect()
    summarize(rows,repeated=r)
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

from testence._repeated_steps import RepeatedSteps
from testence.evidence.reconcile import _reconcile
from time import perf_counter_ns
from statistics import median
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
old=prior("_repeated_steps","82ee76d7fbd72e2e46c70c7282e7c3ab8365200f")
classes=(old.RepeatedSteps,RepeatedSteps)
from testence.profiling import summarize
class Extract(RepeatedSteps):
    def add(self,start,end,self_ms):
        pairs.append((start,end,self_ms))
def project(inputs,cls):
    for items in inputs:
        observer=cls()
        for start,end,ms in items:
            observer.add(start,end,ms)
        observer.result(15)
for batch in groups:
    inputs=[]
    for root in batch:
        rows,ends=_reconcile(reader.read_run_ledgers(root),copy_events=False)
        pairs=[]
        summarize(rows,repeated=Extract())
        inputs.append(pairs)
    times=[[],[]]
    for i in range(-1,16):
        for v in (i%2,1-i%2):
            start=perf_counter_ns()
            project(inputs,classes[v])
            elapsed=round((perf_counter_ns()-start)/1e6,3)
            if i>=0:times[v].append(elapsed)
    print(sum(map(len,inputs)),list(map(median,times)),median([b-a for a,b in zip(*times)]),times)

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

from testence._repeated_steps import RepeatedSteps
from testence.evidence.reconcile import _reconcile
from time import perf_counter_ns
from statistics import median
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
old=prior("_repeated_steps","82ee76d7fbd72e2e46c70c7282e7c3ab8365200f")
classes=(old.RepeatedSteps,RepeatedSteps)
batches=[[],[]]
total=collections.Counter()
def project(inp,cls):
    root,rows,ends=inp
    r=cls()
    report=timing._from_reconciled(root,rows,ends,_repeated=r)
    return report,timing.render(report),r.result(4096)
for i,root in enumerate(all_roots):
    rows,ends=_reconcile(reader.read_run_ledgers(root),copy_events=False)
    inp=root,rows,ends
    a,b=[project(inp,cls) for cls in classes]
    compare(a,b,"complete")
    repeat=b[2]
    category="scale" if i<2 else "NextDish" if i<8 else "other"
    total[category,"events"]+=len(rows)
    total[category,"groups"]+=repeat["groups"]
    total[category,"omitted"]+=repeat["omitted_steps"]
    total[category,"samples"]+=sum(r["count"] for r in repeat["rows"])
    if i<8:batches[int(i>=2)].append(inp)
print(total,flush=True)
for batch in batches:
    times=[[],[]]
    for i in range(-1,6):
        for v in (i%2,1-i%2):
            start=perf_counter_ns()
            for item in batch:project(item,classes[v])
            elapsed=round((perf_counter_ns()-start)/1e6,2)
            if i>=0:times[v].append(elapsed)
    print(len(batch),times,list(map(median,times)),flush=True)

'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_repeat_edges.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/_repeated_steps.py","tests/test_repeat_edges.py")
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

### Next proof on an authorized interactive host

Run the mixed-evidence controls before the serial regression and examples.
Check a mixed click profile for two strict samples, one omitted fast action
and all three individual timings. Do not edit the NextDish scenario to
introduce a weakening.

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
$lab="$z/s513-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_repeat_edges.py tests/test_step_weakenings.py tests/test_timing_changes.py tests/test_profile_groups.py tests/test_profiling.py tests/test_profile_ranking.py tests/test_repeated_steps.py tests/test_ledger_pool.py tests/test_kernels.py tests/test_release_corpus.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'repeat controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
