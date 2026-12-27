# S8-449 · Inspect and time a run from a single read

27 December 2026 on Windows 11 with CPython 3.13.11. Testence
`codex/outcome-scopes` against `b258bda`. NextDish synthetic checkout
`135437be8b459b826ef19cc776fbc177b5686580`. No browser execution, new run,
release, change to NextDish, CI, quality gates or assertions.

## Shared snapshot

The [reader experiment](reader-order.md) saved a few milliseconds in one
stage. Asking for both an inspection and a timing report still required
two full reads, two reconciliations and two profiles.

* [CLI](../../../../src/testence/cli.py) adds
  `testence inspect RUN --timing [--json]` for one run only.
  [Inspection](../../../../src/testence/application.py) reads all
  shards through the normal integrity checks and reconciles the newly
  decoded rows once. Each invocation starts fresh. No persistent cache.
* [Timing](../../../../src/testence/timing.py) receives the same logical
  events plus the original run ends. Only physical ends establish worker
  completion and per-worker fixture totals. The normal inspection profile
  takes the top three from the timing profile, copying the reduced data
  to avoid exposing shared mutable entries. Timing retains its top 15.
* Demo inspection also supplies the logical events to the
  [HTML renderer](../../../../src/testence/report/html.py), which still
  reapplies redaction. Subsequent independent reports reread the ledger.
  The evidence pack files remain separate. No claim that their contents
  are frozen or authenticated by an inspection.

## Saved-run comparison

Each measurement includes loading and projecting both reports, without
process startup, JSON serialization, terminal rendering or printing.
The parent calls inspect_run and timing.load separately. The candidate
uses include_timing=True. Assert two versus one calls to read_raw_run.
Compare serialized JSON and timing text after each measurement. Each
archive has an ABBA or BAAB block per pass. Reverse the archive order
and initial arm in the second process. Table entries sum both observations
per arm across the group in milliseconds.

| Group | Pass | Separate ms | Joint ms | Reduction |
| --- | --- | ---: | ---: | ---: |
| 1,000 cases, four workers | Forward | 11607.310 | 6191.667 | 46.66% |
| 1,000 cases, four workers | Reverse | 12049.037 | 6903.709 | 42.70% |
| NextDish, single worker | Forward | 10180.378 | 5073.526 | 50.16% |
| NextDish, single worker | Reverse | 8587.113 | 4762.301 | 44.54% |

All 16 blocks favored one read. Across both passes the reduction was
44.64% (1.320 seconds per pair) at scale and 47.59% (0.372 seconds per
pair) for NextDish. Load and file caches varied. This measures only the
two-report workflow. No inferred change to browser or test execution time.

## Fidelity checks

* `r-20261225-202752-a55b62` and `r-20261225-202943-b3043e` retain
  996 verified and four violated each. The six [paired CSS archives](ledger-ranges.md)
  retain 20 verified and four violated each. Last ID `s8295-chad-pairedcss`
  preserves CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.
* Ran the actual CLI entry point against the last NextDish and first
  scale archive. Each ledger file read once (one and five files),
  one reconciliation per combined JSON invocation, four packs in each.
  Text matched the ordinary inspection followed by timing. The standalone
  timing reports with and without workload checks matched the parent.
* All 63 [archived retry runs](../collection-guard/attempt-artifacts.md)
  retained two retries, one flaky case, one available pack and one
  integrity issue. All remained incomplete, including
  `r-20261226-193951-af5914`. No previously withheld pack resurfaced.
* Four archived demo runs, two proof runs and eight serial or torn-tail
  examples matched on both reports. `r-20261226-193557-43a9a1` still has
  one proven claim and one stayed_green. Initial direct equality of
  redacted HTML inputs failed on the missing-manifest archive. Field-level
  comparison found only reader-generated ledger.damage timestamps differing
  between independent reads. All other fields matched. Seven damaged
  archives remained incomplete. No new HTML rendered.

## Checks and commands

Ruff checked formatting and lint on 535 files. Mypy passed on src/scripts
(157 files) and the seven touched Python files after clarifying the types
of the existing CI invocation and invalid control examples. Python 3.10
syntax and diff checks passed. AST counted [23 new cases](../../../../tests/test_inspect_timing.py).
Extended negative proof and retry checks. No pytest execution or independent
review. Console output only. Reproduce the archive checks from the worktree root.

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
foreach($mode in @("forward","cli","retries","controls","reverse")){
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
import time,subprocess
from testence import application,metrics
from types import ModuleType
from unittest.mock import patch
def prior(name):
    old=ModuleType("testence.before449_"+name)
    old.__package__="testence"
    sys.modules[old.__name__]=old
    source=subprocess.check_output(["git","show",f"b258bda:src/testence/{name}.py"])
    exec(compile(source,name+".py","exec"),old.__dict__)
    return old
old_app,old_timing=prior("application"),prior("timing")
def before(path):
    return {**old_app.inspect_run(path),"timing":old_timing.load(path)}
def after(path):
    return application.inspect_run(path,include_timing=True)
def compare(report):
    encoded=json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    return encoded,timing.render(report["timing"])

mode=sys.argv[4]
if not __debug__:raise RuntimeError("assertions required")
if mode in ("forward","reverse"):
    reverse=mode=="reverse"
    for ds in groups[::-1] if reverse else groups:
        if reverse:ds=ds[::-1]
        total=[0.,0.]
        for i,path in enumerate(ds):
            times=[0.,0.]
            expected=None
            for j in ((0,1,1,0) if i%2==int(reverse) else (1,0,0,1)):
                with patch.object(metrics,"read_raw_run",wraps=metrics.read_raw_run) as read:
                    start=time.perf_counter_ns()
                    report=(before,after)[j](path)
                    times[j]+=(time.perf_counter_ns()-start)/1e6
                    assert read.call_count==2-j
                output=compare(report)
                if expected is not None:assert expected==output
                expected=output
            total=[a+b for a,b in zip(total,times)]
            print(path.name,report["tests"],report["assurance"],[round(t,2) for t in times],flush=True)
        print([round(t,3) for t in total],round(100-100*total[1]/total[0],2),flush=True)
elif mode=="cli":
    import io,contextlib
    from testence.cli import main
    from testence.evidence import reconcile
    from testence.evidence.writer import ledger_paths
    from testence.evidence.sanitize import redact_events
    def call(*args):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            assert main(list(args))==0
        return out.getvalue()
    for path in (groups[1][-1],groups[0][0]):
        run=str(path)
        text=call("inspect",run)
        old=old_app.inspect_run(path)
        assert application.inspect_run(path)==old
        expect=old_timing.load(path)
        assert timing.load(path)==expect
        assert old_timing.load(path,include_workload=True)==timing.load(path,include_workload=True)
        assert call("inspect",run,"--timing")==text+timing.render(expect)+"\n"
        with patch.object(reconcile,"_reconcile",wraps=reconcile._reconcile) as merge:
            paths=[]
            read=Path.read_bytes
            def track(path):
                paths.append(path)
                return read(path)
            with patch.object(Path,"read_bytes",track):
                report=json.loads(call("inspect",run,"--timing","--json"))
            files=ledger_paths(path)
            assert all(paths.count(f)==1 for f in files) and merge.call_count==1
        assert report=={**old,"timing":expect}
        view,events=application._inspect_snapshot(path)
        assert view==old
        assert redact_events(events)==redact_events(metrics.load_run(path))
        print(path.name,len(files),merge.call_count,len(events),len(report["packs"]),flush=True)
elif mode=="retries":
    counts=collections.Counter()
    for file in sorted(z.glob('pytest-full*/rerun-consumer*/runs/*/run.jsonl')):
        if any(s.endswith("current") for s in file.parts):continue
        if not 'pytest-full155' <= file.parents[3].name <= 'pytest-full365':continue
        path=file.parent
        expected=before(path)
        actual=after(path)
        assert compare(expected)==compare(actual)
        assert expected==actual
        counts[(actual["reruns"],len(actual["packs"]),len(actual["flaky"]),actual["run_status"],len(actual["integrity_errors"]))]+=1
    print(sum(counts.values()),counts)
    print(path.name)
    assert sum(counts.values())==63
elif mode=="controls":
    from testence.evidence.sanitize import redact_events
    folders=z/"pytest-full365"
    for tag in ("negative-proof0","test_demo_run_accepts_green_an0","test_serial_input_requires_ver*","test_torn_tail_counts_towards_*"):
        for path in sorted({p.parent for base in folders.glob(tag) for p in base.rglob("run*.jsonl")}):
            expected=before(path)
            actual=after(path)
            assert compare(expected)==compare(actual)
            assert expected==actual
            summary,events=application._inspect_snapshot(path)
            assert summary==old_app.inspect_run(path)
            diffs=collections.Counter()
            for a,b in zip(redact_events(events),redact_events(metrics.load_run(path)),strict=True):
                if a!=b:
                    assert a.keys()==b.keys()
                    diffs[(a["kind"],tuple(k for k in a if a[k]!=b[k]))]+=1
            assert set(diffs)<={("ledger.damage",("ts",))}
            print(diffs,end=" ")
            print(path.name,actual["run_status"],[row["code"] for row in actual["integrity_errors"]],collections.Counter(actual.get("negative_proof",{}).values()))
'@ | & $tv -B - $suite $z $p $mode
if($LASTEXITCODE){throw 'archive'}
}
$files=@("src/testence/application.py","src/testence/cli.py","src/testence/report/html.py","src/testence/timing.py","tests/test_negative_proof.py","tests/test_reruns.py","tests/test_inspect_timing.py")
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
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
for f in ["src/testence/application.py","src/testence/cli.py","src/testence/report/html.py","src/testence/timing.py","tests/test_negative_proof.py","tests/test_reruns.py","tests/test_inspect_timing.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

On an authorized host run the tests serially, including the demo, retry,
negative control and HTML checks. Then profile the xdist terminal summary
on the same scale pair, keeping worker crash and missing selection handling.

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
$lab="$z/s449-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_inspect_timing.py tests/test_reader_order.py tests/test_application.py tests/test_negative_proof.py tests/test_reruns.py tests/test_report.py tests/test_comparison_merge.py tests/test_fixture_timing.py tests/test_timing_workload.py tests/test_timing_bindings.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'inspection controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
