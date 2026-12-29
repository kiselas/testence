# S8-527 · Equal operation counts can hide different outcomes

28 December 2026 on Windows 11 and CPython 3.13.11. Testence branch
`codex/outcome-scopes`, parent `9bee712dea8cb3775b6379c1ea9c797bd883fdcf`.
Synthetic NextDish `135437be8b459b826ef19cc776fbc177b5686580`, Playwright
1.62.0, Chromium Headless Shell. Offline report change. No application,
replay, plan, assertion credit, CI/CD or release changes.

## Gap and scope

[Ownership checks](timing-owners.md) tied a summary to a single worker
attempt. The operations digest included only expect, click and fill counts.
A failure moved between variants or an extra settle could escape that
comparison. Counts of returned engine calls also cannot distinguish a
successful grouped read that found a mismatch from one that matched.

[Workload comparison](../../../../src/testence/timing_workload.py) now
uses the [timing reader](../../../../src/testence/timing_waits.py) to
validate outcome partitions, counts and durations. For each variant it
sorts non-network operations by original label inside the digest. Include
total and failed calls, plus any recorded condition counts on
observe_together and expect_table. A different duration alone can still
be compared. Explicit unknown outcomes or invalid partitions withhold
the wall percentage. Network waits keep their own digest and diagnostics.
User labels stay out of the report. Rebuild both sides from the journals.

Groups lacking outcomes have a distinct representation. A legacy direct
writer with only count and time pairs and no totals or top samples stays
in its own category. Never infer zero failures from missing outcomes.
If both sides lack the same detail, analysis is limited to the recorded
counts. Calls absent from both summaries cannot be recovered. The five
slowest waits remain a separate check. This change cannot prove a UI
result or an independent observation.

[Timing load](../../../../src/testence/timing.py) passes decoded outcomes
by event object identity within one live reconciled list. The consumer
pops at most once and accumulates into the same node on reruns, keeping
damage sticky. No reuse across snapshots or names. A [mixed network
summary](../../../../src/testence/timing_network.py) shares validation.
The common success-only group avoids iterating a singleton dictionary.
All groups still check the recorded count and duration against the parts.

## Evidence

181 sanitized archives yielded 2,439 summaries and 10,681 operation
groups. 10,484 groups were entirely successful, 189 entirely failed and
eight mixed. All 197 failed engine calls were expect_text. Of the 22,821
calls, 5,905 successful calls lay outside the old operation families and
the network checks. The archives contain no legacy or unknown outcomes.

97 workload dictionaries were identical. In 84 only the operations
digest changed. Of 16,290 comparisons, 11,610 stayed different and
4,679 stayed equal on that digest. One formerly equal pair diverged.
The synthetic demo `r-acceptance-negative-control` had a successful
settle missing from `r-acceptance-healthy`. The two already had issues
that withheld the wall percentage. No previously distinct pair merged.
The archive demonstrates the extra call. Testing a relocated failure
with unchanged totals remains pending.

Full reports built with reuse matched forced re-reading exactly for the
[eight principal archives](timing-dispatch.md). Parent reports matched
after replacing the operations digest. The two four-worker archives
`r-20261225-202752-a55b62` and `r-20261225-202943-b3043e` have four failed
engine calls each. All six NextDish modules y through ad have zero failed
engine calls and four violated cases each. Latest `s8295-chad-pairedcss`
retains CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.
A returned call and a verified requirement are separate results.

## Cost and decision

For the isolated reader over all 2,439 saved summaries, six ABBA cycles
per process gave 77.991 → 73.902 ms and 77.005 → 74.771 ms. The combined
outcome report was identical. One ordering in process two regressed
4.3%. Treat the 2.9–5.2% lower medians as tentative.

The full in-memory projection includes workload, timing and profiling.
It excludes disk reads, reconciliation and raw shard inventory. Three
cycles of parent, current, forced re-read, forced re-read, current, parent.
Median ms for the entire group, six observations per mode. GC disabled
inside the timed region. The forced re-read column measures the same new
validation with no transfer of the decoded event.

| Archives | Process | Parent | Current | Forced re-read |
|---|---:|---:|---:|---:|
| Two runs of 1,000 cases | 1 | 737.263 | 742.243 | 806.254 |
| Two runs of 1,000 cases | 2 | 635.292 | 650.661 | 741.721 |
| Six NextDish modules | 1 | 582.352 | 605.909 | 610.307 |
| Six NextDish modules | 2 | 557.819 | 559.789 | 596.267 |

With the new guard, reuse halves observe calls from 4,000 to 2,000 and
288 to 144. The parent did 2,000 and 144 respectively because it did
less validation. Relative to the parent the new full projection costs
0.4–4.0% more by these medians. Order effects are visible. Keep the
stronger guard. No browser speedup is claimed. Next inspect opportunities
to avoid building temporary counters during validation and measure peak
memory for the transfer alongside the elapsed cost.

## Reproduce from the worktree

Ruff checked 608 project files. Mypy passed on 163 source files and
five changed files with body checks. The [71 controls](../../../../tests/test_timing_outcome_comparison.py)
are counted statically. Pytest and the SPA gate are pending under device
policy. No new run ID. The second block below includes the pair inspection
performed separately during development. Run the reader and projection
blocks in fresh processes twice.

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
from testence.timing_waits import WaitOutcomes, OPERATIONS
from testence.timing_network import NETWORK_WAITS
families=Counter(); labels=Counter(); measures=Counter()
patterns=Counter()
for root in all_roots:
    events,_=_reconcile(reader.read_run_ledgers(root),copy_events=False)
    for e in events:
        if e["kind"]!="test.waits":continue
        outcome=WaitOutcomes()
        outcome.observe(e)
        assert not outcome.invalid
        for op,group in e["by_op"].items():
            safe=op if op in OPERATIONS else "other"
            name=("network" if op in NETWORK_WAITS else "compared" if op.startswith("expect_") or op in ("click","fill","click(fast)","fill(fast)") else "untracked")
            labels[safe]+=group["n"]
            for key,part in group.get("outcomes",{"legacy":group}).items():
                measures[name,key]+=part["n"]
                if key!="ok":families[safe,key]+=part["n"]
            patterns[tuple(sorted(group.get("outcomes",{})))]+=1
print(patterns,measures)
print(families.most_common(24))
print(labels.most_common(32))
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
from testence.evidence.reconcile import _reconcile
from testence import timing_workload as new
from testence.timing_waits import WaitOutcomes
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
old=prior("timing_workload","9bee712")
waits_before=prior("timing_waits","9bee712")
previous=sys.modules["testence.timing_waits"]
try:
    sys.modules["testence.timing_waits"]=waits_before
    old.NetworkWorkload=prior("timing_network","9bee712").NetworkWorkload
    baseline=prior("timing","9bee712")
finally:
    sys.modules["testence.timing_waits"]=previous
def project(root,events,ends,shards,mode):
    if mode==0:
        return baseline._from_reconciled(root,events,ends,workload=old.describe_shards(shards,events))
    decoded={} if mode==1 else None
    work=new.describe_shards(shards,events,_decoded=decoded)
    return timing._from_reconciled(root,events,ends,workload=work,_decoded=decoded)
changes=Counter()
records=[]
for root in all_roots:
    raw=reader.read_run_ledgers(root)
    shards=new.ShardSummary()
    ev,ends=_reconcile(raw,copy_events=False,observe=shards.observe)
    a=old.describe_shards(shards,ev)
    b=new.describe_shards(shards,ev)
    records.append((a["operations"],b["operations"]))
    changes[tuple(k for k in a if a[k]!=b[k])]+=1
    compare(dict(a,operations=b["operations"]),b,"work")
    if root not in paths[:8]:continue
    before=project(root,ev,ends,shards,0)
    after=project(root,ev,ends,shards,1)
    direct=project(root,ev,ends,shards,2)
    compare(direct,after,"reuse")
    before["workload"]["operations"]=after["workload"]["operations"]
    compare(before,after,"all")
    print(root.name,after["wait_outcomes"]["failed"]["n"],after["workload"]["issues"])
print(changes)
print(Counter((a==c,b==d) for i,(a,b) in enumerate(records) for c,d in records[:i]))
for i,(a,b) in enumerate(records):
    for j,(c,d) in enumerate(records[:i]):
        if a!=c or b==d:continue
        print(i,j)
        for k in (i,j):
            root=all_roots[k]
            print(root.name,root.parent.parent.name)
            raw=reader.read_run_ledgers(root)
            ev,ends=_reconcile(raw,copy_events=True)
            print(new.describe(raw,ev)["issues"])
            states=Counter()
            from testence.timing_waits import OPERATIONS
            for e in ev:
                if e['kind']!='test.waits':continue
                for name,group in e['by_op'].items():
                    label=name if name in OPERATIONS else 'other'
                    for key,v in group['outcomes'].items():
                        states[(label,key)]+=v["n"]
            print(states.most_common(24))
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
from testence.evidence.reconcile import _reconcile
from testence.timing_waits import WaitOutcomes, OPERATIONS
from testence.timing_network import NETWORK_WAITS
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
old=prior("timing_waits","9bee712")
from testence.timing_waits import wait_row
from time import perf_counter_ns
from statistics import median
import gc
samples=[]
for root in all_roots:
    for event in reader.read_run_ledgers(root):
        if event["kind"]=="test.waits":samples.append(event)
def read(cls):
    for e in samples:
        one=cls()
        one.observe(e)
        assert not one.invalid
for cls in (old.WaitOutcomes,WaitOutcomes):
    row=cls()
    for e in samples:row.observe(e)
    if cls is WaitOutcomes:compare(prior_result,wait_row([row],complete=True),"all")
    else:prior_result=old.wait_row([row],complete=True)
times=[[],[]]
gc.collect()
gc.disable()
try:
    for i in range(6):
        for j in (0,1,1,0):
            cls=(old.WaitOutcomes,WaitOutcomes)[j]
            t=perf_counter_ns()
            read(cls)
            times[j].append((perf_counter_ns()-t)/1e6)
finally:gc.enable()
print(len(samples),*[round(median(t),3) for t in times])
print("ratios",*[round(median([a/b for a,b in zip(times[1][k::2],times[0][k::2])]),3) for k in (0,1)])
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
from testence import timing_workload as new
from testence.timing_waits import WaitOutcomes
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
old=prior("timing_workload","9bee712")
waits_before=prior("timing_waits","9bee712")
previous=sys.modules["testence.timing_waits"]
try:
    sys.modules["testence.timing_waits"]=waits_before
    old.NetworkWorkload=prior("timing_network","9bee712").NetworkWorkload
    baseline=prior("timing","9bee712")
finally:
    sys.modules["testence.timing_waits"]=previous
def project(root,events,ends,shards,mode):
    if mode==0:
        return baseline._from_reconciled(root,events,ends,workload=old.describe_shards(shards,events))
    decoded={} if mode==1 else None
    work=new.describe_shards(shards,events,_decoded=decoded)
    return timing._from_reconciled(root,events,ends,workload=work,_decoded=decoded)
from time import perf_counter_ns
from statistics import median
import gc
for group in groups:
    jobs=[]
    tally=[0]
    observe=WaitOutcomes.observe
    observe_prior=waits_before.WaitOutcomes.observe
    def counted(self,event):
        tally[0]+=1
        return (observe if type(self) is WaitOutcomes else observe_prior)(self,event)
    for root in group:
        shards=new.ShardSummary()
        ev,ends=_reconcile(reader.read_run_ledgers(root),copy_events=False,observe=shards.observe)
        jobs.append((root,ev,ends,shards))
    try:
        waits_before.WaitOutcomes.observe=WaitOutcomes.observe=counted
        for mode in (0,1,2):
            tally[0]=0
            for job in jobs:project(*job,mode)
            print("reads",mode,tally[0])
    finally:
        WaitOutcomes.observe=observe
        waits_before.WaitOutcomes.observe=observe_prior
    times=[[],[],[]]
    gc.collect()
    gc.disable()
    try:
        for i in range(3):
            for mode in (0,1,2,2,1,0):
                t=perf_counter_ns()
                for job in jobs:project(*job,mode)
                times[mode].append((perf_counter_ns()-t)/1e6)
    finally:gc.enable()
    print("ms",*[round(median(t),3) for t in times])
    for m in (0,2):
        print("ratios",m,*[round(median([a/b for a,b in zip(times[1][k::2],times[m][k::2])]),3) for k in (0,1)])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_timing_outcome_comparison.py").read_text(encoding="utf-8"))
sets={s.targets[0].id:s.value.elts for s in node.body if isinstance(s,ast.Assign) and isinstance(s.value,(ast.List,ast.Tuple))}
print(sum(math.prod(len(sets[d.args[1].id] if isinstance(d.args[1],ast.Name) else d.args[1].elts) for d in f.decorator_list if isinstance(d,ast.Call)) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/timing.py","src/testence/timing_waits.py","src/testence/timing_workload.py","src/testence/timing_network.py","tests/test_timing_outcome_comparison.py")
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

## Next serial proof on an authorized interactive host

Confirm swapped outcomes, legacy comparisons, damaged totals, network
isolation, combined reads, reruns, existing timing readers, the SPA gate,
full regression and examples. Logs go in outputs/s8155-20261221/s527-<id>.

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
$lab="$z/s527-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_timing_outcome_comparison.py tests/test_timing_peaks.py tests/test_timing_owners.py tests/test_timing_network.py tests/test_timing_dispatch.py tests/test_workload_projection.py tests/test_timing_contexts.py tests/test_timing_pairs.py tests/test_timing_aggregate.py tests/test_timing_identities.py tests/test_timing_workload.py tests/test_timing_groups.py tests/test_timing_changes.py tests/test_timing_selection.py tests/test_profiling.py --durations=40 --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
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
