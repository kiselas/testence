# S8-499 · Compare shared worker inventories before accepting coverage

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `5778925248da1b75d576c55072ea5d0dc97d7a70`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the application, browser actions, pytest scheduling, plans,
claim IDs, CI or release.

## A false success in the existing controls

In outputs/s8155-20261221/pytest-full365/test_invalid_worker_evidence_l0/bad,
gw0 and gw1 each declared three workers and collected the same two cases.
Both cases passed. The previous logical run reported passed, with no
integrity error. Its sibling good declared two workers and remains passed.
The stricter [variant comparison](../../../../tests/test_variant_comparison.py)
already refused bad evidence. The common projection used for reports
and direct review now also reports incomplete with load_workers.
These are archived framework controls, not findings about the NextDish product.

In the two four-worker archives r-20261225-202752-a55b62 and
r-20261225-202943-b3043e, all 8,000 inventory rows had typed identities,
node IDs in order, and identical metadata within each run. Each run had
1,000 final outcomes. Preserve the existing standalone-plan exception
when matching outcomes. Without resolving the collected project by its
declared plan and digest, a naive comparison flagged the healthy loadgroup
archive r-20261226-193017-2f2936. It retains all seven passes.

## Shared collection rules

The [reconciler](../../../../src/testence/evidence/reconcile.py) previously
combined inventories by maximum multiplicity. A worker missing a variant
could borrow its neighbour's selection when the shared outcomes covered
the union. Check the ordered project, case, variant and node tuples
before accepting that assumption. Keep every obligation for diagnosis
on disagreement. Identical inventories need only one counter. Do not
compare mutable presentation fields or require identical execution order.

| Code | Evidence issue |
| --- | --- |
| load_inventory | Ordered identities differ, including multiplicity |
| load_identity | A structured selection ID is missing, blank or has a non-string type |
| load_selection | Selected count, cases and ordered node IDs disagree |
| load_mode | Mixed shared modes or a missing distribution marker |
| load_count | Worker totals are not consistent positive integers |
| load_worker | Missing, duplicate or controller identity on a worker collection |
| load_workers | Inventory coverage does not match declared workers |
| load_owner | Terminal outcome from a worker without a collection |
| load_unexpected | Excess final outcome or outcome beyond the shared selection |

Scope covers load, loadscope, loadfile, loadgroup and worksteal.
A collector crash reported by the controller allows an additional complete
inventory. This checks counts and agreement, without claiming to establish
which specific worker inherited each item. Each-mode handoffs keep their
separate protocol. Direct historical events with no mode retain the
existing shared counts. Retries keep their own starts and proofs.
[UI review](../../../../src/testence/ui_policy.py) surfaces known codes
once per plan for the matching project. Unknown load codes become other.
No raw diagnostic text or user-controlled identifiers are echoed.

## Saved evidence

Combined the [90 previous folders](manifest-completion.md) with 94 local
pytest-full365 folders containing run-gw ledgers. Three overlapped.
Of 181 unique folders, 175 returned identical projections. Across all
107,760 input events only the logical run ends of the six rows below
changed. Preserved all previous case outcomes, aborts, omissions and
rerun totals. Reconciliation of each new projection was idempotent.

| Fixture or run | Previous status | Current status | Added diagnosis |
| --- | --- | --- | --- |
| test_invalid_worker_evidence_l0/bad | passed | incomplete | load_workers |
| test_invalid_worker_evidence_l1/bad | incomplete | incomplete | load_inventory |
| r-20261226-193756-909e21 | no_tests | incomplete | load_workers |
| r-20261226-194752-072aee | usage_error | incomplete | load_inventory |
| r-20261226-194819-7bdca4 | usage_error | incomplete | load_inventory |
| r-20261226-194535-2abe60 | incomplete | incomplete | load_workers plus existing manifest_shards |

In the two usage errors scheduling had already been blocked. In the
no_tests archive all workers crashed before collecting. The single-crash
run r-20261226-193910-7419a1 retained one pass and one abort. The restart
run r-20261226-193912-c8f05c retained three passes and one abort across
three collectors for two initial slots. Both stayed failed without new
integrity errors. The last [NextDish archive](poll_context.py)
s8295-chad-pairedcss retains 20 verified cases and violations at CORE-455
s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

## Reconciliation cost

Median of summed times per round for the public copy-preserving function.
Inputs were already decoded. First sample used one warm pair and eight
alternating measured pairs. The second sample reversed initial and group
order and disabled cyclic GC inside each measurement loop after a collection,
with two warm pairs and ten measured pairs. No change to production GC.

| Sample | Group | Parent ms | Candidate ms | Faster pairs |
| --- | --- | ---: | ---: | ---: |
| Normal GC | 2 × 1,000 cases | 426.955 | 427.625 | 3/8 |
| Normal GC | 6 × NextDish | 293.892 | 303.000 | 2/8 |
| Reverse first, GC disabled | 2 × 1,000 cases | 396.244 | 380.415 | 8/10 |
| Reverse first, GC disabled | 6 × NextDish | 281.340 | 275.105 | 9/10 |

The direction changed. No reliable speedup, slowdown or end-to-end
timing conclusion. The changed code is justified by the missed defect.
Next examine raw worker starts and terminal boundaries before they are
collapsed. Keep already merged runs and confirmed worker crashes distinct.

Ruff passed on 585 files, mypy on 162 source and four changed files
after annotating the optional selection. AST counted 37 new
[shared queue cases](../../../../tests/test_shared_inventory.py) and
one additional [UI plan control](../../../../tests/test_ui_policy.py)
was added. No live run ID. Execution of the new controls, the full suite
and Chromium remains pending under the primary laptop background policy.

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
from testence.evidence import reader
from testence.evidence.reconcile import _selection
stats=Counter()
patterns=Counter()
for root in paths+legacy:
    rows=reader.read_run_ledgers(root)
    starts=[e for e in rows if e["kind"]=="run.start"]
    ends=[e for e in rows if e["kind"]=="collection.end"]
    modes=tuple(sorted({str(e.get("xdist_dist")) for e in starts+ends}))
    patterns[modes,len(starts),len(ends)]+=1
    if not any(e.get("xdist_dist") for e in starts+ends):continue
    print(root.name,modes,[(e["worker"],e.get("xdist_workers"),e.get("selected"),e.get("errors"),e.get("deselected")) for e in ends])
    sequences=[]
    for e in ends:
        cases=e["cases"]
        seq=[_selection(c) for c in cases]
        sequences.append(seq)
        stats["records"]+=1
        stats["cases"]+=len(cases)
        stats["repeated"]+=len(cases)-len(set(seq))
        stats["aligned"]+=int([c.get("nodeid") for c in cases]==e["nodeids"])
        stats["typed"]+=sum(all(type(c.get(k)) is str and c[k].strip() for k in ("project_id","case_id","variant_id","nodeid")) for c in cases)
    stats["ordered"]+=int(all(s==sequences[0] for s in sequences))
    stats["metadata"]+=int(all(e["cases"]==ends[0]["cases"] for e in ends))
    finals=Counter(_selection(e) for e in rows if e["kind"]=="test.end" and not e.get("rerun"))
    stats["finals"]+=sum(finals.values())
    stats["covered"]+=int(bool(ends) and finals==Counter(sequences[0]))
print(patterns,stats)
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
from testence.evidence.reconcile import reconcile_events
from testence.evidence.reconcile import _selection
results=Counter()
for root in all_roots:
    rows=reader.read_run_ledgers(root)
    col=[e for e in rows if e["kind"]=="collection.end"]
    modes={e.get("xdist_dist") for e in rows if e["kind"] in ("collection.end","run.start")}
    if not any(mode and mode!="each" for mode in modes):continue
    ends=reconcile_events(rows)
    final=ends[-1]
    sel=[[ _selection(c) for c in e["cases"]] for e in col]
    declared={_selection(c):c for entry in col for c in entry["cases"]}
    obs=Counter(_selection(e,declared) for e in rows if e["kind"]=="test.end" and not e.get("rerun"))
    diff=bool(sel and any(s!=sel[0] for s in sel))
    count=bool(sel and obs-Counter(sel[0]))
    same=len({e["worker"] for e in col})==len(col)
    results[final["run_status"],diff,count,same]+=1
    if diff or count or not same or not sel or any(e["kind"]=="worker.crash" for e in rows):
        print(root.relative_to(base).parts[0],final["run_status"],[d["code"] for d in final.get("integrity_errors",[])],len(sel),diff,count,final["not_run"],final["aborted"],final["passed"])
print(results)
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
from testence.evidence import reconcile
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
old=prior("evidence/reconcile","5778925248da1b75d576c55072ea5d0dc97d7a70")
stats=Counter()
issues=Counter()
for root in all_roots:
    rows=reader.read_run_ledgers(root)
    previous=old.reconcile_events(rows)
    current=reconcile.reconcile_events(rows)
    final=current[-1]
    stats["events"]+=len(rows)
    stats["equal"]+=int(current==previous)
    stats["inputs"]+=1
    stats["status",final["run_status"]]+=1
    same=reconcile.reconcile_events(current)==current
    stats["idempotent"]+=int(same)
    if current!=previous:
        print(root.name,root.relative_to(base).parts[0],previous[-1]["run_status"],final["run_status"],[e["code"] for e in final.get("integrity_errors",[])],same)
        assert current[:-1]==previous[:-1]
        assert all(final[k]==previous[-1][k] for k in ("passed","failed","broken","aborted","not_run","skipped","reruns"))
print(stats)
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
from testence.evidence.reconcile import reconcile_events
for root in all_roots:
    if root not in roots or not root.relative_to(base).parts[0].startswith(("test_invalid_worker_evidence_l0","test_xdist_restart_keeps","test_worker_crash_cannot","test_parallel_debug_groups_pre","test_missing_shard_is_not_an_a")):
        continue
    rows=reader.read_run_ledgers(root)
    col=[e for e in rows if e["kind"]=="collection.end"]
    final=reconcile_events(rows)[-1]
    print(root.relative_to(base).parts[0],root.name,[(e["worker"],e.get("xdist_workers"),e.get("selected")) for e in col],final["run_status"],final["passed"],final["aborted"],final["not_run"],[e["code"] for e in final.get("integrity_errors",[])])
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
from testence.evidence import reconcile
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
old=prior("evidence/reconcile","5778925248da1b75d576c55072ea5d0dc97d7a70")
import time,statistics
for group in groups:
    loops=[[0.,0.] for _ in range(8)]
    for root in group:
        rows=reader.read_run_ledgers(root)
        assert old.reconcile_events(rows)==reconcile.reconcile_events(rows)
        for i in range(-1,len(loops)):
            for j in (i%2,1-i%2):
                run=(old,reconcile)[j]
                t=time.perf_counter_ns()
                result=run.reconcile_events(rows)
                elapsed=(time.perf_counter_ns()-t)/1e6
                if i>=0:loops[i][j]+=elapsed
                del result
    a,b=map(statistics.median,zip(*loops))
    print(len(group), round(a,3),round(b,3),round(100*(1-b/a),2),sum(x>y for x,y in loops),flush=True)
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
from testence.evidence import reconcile
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
old=prior("evidence/reconcile","5778925248da1b75d576c55072ea5d0dc97d7a70")
import time,statistics,gc
for group in reversed(groups):
    loops=[[0.,0.] for _ in range(10)]
    for root in group:
        rows=reader.read_run_ledgers(root)
        assert old.reconcile_events(rows)==reconcile.reconcile_events(rows)
        gc.collect()
        gc.disable()
        for i in range(-2,len(loops)):
            for j in (1-i%2,i%2):
                run=(old,reconcile)[j]
                t=time.perf_counter_ns()
                result=run.reconcile_events(rows)
                elapsed=(time.perf_counter_ns()-t)/1e6
                if i>=0:loops[i][j]+=elapsed
                del result
        gc.enable()
    a,b=map(statistics.median,zip(*loops))
    print(len(group), round(a,3),round(b,3),round(100*(1-b/a),2),sum(x>y for x,y in loops),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_shared_inventory.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/evidence/reconcile.py","src/testence/ui_policy.py","tests/test_shared_inventory.py","tests/test_ui_policy.py")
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

## Next serial proof on an authorized host

Use a fresh lab directory and one process at a time for live checks,
regression controls, full pytest and examples. Preserve the stage logs.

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
$lab="$z/s499-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_shared_inventory.py tests/test_ui_policy.py tests/test_reconcile_variants.py tests/test_each_evidence.py tests/test_each_handoff.py tests/test_worker_replacement.py tests/test_variant_collection.py tests/test_ui_interrupted_writes.py tests/test_pytest_lifecycle.py tests/test_plugin_opt_in.py tests/test_debug_cycle.py tests/test_retry_workers.py tests/test_manifest_completion.py tests/test_reader_provenance.py tests/test_serial_ledger.py tests/test_reader_snapshot.py tests/test_reader_order.py tests/test_reader_merge.py tests/test_metrics.py tests/test_run_projection.py tests/test_variant_comparison.py tests/test_comparison_merge.py tests/test_timing_workload.py tests/test_manifest_checkpoints.py tests/test_startup_cost.py tests/test_wire_encoding.py tests/test_evidence_durability.py tests/test_collection_redaction.py tests/test_report_warnings.py tests/test_target_info.py tests/test_export_many.py tests/test_diagnostic_sources.py tests/test_report_script_json.py tests/test_report.py tests/test_redaction_scalars.py tests/test_ledger_redaction.py tests/test_redaction_prefixes.py tests/test_evidence_leaks.py tests/test_evidence_filtering.py tests/test_wait_summary.py tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
