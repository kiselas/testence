# S8-517 · Prevent a write when its JSON proof cannot be captured

28 December 2026 on Windows 11, CPython 3.13.11 and Playwright 1.62.0.
Testence `codex/outcome-scopes`, parent
`76df881a3370ab4228c9be9e0a38bac68e3684ce`. Read-only NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. No app, CI, opt-in,
scenario, assertion ID, polling deadline or release changes.

## Finding and decision

The [identity check](network-identity.md) needs the request body to
match a GraphQL operation or exact request field. With capture off, the
old action block could send the write and spend its response budget
(default 3,000 ms) looking for an impossible match. Even a simple
method and path in `save_and_verify_state` require a nonempty JSON
response before a fresh read can begin. A save could therefore change
data and end inconclusively. These are code paths. Neither their
frequency nor elapsed time saved is known.

* The [Playwright engine](../../../../src/testence/engine/playwright_cdp.py)
  reports which resolved policy setting precludes every nonempty body.
  Capture disabled takes precedence, then zero bytes, then no admitted
  media types after trimming. No data, marker, URL or setting value
  goes into the exception.
* [Actions.expect_request](../../../../src/testence/dsl/steps.py)
  checks a structured filter before starting the step or yielding to
  the action. The [state oracle](../../../../src/testence/oracle.py)
  checks before marking or clicking. The configuration error is a
  ValueError. No change to opt-in, no fallback to another proof and
  no repeat of the action. See the [guide](../../../en/testing-a-feature.md).
* A query can still provide an unscoped ID. String fragments, opaque
  predicates, legacy adapters without this property and dedicated
  DELETE 204 oracles retain their runtime checks. A nonzero cap, a
  nonempty allowlist or the URL prefix cannot predict the next exchange.
  Actual body omissions and record loss still require separate diagnosis.

## Evidence and outstanding proof

The [archive set](profile-groups.md) spans 181 ledger folders. A single
read of reconciled events (7.35 s shell time including inventory and
file summaries) gave the counts below. The command prints aggregates
only. A digest with bodies enabled can still lack individual keys.

| Source | Bodies enabled | Digests | Writes | 2xx POST | 2xx DELETE | With request / response keys |
|---|---|---:|---:|---:|---:|---:|
| Six NextDish runs | no | 144 | 1,224 | 1,116 | 84 | 0 / 0 |
| Other controls | no | 4 | 4 | 4 | 0 | 0 / 0 |
| Other controls | yes | 23 | 25 | 20 | 0 | 0 / 20 |

The scale pair had no such digests. The only recorded
`wait_for_response` samples were 18 successes in other controls,
1,134.6 ms total. None establishes a blocked wait. No NextDish speedup
is projected. Its existing failures remain CORE-455 s131, CORE-463 s45,
CORE-458 s82 and CORE-464 s142. No new run ID or browser evidence.

[36 new cases](../../../../tests/test_capture_preflight.py) counted
statically cover 8 blocked requests, 8 blocked saves, 16 metadata
cases and 4 boundary controls. Require zero marks, actions, waits or
reads on the blocked paths and the same record on supported paths.
The [candidate](../../../../tests/test_network_candidates.py),
[identity](../../../../tests/test_network_identity.py) and
[window](../../../../tests/test_network_window.py) fixtures now declare
body capture where injected bodies or later failure checks require it.
Eight initial type errors in two older fixture files were resolved with
narrow test doubles, a typed callback map and an explicit guard assertion.

Ruff format and lint passed across 601 files, mypy passed on 163
source files and separately on all seven modified Python files.
No pytest or browser run on the primary laptop under the background
work policy. The first proving step is still the targeted suite. Next
distinguish a body omitted at runtime from a missing write, and resume
the S8-508 navigation comparison on a suitable host.

### Repeat archive inventory and static checks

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
counts=Counter()
for i,root in enumerate(all_roots):
    category="scale" if i<2 else "NextDish" if i<8 else "other"
    rows,_=_reconcile(reader.read_run_ledgers(root),copy_events=False)
    for row in rows:
        if row.get("kind")=="net":
            key=(category,row.get("bodies","absent"))
            counts[key,"digests"]+=1
            for write in row.get("mutations",[]):
                counts[key,"writes"]+=1
                status=write.get("status")
                if type(status) is int and 200<=status<300:
                    counts[key,"ok",write.get("method")]+=1
                for field in ("request_keys","response_keys"):
                    counts[key,field]+=bool(write.get(field))
        if row.get("kind")=="test.waits":
            wait=row.get("by_op",{}).get("wait_for_response")
            if wait:
                counts[category,"response_ms"]+=wait["ms"]
                for k,v in wait["outcomes"].items():counts[category,k]+=v["n"]
print(counts)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_capture_preflight.py").read_text(encoding="utf-8"))
sets={s.targets[0].id:s.value.elts for s in node.body if isinstance(s,ast.Assign) and isinstance(s.value,(ast.List,ast.Tuple))}
print(sum(math.prod(len(sets[d.args[1].id] if isinstance(d.args[1],ast.Name) else d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/dsl/steps.py","src/testence/engine/playwright_cdp.py","src/testence/oracle.py","tests/test_network_candidates.py","tests/test_network_identity.py","tests/test_network_window.py","tests/test_capture_preflight.py")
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

Run sequentially from the worktree root. Keep the new logs under
`outputs/s8155-20261221/s517-<id>` and record the first failed step
and run ID before moving to the next series.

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
$lab="$z/s517-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_capture_preflight.py tests/test_network_identity.py tests/test_network_taps.py tests/test_api_keepalive.py tests/test_ws_delivery.py tests/test_ws_match.py tests/test_expected_absence.py tests/test_collection_transition.py tests/test_response_deadlines.py tests/test_network_candidates.py tests/test_speed.py tests/test_network_window.py tests/test_expect_request_and_auth_export.py tests/test_save_and_verify.py tests/test_delete_oracle.py tests/test_expected_state.py tests/test_route_mocking.py tests/test_debug_cycle.py tests/test_persistence.py tests/test_parallel_evidence.py tests/test_release_corpus.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'capture controls'}
    & $tv -B -m bench.ws_wait_latency --repeats 30 --budget 120 --output "$lab/ws.json" *> "$lab/ws.log"
    if($LASTEXITCODE){throw 'websocket latency'}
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
