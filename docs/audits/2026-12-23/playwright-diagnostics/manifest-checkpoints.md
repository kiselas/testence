# S8-497 · Controller manifest cost at collection and run end

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `ea158e0152b64ee8b3957b79e955e860d42716f5`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the browser, pytest collection, plan, verdicts, CI or release.

## Two different costs

The [controller](../../../../src/testence/evidence/writer.py) owns the manifest.
In the scale runs it never saw collection.end on its own ledger. Each
[worker recorded the inventory](collection-redaction.md) in its own file.
Both final manifests were 913 bytes with five ledger references and no
selected list. The expensive part was reading worker files to compute
their digests. The loop kept one entire shard while allocating the next.

Use a 256 KiB buffer per worker file. Hash and count each returned slice,
including the last short read, through EOF. Keep the controller's existing
incremental digest. Never reuse another process's hash or pair a digest
with a size observed at a different time. Concurrent appenders can
still change a file after EOF. The reader must still verify the snapshot.
On an I/O exception the controller has yet to replace the manifest.

The six [NextDish archives](poll_context.py) have a single ledger each.
They carry 24 cases in the manifest at both collection and completion.
Use the same bounded key and unchanged-text decisions as collection.end
within each manifest walk. Create a fresh memo every time, including on
completion, since an earlier selection can contain a newly registered
secret. Keep the uncached path for mutable policy sets. No changes to
the temporary file, JSON layout, flush, fsync or atomic replacement.

## Measurements from saved artifacts

Two scale archives r-20261225-202752-a55b62 and r-20261225-202943-b3043e
contain 35,607,925 and 35,599,625 worker bytes respectively. For all
eight worker ledgers checked the filename, exact number of bytes and
SHA-256 against the saved manifest each time. Traced Python allocations
in a separate pass. The timed interval includes reading the files and
hashing. It excludes path resolution, manifest formatting and writing.
Warm filesystem cache, two warm pairs and 12 alternating measured pairs.

| Both runs combined | Whole files | Blocks |
| --- | ---: | ---: |
| Peak traced allocations, bytes | 18,285,516 | 273,008 |
| Median elapsed ms | 93.376 | 83.250 |

The block reader was faster in 11 of 12 pairs, with a 10.84% reduction
in medians. These allocation peaks exclude operating system caches
and other phases of the run. They cannot establish a process RSS limit.

Rebuilt collection and final inputs from each saved controller ledger
prefix and run policy. Used already sanitized records, without original
runtime secrets. Each final encoding equalled the original manifest
bytes on all eight runs. At collection compared the two encodings against
each other, since the final file superseded the intermediate checkpoint.
After one warm pair, summed times across each group per round and took
medians over six alternating rounds. JSON time includes UTF-8 encoding
and a trailing newline and is common to both methods.

| Sample | Cases | Previous mask ms | Fresh memo ms | JSON ms | Mask time reduction |
| --- | ---: | ---: | ---: | ---: | ---: |
| 6 NextDish collections | 144 | 209.145 | 130.124 | 27.821 | 37.78% |
| 6 NextDish completions | 144 | 212.674 | 132.366 | 28.774 | 37.76% |
| 2 scale completions | 0 in manifest | 0.371 | 0.308 | 0.057 | Below 0.1 ms saved |

All six rounds favored the changed path for each group. The NextDish
difference averages about 26.6 ms per run for both walks combined. These
numbers exclude disk writes, synchronization and browser execution.
They give no end-to-end speedup estimate.

## Integrity observations and open proof

Of [90 archived folders](report-index.md), 89 contained a manifest.
The ordered input in pytest-full365/test_serial_input_requires_ver0/ordered
had none. Reapplying both masking methods to each existing manifest gave
identical encodings across 98 ledger references, including nine manifests
with nondefault recorded rules. All 75 selections contained objects
and matched selected_count, for 343 cases in total. All 89 completed
documents contained run_status, exit_code and completed_at. The
[reader](../../../../src/testence/evidence/reader.py) checks status,
identity, file set and digests but does not check all the
[schema's required completion fields](../../../../src/testence/contracts/schemas/run-manifest.schema.json).
Next examine malformed counts, omissions and mismatched variants while
preserving worker-only collections and compatibility with older inputs.
A manifest with complete status alone cannot prove assurance.

Ruff passed on 583 files and mypy on 162 source files and two changed
files. AST counted ten [new controls](../../../../tests/test_manifest_checkpoints.py)
covering empty and partial buffers, short reads, a read failure, mutable
returned events, appended worker data, new secrets and changing rules.
Their execution, the full suite and Chromium remain pending under the
primary laptop background policy. No synthetic fault was injected or live
run started. The last NextDish archive s8295-chad-pairedcss retains 20
verified cases and violations at CORE-455 s131, CORE-463 s45, CORE-458 s82
and CORE-464 s142. No plan or claim changed.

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
from testence.evidence.writer import ledger_paths, _worker_digest
import hashlib, time, tracemalloc
from statistics import median
workers=[]
expected=[]
for root in groups[0]:
    manifest=json.loads((root/"manifest.json").read_bytes())
    workers.append(ledger_paths(root)[1:])
    expected.append([(r["path"],r["bytes"],r["sha256"]) for r in manifest["ledgers"][1:]])
assert [len(r) for r in workers]==[4,4]
print("bytes", [sum(s for _,s,d in group) for group in expected])
def saved():
    result=[]
    for group in workers:
        ledgers=[]
        for path in group:
            content=path.read_bytes()
            ledgers.append((path.name,len(content),hashlib.sha256(content).hexdigest()))
        result.append(ledgers)
    return result
def current():
    return [[(path.name,*_worker_digest(path)) for path in group] for group in workers]
for fn in saved,current:
    tracemalloc.start()
    results=fn()
    print(fn.__name__,"peak",tracemalloc.get_traced_memory()[1])
    tracemalloc.stop()
    assert results==expected
pairs=[]
for i in range(-2,12):
    pair=[0.,0.]
    for j in (i%2,1-i%2):
        t=time.perf_counter_ns()
        results=(saved,current)[j]()
        pair[j]=(time.perf_counter_ns()-t)/1e6
        assert results==expected
    if i>=0:pairs.append(pair)
a,b=map(median,zip(*pairs))
print("disk",a,b,round(100*(1-b/a),2),sum(x>y for x,y in pairs))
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
from testence.contracts.versions import RUN_MANIFEST_SCHEMA
import hashlib, time
from statistics import median
def encode(doc):
    return (json.dumps(doc,ensure_ascii=False,indent=1)+"\n").encode()
def measure(folder):
    saved=(folder/"manifest.json").read_bytes()
    archived=json.loads(saved)
    own,*workers=ledger_paths(folder)
    digest=hashlib.sha256()
    size=0
    checkpoints=[]
    with own.open("rb") as f:
        for line in f:
            digest.update(line)
            size+=len(line)
            if any(k in line for k in (b'run.start',b'collection.end',b'run.end')):
                row=json.loads(line)
                if row["kind"] in ("run.start","collection.end","run.end"):
                    checkpoints.append((row,size,digest.hexdigest()))
    policy=recorded_policy(r for r,_,_ in checkpoints)
    assert checkpoints[-1][0]["kind"]=="run.end"
    previous={}
    with EvidenceWriter(z,run_id=archived["run_id"],worker="",project_id=archived["project_id"],
                        deferred=True,redaction_policy=policy) as w:
        for row,size,sha in checkpoints:
            kind=row["kind"]
            if kind=="run.start":continue
            ledgers=[dict(path=own.name,bytes=size,sha256=sha)]
            if workers:
                assert kind=="run.end"
                for path in workers:
                    content=path.read_bytes()
                    ledgers.append(dict(path=path.name,bytes=len(content),sha256=hashlib.sha256(content).hexdigest()))
            doc=dict(schema=RUN_MANIFEST_SCHEMA,project_id=w.project_id,run_id=w.run_id,
                     status="complete" if kind=="run.end" else "running",ledgers=ledgers)
            if kind=="collection.end":
                doc.update(selected=row["cases"],selected_count=int(row["selected"]))
                assert len(doc["selected"])==doc["selected_count"]
            if kind=="run.end":
                if "selected" in previous:
                    doc.update(selected=previous["selected"],selected_count=previous["selected_count"])
                doc.update(run_status=row["run_status"],exit_code=row["exit_code"],completed_at=row["ts"])
            def parent():
                return sanitize(doc,secrets=w._redact_values,policy=policy)
            def current():
                return w._mask_inventory(doc)
            previous=parent()
            standard=encode(previous)
            assert encode(current())==standard
            if kind=="run.end":assert saved==standard
            times=[]
            for i in range(-1,6):
                pair=[0.,0.,0.]
                for j in (i%2,1-i%2):
                    t=time.perf_counter_ns()
                    value=(parent,current)[j]()
                    pair[j]=(time.perf_counter_ns()-t)/1e6
                    assert value==previous
                t=time.perf_counter_ns()
                encoded=encode(value)
                pair[2]=(time.perf_counter_ns()-t)/1e6
                assert encoded==standard
                if i>=0:times.append(pair)
            yield kind,len(standard),len(doc.get("selected",[])),times
for group in groups:
    by_kind=collections.defaultdict(list)
    for folder in group:
        for k,size,n,times in measure(folder):by_kind[k].append((size,n,times))
    for k,data in by_kind.items():
        summed=[[sum(t[i][j] for _,_,t in data) for j in range(3)] for i in range(6)]
        a,b,c=map(median,zip(*summed))
        print(k,len(group),sum(s for s,n,t in data),sum(n for s,n,t in data),round(a,3),round(b,3),round(c,3),round(100*(1-b/a),2),sum(x>y for x,y,z in summed),flush=True)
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
stats=Counter()
for root in paths+legacy:
    path=root/"manifest.json"
    if not path.is_file():
        stats["missing"]+=1
        continue
    doc=json.loads(path.read_bytes())
    policy=recorded_policy([])
    logs=ledger_paths(root)
    if logs and logs[0].name=="run.jsonl":
        with logs[0].open("rb") as f:
            for line in f:
                if b'run.start' not in line:continue
                try:record=json.loads(line)
                except (UnicodeDecodeError,ValueError):continue
                if isinstance(record,dict) and record.get("kind")=="run.start":
                    policy=recorded_policy([record])
                    break
    with EvidenceWriter(z,run_id=root.name,worker="",deferred=True,redaction_policy=policy) as w:
        earlier=sanitize(doc,secrets=w._redact_values,policy=policy)
        candidate=w._mask_inventory(doc)
        def encode(value):
            return (json.dumps(value,ensure_ascii=False,indent=1)+"\n").encode()
        assert encode(earlier)==encode(candidate)
        stats["matched"]+=1
        stats["has_selection"]+=int("selected" in doc)
        stats["selected"]+=len(doc.get("selected",[]))
        stats["entries"]+=len(doc.get("ledgers",[]))
        stats["nondefault"]+=int(policy!=recorded_policy([]))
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
stats=Counter()
for root in paths+legacy:
    path=root/"manifest.json"
    if not path.is_file():continue
    doc=json.loads(path.read_bytes())
    sel=doc.get("selected")
    if sel is not None:
        stats["selected"]+=1
        stats["wrong_type"]+=int(not isinstance(sel,list) or any(type(entry) is not dict for entry in sel))
        stats["wrong_count"]+=int(type(doc.get("selected_count")) is not int or len(sel)!=doc["selected_count"])
    if doc.get("status")=="complete":
        stats["complete"]+=1
        stats["complete_lacks_required"]+=int(not {"completed_at","run_status","exit_code"}<=doc.keys())
print(stats)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_manifest_checkpoints.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/evidence/writer.py","tests/test_manifest_checkpoints.py")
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

Use fresh output directories for the browser control, regression checks,
full suite and examples. The logs stay in the local lab directory.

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
$lab="$z/s497-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_manifest_checkpoints.py tests/test_startup_cost.py tests/test_wire_encoding.py tests/test_evidence_durability.py tests/test_collection_redaction.py tests/test_report_warnings.py tests/test_target_info.py tests/test_export_many.py tests/test_diagnostic_sources.py tests/test_report_script_json.py tests/test_report.py tests/test_redaction_scalars.py tests/test_ledger_redaction.py tests/test_redaction_prefixes.py tests/test_evidence_leaks.py tests/test_evidence_filtering.py tests/test_wait_summary.py tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
