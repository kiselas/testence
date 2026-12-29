# S8-516 · Confirm a request identity from unambiguous JSON

28 December 2026 on Windows 11, CPython 3.13.11 and Playwright 1.62.0.
Testence `codex/outcome-scopes`, parent
`4adeba77052a3e4d628c1833499777609c3a810d`. Same sanitized
[archive set](profile-groups.md). NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. No app, scenario, CI,
capture opt-in, browser polling schedule or release changes.

## Finding and decision

The old HTTP JSON readers retained the last value of a repeated key.
A second operationName could hide a different operation. Converting
arbitrary scalars to strings also let a number or boolean supply a
string marker. The generic search could find the desired value outside
the intended field. These are code findings. Archived NextDish summaries
contain field names and masked paths. They cannot establish original
field values or how often these cases occurred.

* [RequestExpectation](../../../../src/testence/oracle.py) accepts
  `correlation_path` with `correlation_id`. With this option the ID must
  be a string in that request field. It cannot come from an adjacent
  field, URL or response. The GraphQL operation, origin, method and path
  still apply. The oracle emits `correlation_source=request_field` for
  this mode. See the [usage example](../../../en/testing-a-feature.md).
* Without a path, any exact string value in the decoded request or
  response, or a single-valued query key, can still match. This search is
  intentionally broad. Numbers, null and booleans no longer coerce to
  strings. A supplied malformed request body cannot fall back to a
  raw string when correlating. Port zero stays distinct from a missing port.
* The [network decoder](../../../../src/testence/_network_json.py)
  rejects duplicate keys at any depth, non-finite numbers including
  exponent overflow and malformed JSON. Used for HTTP, fresh API JSON
  and structured WebSocket matching. Invalid transport UTF-8 remains
  readable for diagnostics in [Response.body](../../../../src/testence/api.py)
  without becoming JSON evidence. Existing explicit non-HTML 404 absence
  semantics and literal WebSocket substring matching are unchanged.
* The [tap](../../../../src/testence/engine/playwright_cdp.py) checks
  actual decoded UTF-8 size in addition to the declared size. A larger
  body is omitted in full so a valid prefix cannot supply an identity.
  Keep metadata, status, omission counters and the original size limits.
* Both [the DSL block](../../../../src/testence/dsl/steps.py) and the
  mutation oracle reuse only the last parsed immutable request string
  within the wait and its final record check. Every new string object is
  decoded again. Predicates, response data and fresh reads remain live.
  Public JSON access returns a new parse. No cross-wait payload cache.

## Offline measures

Read raw JSON lines up to the 65,536-byte cap from the eight archived
runs. Compact re-encoded streams matched the original json.loads over
96,974 records. Scale 54,086 records, digest
`e178767ad38fcc5cd0fcdec05bb3eea6f4212b70bbed1bf2ec64e54d205ff0a4`.
NextDish 42,888 records, digest
`9a9fc4ec0079133757d45b972af0097adbb680f373a1b0c35d53bec9b902e793`.
Eight scale and six NextDish rows exceeded the cap. This measures valid
ledger strings as JSON inputs. It does not replay real request bodies.

The first exploratory run used a one-item LRU per batch. For five visits
per string the medians went from 80.082 to 22.131 ms and from 96.862
to 27.869 ms. That design understated setup costs. The second process
created a separate reader for each string. One warm rotation and eight
measured rotations. Times below are median ms per 1,000 strings including
reader setup. One visit is the worst case for reuse.

| Input | Visits each | Standard | Strict every visit | One-item LRU | Final reader |
| --- | ---: | ---: | ---: | ---: | ---: |
| Scale | 1 | 17.512 | 24.014 | 25.941 | 23.974 |
| Scale | 2 | 32.064 | 46.194 | 27.730 | 23.919 |
| Scale | 5 | 76.265 | 106.635 | 26.767 | 23.066 |
| NextDish | 1 | 21.213 | 28.578 | 33.506 | 29.048 |
| NextDish | 2 | 39.448 | 55.260 | 31.115 | 30.497 |
| NextDish | 5 | 93.563 | 126.929 | 33.288 | 29.651 |

Against standard decoding the candidate was slower in all eight single
pass pairs for both inputs and faster in all eight pairs at two and five
visits. This excludes predicate evaluation, driver dispatch, application
work and wall time. Alternating distinct requests can miss on every
visit. No measured suite acceleration.

## Verification and handoff

Static expansion yields [65 identity cases](../../../../tests/test_network_identity.py)
and [four additional size cases](../../../../tests/test_network_taps.py).
Ruff format and lint passed across src, tests, bench, scripts and examples.
Mypy passed on src and scripts and on all nine changed Python files.
Primary laptop background policy leaves pytest and live checks pending.
No new run ID. Last NextDish archive `s8295-chad-pairedcss` still has
CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142. Check the
same endpoint with two operations, one action, a visible result and a
fresh read. Next assess how to diagnose unavailable request body capture
before a click without enabling it. For the S8-514 historical receipt
use its original commit `932a83c` for the old private decoder imports.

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
from testence._network_json import network_json
from testence.oracle import _request_json
from functools import lru_cache
from statistics import median
from time import perf_counter_ns
import hashlib
def digest(data,decode):
    h=hashlib.sha256()
    for txt in data:
        h.update(json.dumps(decode(txt),ensure_ascii=False,separators=(",",":"),allow_nan=False).encode())
        h.update(b"\n")
    return h.hexdigest()
for roots in groups:
    data=[]
    for root in roots:
        for path in sorted(root.glob("run*.jsonl")):
            for raw in path.read_bytes().split(b"\n"):
                line=raw.rstrip(b"\r")
                if 0<len(line)<=65536:data.append(line.decode("utf-8"))
    h=digest(data,json.loads)
    assert h==digest(data,network_json)
    sample=data[::max(1,len(data)//1000)][:1000]
    print(len(data),len(sample),h,flush=True)
    for count in (1,5):
        times=[[],[],[]]
        for i in range(-1,9):
            for j in range(3):
                v=(i+j)%3
                read=(json.loads,_request_json,lru_cache(maxsize=1)(_request_json))[v]
                start=perf_counter_ns()
                for line in sample:
                    for _ in range(count):
                        read(line)
                elapsed=round((perf_counter_ns()-start)/1e6,3)
                if i>=0:times[v].append(elapsed)
        print(count,list(map(median,times)),times,flush=True)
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
from testence._network_json import network_json
from testence.oracle import _request_json, _request_reader
from functools import lru_cache
from statistics import median
from time import perf_counter_ns
import hashlib
def digest(data,decode):
    h=hashlib.sha256()
    for txt in data:
        h.update(json.dumps(decode(txt),ensure_ascii=False,separators=(",",":"),allow_nan=False).encode())
        h.update(b"\n")
    return h.hexdigest()
for roots in groups:
    data=[]
    for root in roots:
        for path in sorted(root.glob("run*.jsonl")):
            for raw in path.read_bytes().split(b"\n"):
                line=raw.rstrip(b"\r")
                if 0<len(line)<=65536:data.append(line.decode("utf-8"))
    h="as above"
    sample=data[::max(1,len(data)//1000)][:1000]
    print(len(data),len(sample),h,flush=True)
    for count in (1,2,5):
        times=[[],[],[],[]]
        for i in range(-1,8):
            for j in range(4):
                v=(i+j)%4
                factory=(lambda:json.loads,lambda:_request_json,lambda:lru_cache(maxsize=1)(_request_json),_request_reader)[v]
                start=perf_counter_ns()
                for line in sample:
                    read=factory()
                    for _ in range(count):
                        read(line)
                elapsed=round((perf_counter_ns()-start)/1e6,3)
                if i>=0:times[v].append(elapsed)
        print(count,list(map(median,times)),sum(a>b for a,b in zip(times[0],times[-1])),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_network_identity.py").read_text(encoding="utf-8"))
sets={s.targets[0].id:s.value.elts for s in node.body if isinstance(s,ast.Assign) and isinstance(s.value,(ast.List,ast.Tuple))}
print(sum(math.prod(len(sets[d.args[1].id] if isinstance(d.args[1],ast.Name) else d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/_network_json.py","src/testence/api.py","src/testence/dsl/steps.py","src/testence/engine/playwright_cdp.py","src/testence/engine/protocol.py","src/testence/engine/ws_match.py","src/testence/oracle.py","tests/test_network_identity.py","tests/test_network_taps.py")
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
$lab="$z/s516-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_network_identity.py tests/test_network_taps.py tests/test_api_keepalive.py tests/test_ws_delivery.py tests/test_ws_match.py tests/test_expected_absence.py tests/test_collection_transition.py tests/test_response_deadlines.py tests/test_network_candidates.py tests/test_speed.py tests/test_network_window.py tests/test_expect_request_and_auth_export.py tests/test_save_and_verify.py tests/test_delete_oracle.py tests/test_expected_state.py tests/test_route_mocking.py tests/test_debug_cycle.py tests/test_persistence.py tests/test_parallel_evidence.py tests/test_release_corpus.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'identity controls'}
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
