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
