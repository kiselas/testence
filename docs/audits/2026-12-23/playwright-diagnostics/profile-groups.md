# S8-512 · Rank operation totals before formatting profile rows

28 December 2026 on Windows 11, CPython 3.13.11 and Playwright Python 1.62.0.
Testence `codex/outcome-scopes`, parent
`10efbbc248eb3c485e0ae296beec70d4272ec12f`. Sanitized synthetic archives
from [NextDish](step-sources.md) at `135437be8b459b826ef19cc776fbc177b5686580`
and [four-worker Chromium runs](scale.md). No change to the target, UI
actions, assertions, retention, CI or release.

## Decision and evidence

[Profiler](../../../../src/testence/profiling.py) accumulates a duration and count
per full test identity and operation. It rounds each addition as before.
Only the highest totals receive display labels and hints. Equal totals retain
first observation order regardless of count. Returned rows are snapshots,
so a later feed or a consumer modifying a row cannot edit previous reports.
Lifecycle notes are classified once. The limit affects display only.

Median milliseconds per batch, one warm pair and ten measured pairs alternating
order, including summary and rendering. Input was reconciled in memory. The
standalone profile excludes separate repeat and fingerprint analyses.

| Batch | Groups | Input | Parent | Candidate | Pairs faster |
| --- | ---: | --- | ---: | ---: | ---: |
| 2 × 1,000 tests | 6,008 | waits only | 30.615 | 22.700 | 9/10 |
| 2 × 1,000 tests | 6,008 | all events | 176.687 | 157.533 | 8/10 |
| 6 × NextDish | 1,146 | waits only | 2.8655 | 2.7655 | 8/10 |
| 6 × NextDish | 1,146 | all events | 133.2065 | 126.353 | 8/10 |

All samples retained, including a 276.548 ms parent waits sample. The
standalone profile took 10.84% and 5.15% less time respectively. Python
allocations traced during feed through one retained result on the first run
of each batch (current / peak bytes, inputs already loaded, no rendering)
were 823,532 / 964,336 → 454,260 / 485,184 and 43,560 / 47,880 →
23,632 / 24,008. These figures exclude process RSS and browser memory.

The first file-to-report pair favored the candidate on eight runs. A follow-up
with one candidate warm-up and BAAB ABBA order (A is parent) was mixed.
For `inspect_run(include_timing=True)` plus timing text, scale shell took
1,626.27 → 1,635.57 ms and NextDish ad took 374.46 → 360.70 ms by median.
No stable end-to-end gain established. No estimate for six hours of UI work.

### Discarded parser experiment

With cProfile enabled, ledger parsing took 1.875 s of 4.277 s on the first
large archive and 1.082 s of 2.424 s on the first two NextDish runs combined.
Profiler.feed took 0.432 s and 0.371 s. Instrumentation affects these times.
An in-memory parser variant reused ordered key layouts. Compact JSON matched
line-wise decoding on both files. After one warm pair, five rotations gave
medians of 160.44 → 171.32 ms for the largest worker (9,091,987 bytes) and
137.40 → 152.90 ms for NextDish y (10,106,845 bytes). Peak traced bytes
changed from 18,354,838 to 18,434,813 and from 19,378,678 to 19,261,393.
Kept the current parser. See [string reuse](ledger-strings.md).

## Verification and handoff

The archive comparison covered 107,639 logical events in 181 directories.
All 543 standalone summaries with text at limits 1, 3 and 15 matched the
parent. All 181 full timing dictionaries and rendered reports matched,
including repeat and fingerprint data. All eight main inspect reports
matched with types intact. Large runs `r-20261225-202752-a55b62` and
`r-20261225-202943-b3043e` each retained 996 verified and four violated.
NextDish `s8295-ch{y,z,aa,ab,ac,ad}-pairedcss` each retained 20 verified
and four violated. The last archive still has CORE-455 s131, CORE-463 s45,
CORE-458 s82 and CORE-464 s142. Archive locations are resolved below.
No new live run ID. No raw ledger copied into git.

[Regression cases](../../../../tests/test_profile_groups.py) cover ties,
late promotion, display collisions, rounding, invalid data and snapshot
isolation. Static expansion gives 29 cases. Ruff format and lint, mypy for
src and scripts and the changed files, and diff checks passed after annotating
the expected rows in the test. Pytest and live checks remain pending under
the primary laptop's background work policy. Next, audit which step pairs
qualify for repeated-step recommendations.

### Reproduce offline from the worktree root on the archived host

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
from testence.application import inspect_run
import cProfile,pstats
for pile in [[groups[0][0]],groups[1][:2]]:
    profile=cProfile.Profile()
    profile.enable()
    for root in pile:
        result=inspect_run(root,include_timing=True)
    profile.disable()
    print(result["tests"],result["assurance"])
    stats=pstats.Stats(profile).strip_dirs().sort_stats("time")
    stats.print_stats(18)
    stats.sort_stats("cumtime").print_stats(14)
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
from testence.kernels import reference
from time import perf_counter_ns
from statistics import median
import types
src=Path(reference.__file__).read_text()
pos=src.index("        if reuse:\n            _, shared")
candidate=types.ModuleType("testence.kernels.candidate")
candidate.__package__="testence.kernels"
def make(replacement):
    code=(src[:pos]+replacement+src[pos:]).replace("    share = pool.setdefault","    share = pool.setdefault\n    shapes={}")
    exec(compile(code,"candidate.py","exec"), candidate.__dict__)
    return candidate.parse_ledger
arms=[reference.parse_ledger,make("        if reuse and isinstance(event, dict) and len(event) <= 32:\n            shape = tuple(event)\n            skeleton = shapes.get(shape)\n            if skeleton is None and len(shapes)<64 and all(len(k)<=128 for k in shape):\n                keys = tuple(share(k,k) for k in shape)\n                strings = tuple(k for k in keys if k!=\"event_id\" and isinstance(event[k],str))\n                skeleton = (dict.fromkeys(_BINDING_KEYS+keys),strings)\n                shapes[keys] = skeleton\n            if skeleton is not None:\n                if len(pool)>=4096:pool.clear()\n                _, shared, mutable = reuse\n                template, strings = skeleton\n                complete = template.copy()\n                complete.update(shared)\n                for key in mutable:\n                    complete[key] = shared[key].copy()\n                complete.update(event)\n                for key in strings:\n                    value=complete[key]\n                    if isinstance(value,str) and len(value)<=256:\n                        complete[key]=share(value,value)\n                event=complete\n                if event.get(\"kind\") == \"test.start\":\n                    binding=_binding_prefix(event) if stop - start <= 65536 else None\n                elif event.get(\"kind\") == \"test.end\":\n                    binding=None\n                events.append(event)\n                continue\n")]
def encoded(values):
    return json.dumps(values,ensure_ascii=False,separators=(",",":")).encode()
for g in groups:
    file=max(g[0].glob("run*.jsonl"),key=lambda x:x.stat().st_size)
    data=file.read_bytes()
    base=encoded([json.loads(r) for r in data.split(b"\n") if r.strip()])
    times=[[] for _ in arms]
    for i in range(-1,5):
        for j in range(len(arms)):
            v=(i+j)%len(arms)
            start=perf_counter_ns()
            values=arms[v](data)
            elapsed=(perf_counter_ns()-start)/1e6
            if i>=0:times[v].append(round(elapsed,2))
            if i<0:assert encoded(values)==base
            del values
    print(len(data),times,list(map(median,times)))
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
from testence.kernels import reference
from time import perf_counter_ns
from statistics import median
import types
src=Path(reference.__file__).read_text()
pos=src.index("        if reuse:\n            _, shared")
candidate=types.ModuleType("testence.kernels.candidate")
candidate.__package__="testence.kernels"
def make(replacement):
    code=(src[:pos]+replacement+src[pos:]).replace("    share = pool.setdefault","    share = pool.setdefault\n    shapes={}")
    exec(compile(code,"candidate.py","exec"), candidate.__dict__)
    return candidate.parse_ledger
arms=[reference.parse_ledger,make("        if reuse and isinstance(event, dict) and len(event) <= 32:\n            shape = tuple(event)\n            skeleton = shapes.get(shape)\n            if skeleton is None and len(shapes)<64 and all(len(k)<=128 for k in shape):\n                keys = tuple(share(k,k) for k in shape)\n                strings = tuple(k for k in keys if k!=\"event_id\" and isinstance(event[k],str))\n                skeleton = (dict.fromkeys(_BINDING_KEYS+keys),strings)\n                shapes[keys] = skeleton\n            if skeleton is not None:\n                if len(pool)>=4096:pool.clear()\n                _, shared, mutable = reuse\n                template, strings = skeleton\n                complete = template.copy()\n                complete.update(shared)\n                for key in mutable:\n                    complete[key] = shared[key].copy()\n                complete.update(event)\n                for key in strings:\n                    value=complete[key]\n                    if isinstance(value,str) and len(value)<=256:\n                        complete[key]=share(value,value)\n                event=complete\n                if event.get(\"kind\") == \"test.start\":\n                    binding=_binding_prefix(event) if stop - start <= 65536 else None\n                elif event.get(\"kind\") == \"test.end\":\n                    binding=None\n                events.append(event)\n                continue\n")]
import tracemalloc
for g in groups:
    file=max(g[0].glob("run*.jsonl"),key=lambda x:x.stat().st_size)
    data=file.read_bytes()
    for arm in arms:
        tracemalloc.start()
        values=arm(data)
        print(len(values),tracemalloc.get_traced_memory(),flush=True)
        tracemalloc.stop()
        del values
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
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
from testence import profiling as new
from testence.evidence import reader
from testence.evidence.reconcile import _reconcile
from testence.timing_fingerprints import FingerprintReads
from testence._repeated_steps import RepeatedSteps
from time import perf_counter_ns
from statistics import median
import tracemalloc
old=prior("profiling","10efbbc248eb3c485e0ae296beec70d4272ec12f")
mods=(old,new)
def publish(mod,events,limit=15):
    summary=mod.summarize(events,limit=limit)
    return summary,mod.render(summary,top=limit)
for g in groups:
    events=[_reconcile(reader.read_run_ledgers(root),copy_events=False)[0] for root in g]
    gcost=[]
    for mode in ("waits","profile"):
        data=[[r for r in e if r.get("kind")=="test.waits"] for e in events] if mode=="waits" else events
        times=[[],[]]
        for i in range(-1,10):
            for v in (i%2,1-i%2):
                start=perf_counter_ns()
                result=[publish(mods[v],rows) for rows in data]
                ms=(perf_counter_ns()-start)/1e6
                if i>=0:times[v].append(round(ms,3))
                elif v==1:ref=result
                else:compare(ref,result,"report")
        print(mode,len(data),sum(r[0]["operation_groups"] for r in result),list(map(median,times)),sum(a>b for a,b in zip(*times)),times)
        if mode=="profile":
            for mod in mods:
                tracemalloc.start()
                prof=mod.Profiler()
                for r in data[0]:prof.feed(r)
                view=prof.result()
                print(mod.__name__,tracemalloc.get_traced_memory())
                tracemalloc.stop()
                del prof,view
    del data,events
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
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
from testence import profiling as new
from testence.evidence import reader
from testence.evidence.reconcile import _reconcile
from testence.timing_fingerprints import FingerprintReads
from testence._repeated_steps import RepeatedSteps
from time import perf_counter_ns
from statistics import median
import tracemalloc
old=prior("profiling","10efbbc248eb3c485e0ae296beec70d4272ec12f")
mods=(old,new)
def publish(mod,events,limit=15):
    summary=mod.summarize(events,limit=limit)
    return summary,mod.render(summary,top=limit)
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
from unittest.mock import patch
from testence.application import inspect_run
import hashlib
def projection(root,cls):
    with patch.object(new,"Profiler",cls):
        report=inspect_run(root,include_timing=True)
    return report,timing.render(report["timing"])
total=0
for i,root in enumerate(all_roots):
    if i<8:
        pair=[None,None]
        elapsed=[0,0]
        for j in (i%2,1-i%2):
            t=perf_counter_ns()
            pair[j]=projection(root,mods[j].Profiler)
            elapsed[j]=round((perf_counter_ns()-t)/1e6,2)
        compare(*pair,"inspect")
        doc=pair[0][0]
        print(i,elapsed,doc["assurance"],flush=True)
        del doc,pair
    raw=reader.read_run_ledgers(root)
    rows,ends=_reconcile(raw,copy_events=False)
    total+=len(rows)
    for n in (1,3,15):
        compare(publish(old,rows,n),publish(new,rows,n),"profile")
    with patch.object(new,"Profiler",old.Profiler):
        prior_report=timing._from_reconciled(root,rows,ends)
    now=timing._from_reconciled(root,rows,ends)
    compare(prior_report,now,"timing")
    assert timing.render(prior_report)==timing.render(now)
    del raw,rows,prior_report,now
print("compared",len(all_roots),total)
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
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
from testence import profiling as new
from testence.evidence import reader
from testence.evidence.reconcile import _reconcile
from testence.timing_fingerprints import FingerprintReads
from testence._repeated_steps import RepeatedSteps
from time import perf_counter_ns
from statistics import median
import tracemalloc
old=prior("profiling","10efbbc248eb3c485e0ae296beec70d4272ec12f")
mods=(old,new)
def publish(mod,events,limit=15):
    summary=mod.summarize(events,limit=limit)
    return summary,mod.render(summary,top=limit)
from unittest.mock import patch
from testence.application import inspect_run
import hashlib
def projection(root,cls):
    with patch.object(new,"Profiler",cls):
        report=inspect_run(root,include_timing=True)
    return report,timing.render(report["timing"])
for root in (groups[0][1],groups[1][-1]):
    ref=projection(root,new.Profiler)
    times=[[],[]]
    for v in [1,0,0,1,0,1,1,0]:
        t=perf_counter_ns()
        out=projection(root,mods[v].Profiler)
        times[v].append(round((perf_counter_ns()-t)/1e6,2))
        compare(ref,out,"snapshot")
        del out
    print(root.name,times,list(map(median,times)),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_profile_groups.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/profiling.py","tests/test_profile_groups.py")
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

### Next proof on an authorized interactive host, sequentially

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
$lab="$z/s512-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_profile_groups.py tests/test_profiling.py tests/test_profile_ranking.py tests/test_repeated_steps.py tests/test_ledger_pool.py tests/test_kernels.py tests/test_release_corpus.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'profile controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
