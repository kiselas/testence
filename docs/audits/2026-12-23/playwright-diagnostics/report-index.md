# S8-495 · Single-pass report card indexing

28 December 2026 on Windows 11, CPython 3.13.11, Node 22.22.0,
Playwright 1.62.0. Testence `codex/outcome-scopes` against
`2d8508c4029554bab730c8128f92c92bff943445`. Archived NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. No application, runner,
plan, CI or verdict changes.

## What changed

The [report script](../../../../src/testence/report/html.py) used to serialize
a key per event, keep a second list of events per attempt and scan each list
for the different kinds of evidence. Build each card in ledger order.
Keep the first end, pack and plan, last start per step, every step end and
every oracle. A plan can occur on any record. Retain the full redacted ledger
and all rows under closed details. Only reuse a worker's last card after
checking test name, project, case, variant and attempt. On a miss use the
same structured JSON key or legacy one-element array as before. Workers can
change within an attempt. A worker ID never becomes part of the proof identity.

## Archive observations

Replayed the data sections of the parent and current scripts in Node over
the same redacted records for each of [90 saved runs](report-warnings.md).
For every card compared the indices of first, end, pack, contract, starts,
steps and oracles, including the step keys and ordering. Compared status,
assurance, chip, open state, run and target records. All matched across
104,551 events and 2,474 cards. Counts below cover test-associated events.

| Sample | Cards | Closed | Keys before | Keys now | Steps under closed cards / total | Oracles under closed cards / total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 × 1,000 tests, four workers | 2,000 | 1,992 | 54,008 | 2,000 | 7,968 / 8,000 | 0 / 0 |
| 6 × NextDish | 144 | 120 | 42,690 | 144 | 11,784 / 14,700 | 1,992 / 2,448 |
| 82 other saved controls | 330 | 133 | 7,234 | 330 | 132 / 516 | 7 / 10 |

A preliminary cache of just the previous event still computed 26,628 keys
on the four-worker ledgers. Interleaving made the worker-specific hint
worth measuring. Final timings below sum each sample's ledgers by round
and take medians after five warm pairs per ledger. The 16 measured pairs
alternated order within each ledger. Both sides include the same small
array of card inputs for comparison. File reads, Python, JSON parsing,
comparison, HTML generation and DOM work are outside the timed section.

| Sample | Parent ms | Current ms | Reduction | Faster rounds |
| --- | ---: | ---: | ---: | ---: |
| Two scale ledgers combined | 72.30 | 33.18 | 54.1% | 16/16 |
| Six NextDish ledgers combined | 60.13 | 34.53 | 42.6% | 16/16 |

This is a warm V8 data processing measurement. The absolute saving averages
about 20 ms per thousand-case report in the scale sample. Cold browser
startup, document search, print, peak memory, interactive latency and
pytest wall time remain unmeasured. Next compare batched HTML insertion
against the existing path in Chromium with the same rows, keyboard access,
page search and print behavior. Keep the existing path until verified.

Ruff passed on 581 files, mypy on 162 source files and both changed files
after annotating the heterogeneous legacy input. Node syntax check passed.
AST counted 13 [browser cases](../../../../tests/test_report_warnings.py),
including five additions for interleaved identities and legacy records.
The print assertion checks row presence only. Pytest and Chromium remain
pending under the primary laptop background policy. No new run ID.
The archived NextDish `s8295-chad-pairedcss` retains 20 verified cases and
violations at CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.
Scale archives are `r-20261225-202752-a55b62` and `r-20261225-202943-b3043e`.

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
$env:PYTHONPATH="$fw/src"
$OutputEncoding=[Text.UTF8Encoding]::new($false)
$script=@'
from testence.report.html import _TEMPLATE
part=_TEMPLATE.split("<script>")[1].split("</script>")[0]
assert part.count("__EVENTS__")==1
print(part.replace("__EVENTS__","[]"))
'@ | & $tv -B -
if($LASTEXITCODE){throw 'extract script'}
$script | node --check -
if($LASTEXITCODE){throw 'report JS'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from testence.metrics import load_run
from testence.evidence.sanitize import redact_events
from testence.report import html
import subprocess
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
old=prior("report/html","2d8508c4029554bab730c8128f92c92bff943445")
base=z/'pytest-full365'
names=['test_export_and_report_redact_0','test_export_masks_email_next_t0',
 'test_export_applies_the_policy0/with-policy','test_export_applies_the_policy0/plain',
 'test_fragment_policy_is_reappl0']
legacy=[base/name/"runs/r-legacy" for name in names]

from collections import Counter
paths=[p for group in groups for p in group]
for f in sorted(z.glob('pytest-full*/rerun-consumer*/runs/*/run.jsonl')):
    if any(s.endswith("current") for s in f.parts):continue
    if 'pytest-full155' <= f.parents[3].name <= 'pytest-full365':paths.append(f.parent)
for tag in ("negative-proof0","test_demo_run_accepts_green_an0","test_serial_input_requires_ver*","test_torn_tail_counts_towards_*"):
    paths+=sorted({p.parent for base in (z/"pytest-full365").glob(tag) for p in base.rglob("run*.jsonl")})
assert len(set(paths))==len(paths)==85



def extract(template,name):
    index="const byTest ="+template.split("const byTest =")[1].split("function targetText")[0]
    loop=template.split('const container = document.getElementById("tests");')[1].split("  const rows =")[0]
    if name=="parent":
        loop += "  const first = events[0];"
    body=index+"const cards = [];"+loop+"""
      cards.push([first,end,pack,contract,starts,steps,oracle,status,assurance,chip,failed]);
    }
    return [runStart,runEnd,targetStart,targetEnd,cards];
    """
    assert all(s not in body for s in ("document","window","<tr","insertAdjacentHTML","eval("))
    return "function "+name+"(EVENTS){"+body+"}\n"
js=extract(old._TEMPLATE,"parent")+extract(html._TEMPLATE,"current")+"""
const assert=require("node:assert/strict");
const rl=require("node:readline").createInterface({input:process.stdin,crlfDelay:Infinity});
const cost={}, counts={};
function measure(fn,rows) {
  const start=performance.now();
  const result=fn(rows);
  const elapsed=performance.now()-start;
  assert.ok(result[4].length>=0);
  return elapsed;
}
rl.on('line',line=>{
  const [name,rows]=JSON.parse(line);
  const before=parent(rows), after=current(rows);
  const ids=new Map(rows.map((e,i)=>[e,i]));
  function refs([start,end,t1,t2,cards]){
    return [start,end,t1,t2,...cards.map(([f,e,p,c,m,s,o,...flags])=>
      [[f,e,p,c].map(x=>ids.get(x)),Array.from(m,([k,v])=>[k,ids.get(v)]),
       s.map(x=>ids.get(x)),o.map(x=>ids.get(x)),...flags])];
  }
  assert.deepStrictEqual(refs(before),refs(after));
  const n=counts[name]??={runs:0,events:0,keys:0,changes:0,cards:0,closed:0,steps:0,oracles:0,hiddenSteps:0,hiddenOracles:0};
  n.runs++; n.events+=rows.length;
  const workers=new Map(), first=new Map();
  for(const e of rows) {
    if(!e.test || ["run.start","run.end","target.info"].includes(e.kind)) continue;
    n.keys++;
    const last=workers.get(e.worker);
    if(!last || ["test","project_id","case_id","variant_id","attempt_id"].some(k=>last[k]!==e[k])) {
      n.changes++;
      const id=[e.project_id,e.case_id,e.variant_id,e.attempt_id];
      const key=JSON.stringify(id.every(Boolean)?id:[e.test]);
      workers.set(e.worker,first.get(key)??e); first.set(key,workers.get(e.worker));
    }
  }
  for(const [f,e,p,c,m,s,o,status,assurance,chip,failed] of after[4]){
    n.cards++; n.steps+=s.length; n.oracles+=o.length;
    if(!failed){n.closed++;n.hiddenSteps+=s.length;n.hiddenOracles+=o.length;}
  }
  if(name==="other")return;
  const times=cost[name]??=Array.from({length:16},()=>[0,0]);
  for(let i=-5;i<times.length;i++){
    const pair=i%2?[measure(current,rows),measure(parent,rows)].reverse():[measure(parent,rows),measure(current,rows)];
    if(i>=0){times[i][0]+=pair[0];times[i][1]+=pair[1];}
  }
});
rl.on("close",()=>{
  console.log(counts);
  for(const [name,series] of Object.entries(cost)){
    const median=v=>{v.sort((a,b)=>a-b);return (v[7]+v[8])/2;};
    const a=median(series.map(x=>x[0])), b=median(series.map(x=>x[1]));
    console.log(name,a,b,100*(1-b/a),series.filter(([x,y])=>y<x).length);
  }
});
"""
with subprocess.Popen(["node","-e",js],stdin=subprocess.PIPE) as proc:
    for folder in paths+legacy:
        name="scale" if folder in groups[0] else "NextDish" if folder in groups[1] else "other"
        proc.stdin.write((json.dumps([name,redact_events(load_run(folder))],ensure_ascii=False)+"\n").encode())
    proc.stdin.close()
    assert proc.wait()==0
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_report_warnings.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/report/html.py","tests/test_report_warnings.py")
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

The live wait control, report and evidence regressions, full suite and
examples each have a separate fresh directory and log. Stop on failure.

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
$lab="$z/s495-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_report_warnings.py tests/test_target_info.py tests/test_export_many.py tests/test_diagnostic_sources.py tests/test_report_script_json.py tests/test_report.py tests/test_redaction_scalars.py tests/test_ledger_redaction.py tests/test_redaction_prefixes.py tests/test_evidence_leaks.py tests/test_evidence_filtering.py tests/test_wait_summary.py tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
