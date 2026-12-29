# S8-80 · Assertion costs and invalid comparisons

## Reproduction

Testence `493f69dfa1bf722f1318a035e745a8227381fc26` plus this change,
Windows 11 build 26300, Python 3.13.11, Playwright 1.62.0, Chrome 151,
pytest 9.1.1. Single host, local synthetic data. Logs are ignored under
`outputs/s880-20261219/`. Keep a fresh directory for each replay.

```powershell
$z = "$PWD/outputs/s880-20261219"
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
uv run --no-sync pytest -q tests/test_oracle_views.py --basetemp="$z/red-tmp" --tb=short
uv run --no-sync pytest -q tests/test_oracle_views.py tests/test_report.py --basetemp="$z/green-tmp" --tb=short
uv run --no-sync python bench/assertion_latency.py
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
uv run --no-sync python bench/spa_latency.py
uv run --no-sync pytest examples -q --testence-headless --basetemp="$z/examples-tmp"
uv run --no-sync pytest examples -q -n 2 --testence-headless --basetemp="$z/parallel-tmp"
uv run --no-sync pytest -q --basetemp="$z/full-tmp"
```

## Oracle correctness

In NextDish `nd058-030`, passing a list directly to `ex.verify` led to
an attribute error. Reproducing the issue in isolation also exposed
a false success when the expected view had no fields and the actual
view was a list or null. Six negative controls failed before the
fix, including both false successes. The valid comparison control passed.
See `red.log`. After the guard all 15 focused tests passed in 0.20 s
(`green.log`). Invalid inputs now raise TypeError before emitting any
successful comparison. The message names the side and type without
including row contents. Lists inside named fields retain ordering,
boolean identity and length checks. Extra top-level fields remain allowed.
The test's bound identifiers are `table` and `table.rows`.

## Chromium observations

`probe.log` records 32 samples per cell, excluding one warm-up block.
Each block calls engine, Actions, Actions, engine on one synthetic page.
Actions includes normal step recording, fingerprint capture and bound
assertions. Keys are `counter.<operation>-<block>-<slot>`.
The adapter includes Testence's locator and rendered text checks.
Each delayed trial resets the value to 48 and schedules 4 after 35 ms.
The clock starts after scheduling. A read after the check guards against
matching a transient count. Both paths rejected a visible box containing
only hidden text and two visible matches with the expected error classes.

| Operation | Engine p50 / p95 ms | Actions p50 / p95 ms | Difference of medians ms |
|---|---:|---:|---:|
| Ready visibility | 3.55 / 6.81 | 7.61 / 15.74 | 4.06 |
| Ready exact text | 3.26 / 3.93 | 6.56 / 8.26 | 3.30 |
| Delayed exact text | 38.86 / 40.06 | 42.88 / 45.48 | 4.02 |

These are single-host observations. A difference of medians cannot
predict a suite speedup or the cost of the writer alone. On this host
the SPA control recorded median normal fills of 5.38 ms and 10.02 ms
and the mutation response after 35.45 ms (`spa.log`).
Keep the public visibility wait. In the installed Playwright driver
`omitReturnValue` can bypass element adoption into the main context,
including the context-loss handling. The text candidate has a separate
rendered confirmation. A standalone visibility check lacks that second
observation. Next measure the individual fingerprint and writing spans
without changing the work performed or switching selectors.

## Readiness timing

On the isolated NextDish worktree (application `04f436f9`, ND-058,
27 RU plans including the six new mobile and image cases) I measured
324 fresh GETs to the loopback Vite server during the test regression.
The following temporary wrapper recorded inclusive elapsed time only.
From `tests_e2e/testence` with the local environment and credentials
loaded, save it in `.local/readiness880.py` and run
`uv run --no-project --python $tv python .local/readiness880.py --prepare .local/preflight/nd058-039c`.
Use a fresh destination on repeat. Receipts live in that directory and
the diagnostic is in `.local/phases-039c.log`.

```python
"""Run registry.prepare with timings for the local Vite host. No request or body data written."""
import collections
import http.client
import json
import runpy
import sys
import time
import urllib.request
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

root = Path.cwd()
sys.path.insert(0,str(root))
timings=collections.defaultdict(list)

def observe(obj, name):
    call=getattr(obj,name)
    def measured(*args,**kwargs):
        start=time.perf_counter_ns()
        try:
            return call(*args,**kwargs)
        finally:
            timings[name].append((time.perf_counter_ns()-start)/1e6)
    return patch.object(obj,name,measured)

with ExitStack() as stack:
    for obj, names in [
        (urllib.request, ("urlopen","proxy_bypass")),
        (http.client.HTTPConnection, ("connect","request","getresponse")),
        (http.client.HTTPResponse, ("read",)),
    ]:
        for name in names:
            stack.enter_context(observe(obj,name))
    try:
        runpy.run_path("registry.py",run_name="__main__")
    finally:
        print(json.dumps({key: [len(seq),round(sum(seq),2)] for key,seq in timings.items()}))
```

`urlopen` took 9,443.15 ms, including 1,500.63 ms in request submission
(1,463.88 ms in connect) and 7,855.68 ms in getresponse through the
headers. Reading response bodies took another 82.37 ms. Each method
was observed 324 times. The probe includes scheduling and instrumentation
overhead. Compare an isolated repeat before drawing conclusions. A future
keep-alive experiment must preserve all 324 requests, origin policy,
TLS handling, bounded reads, deadlines and a last-plan failure control.
Record the cost of opening a connection separately from target response time.

## Regression

All seven commands exited zero (`gates.txt` and individual logs).
Format and lint passed on 399 files. Mypy passed on 132 files.
Serial and two-worker examples each had 5 passes and 1 skip in 7.75 s
and 6.63 s respectively. The full suite took 1,096.92 s, with 2,167
passed, 4 skipped and one warning from the deliberate secret-in-test-ID
case. The loopback server logged a request exception during the suite.
The pytest process completed normally. These results cover framework
execution, independently of NextDish's bound UI verdicts.

## Follow-up · Connection reuse on the Vite endpoint

NextDish `a193b1b9` on the same host, before the next browser run.
A throwaway diagnostic compared the 12 readiness GETs in the order
declared by the local harness. One warm-up block and four ABBA blocks
were run without browser traffic. The first path used Python urlopen.
The other used one HTTPConnection object for the 12 requests in each
block. The response bodies matched the warm-up by digest in all 192
measured calls. No credentials were sent.

| Block time in ms | Eight observations | Median |
|---|---|---:|
| urlopen | 346.39, 322.70, 341.76, 293.33, 240.98, 355.94, 290.93, 293.93 | 308.31 |
| HTTPConnection | 293.24, 354.68, 357.18, 388.71, 294.31, 386.14, 259.01, 265.11 | 324.50 |

The direct client opened 80 connections for 96 GETs. Median block
time was 5.25% higher and the distributions overlapped. This sample
provides no reason to switch the default transport. The diagnostic
covers only successful responses from a known synthetic loopback
fixture. It cannot establish redirect, error or TLS equivalence.
The next experiment should separate Vite proxy time from application
response time before revisiting transport changes. Preserve all fresh
reads and late failure detection.

From `D:/Projects/ai_rest_gid_nd058/tests_e2e/testence`, with the local
stand running and the environment described above, the command was
`uv run --no-project --python $tv python .local/connection880.py`.
The ignored log is `.local/connection880.log`.

```python
"""Direct HTTP transport diagnostic. Never supply credentials or follow a redirect."""
import collections
import hashlib
import http.client
import json
import statistics
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

host = '127.0.0.1'
port = 15158
root = f"http://{host}:{port}"
settings = json.loads(Path('testence.json').read_text(encoding="utf-8"))
assert root == settings['base_url']
paths = [c['path'] for c in settings['readiness']['checks'] if c['type']=='http']
assert len(paths)==12
assert all(path.startswith('/') and not path.startswith('//') and not urlsplit(path).netloc for path in paths)

class Session(http.client.HTTPConnection):
    connects=0
    def connect(self):
        self.connects += 1
        return super().connect()

def run(kind):
    samples=[]
    started=time.perf_counter()
    client=Session(host,port,timeout=5)
    try:
        for path in paths:
            if kind=='stdlib':
                response=urlopen(root+path,timeout=5)
                assert response.url==root+path
            else:
                client.request('GET',path,headers={'User-Agent':'Python-urllib/3.13'})
                response=client.getresponse()
            with response:
                body=response.read(1048577)
                assert len(body)<=1048576 and response.status==200
                samples.append(hashlib.sha256(body).digest())
    finally:
        client.close()
    return (time.perf_counter()-started)*1000,client.connects,samples

if __name__=='__main__':
    expected=run("stdlib")[2]
    totals=collections.defaultdict(list)
    mismatches=collections.Counter()
    counts=collections.Counter()
    for _ in range(4):
        for kind in ("stdlib","direct","direct","stdlib"):
            elapsed,connects,digests=run(kind)
            totals[kind].append(round(elapsed,2))
            counts[kind]+=connects
            for index,(a,b) in enumerate(zip(digests,expected,strict=True)):
                if a!=b:mismatches[(kind,index)]+=1
    for kind,runs in totals.items():
        print(kind,runs,"p50",round(statistics.median(runs),2))
    print("direct opens",counts['direct'],"over",len(totals['direct'])*len(paths),"calls")
    print("changed",dict(mismatches))
```

## Follow-up · Proxy comparison

A second diagnostic measured the ten catalog endpoints on fresh
connections through Vite (15158) and directly on the same local
Uvicorn instance (18058). The two HTML routes were excluded from
both diagnostic arms. No changes were made to readiness or to the
separate full replay. The 160 measured response digests matched.
The eight block medians were 271.48 ms via Vite and 289.41 ms direct
per ten calls. This run does not isolate a positive proxy cost against
the observed host variation. Preserve the actual application origin
in readiness. Prioritize measuring fingerprint and evidence spans.

Use `uv run --no-project --python $tv python .local/proxy880.py` from
the same directory, with the preceding diagnostic in the same folder.
The ignored log is `.local/proxy880.log`.

```python
from connection880 import paths, host, port, Session, statistics, time, hashlib
import collections
def block(p):
    rows = []
    start=time.perf_counter()
    for path in paths:
        if not path.startswith('/api/'):
            continue
        client=Session(host,p,timeout=5)
        try:
            client.request('GET',path)
            with client.getresponse() as r:
                body=r.read(1048577)
                assert r.status==200 and len(body)<=1048576
                rows.append(hashlib.sha256(body).digest())
        finally:
            client.close()
    assert len(rows)==10
    return round((time.perf_counter()-start)*1000,2),rows
baseline=block(port)[1]
values=collections.defaultdict(list)
for _ in range(4):
    for p in (port,18058,18058,port):
        elapsed,rows=block(p)
        assert rows==baseline
        values[p].append(elapsed)
for p,blocks in values.items():
    print(p,blocks,round(statistics.median(blocks),2))
```

## Follow-up · Collecting fingerprint and emission timings

Testence `21d6a27`, same host after `nd058-042`. From the Testence
worktree use the environment above and run
`uv run --no-sync python "$z/spans.py"`. The small wrapper below is
saved next to `spans.log`. It times the adapter, fingerprint call
and all emissions within each Actions check, separately from warm-up
and negative controls. The probe still requires both negative controls
to fail for the intended reasons.

| Actions check | Median total ms | Engine ms | Fingerprint ms | Three emissions ms | Remainder ms |
|---|---:|---:|---:|---:|---:|
| Ready visibility | 9.372 | 4.601 | 2.843 | 1.133 | 0.693 |
| Ready exact text | 9.638 | 4.829 | 2.711 | 1.029 | 0.690 |
| Delayed exact text | 42.596 | 37.738 | 2.968 | 1.183 | 0.772 |

These are separate medians from 32 calls per row. The total includes
instrumentation. The values do not add exactly. This synthetic path
has no existing fingerprint store. Next compare the existing stored
baseline and fresh first-pass behaviour with the same assertion IDs,
including a changed target, missing baseline and duplicate-match control.
Keep the capture for an unknown target. Do not extrapolate these figures
to all guest tests.

```python
import sys
import statistics
import json
from time import perf_counter_ns
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path.cwd()/"bench"))
import assertion_latency as bench

# Record only inclusive times. Keep all checks and all emissions.
rows=defaultdict(list)
phase=None
def wrap(obj,name):
    call=getattr(obj,name)
    def measured(*args,**kwargs):
        if phase is None:
            return call(*args,**kwargs)
        start=perf_counter_ns()
        try:
            return call(*args,**kwargs)
        finally:
            rows[phase][-1][name]+=(perf_counter_ns()-start)/1e6
            rows[phase][-1][name+"_n"]+=1
    return patch.object(obj,name,measured)

check=bench.check
def observed(path,kind,target,key):
    global phase
    if isinstance(path,bench.Actions) and target==bench.COUNT and "-0-" not in key:
        phase=kind
        entry=defaultdict(float)
        rows[kind].append(entry)
        start=perf_counter_ns()
        try:
            return check(path,kind,target,key)
        finally:
            entry["total"]=(perf_counter_ns()-start)/1e6
            phase=None
    return check(path,kind,target,key)

with ExitStack() as stack:
    for obj,name in ((bench.PlaywrightCdpEngine,"element_fingerprint"),
                     (bench.PlaywrightCdpEngine,"expect_text"),
                     (bench.PlaywrightCdpEngine,"expect_visible"),
                     (bench.EvidenceWriter,"emit")):
        stack.enter_context(wrap(obj,name))
    stack.enter_context(patch.object(bench,"check",observed))
    bench.main()
for kind,data in rows.items():
    assert len(data)==32
    for entry in data:
        assert entry["element_fingerprint_n"]==1 and entry["emit_n"]>=3
        entry["other"]=entry["total"]-entry["element_fingerprint"]-entry["emit"]-entry["expect_text"]-entry["expect_visible"]
    print(kind,json.dumps({k:round(statistics.median(d[k] for d in data),3) for k in sorted(data[0])}))
```
