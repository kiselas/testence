# S8-112 · Shared fixture timing

Base `4f7e196` on `codex/outcome-scopes`, local profiling changes.
Windows 11 build 26300, Python 3.13.11, pytest 9.1.1, xdist 3.8.0,
Playwright 1.62.0, Chromium 151.0.7922.34 headless. Runs were serial
except for an isolated 12-case check of two xdist workers. Shared host
load was variable. Use fresh output roots and run IDs on repeat.

## Why measure fixtures separately

The two NextDish tests create their own users, sessions and banquets.
A local switch shares two API processes and Vite. At NextDish
`f1d6b5d5`, see `tests_e2e/testence/BANQUETS.md` and
`docs/testcases/runs/2026-12-20-testence-banquet-persons.yaml`.
Two pairs saved 32.49 and 32.10 s. Reversing the cases changed which
test paid for starting the processes. Counting the first test alone
could make it look like a slow UI workflow.

The opt-in pytest plugin in `src/testence/fixture_profile.py` times
real setup executions and callback bodies. It wraps registration on the
particular fixture request and restores it during cleanup. No pytest
class or internal finalizer stack is patched. See the [schema](../../../en/evidence-schema.md#fixture-timing)
for attribution and limitations. The report in `timing_fixtures.py`
combines process summaries before the controller collapses shard ends.
The existing pytest phases and attempt totals retain their meaning.

## Controls

From `D:/Projects/testence-s873` with a fresh ignored root and tmp directory

```powershell
$z='D:/Projects/testence-s873/outputs/s8112-20261220'
New-Item -ItemType Directory -Path "$z/tmp"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-sync pytest -q tests/test_fixture_timing.py --basetemp=$z/red-tmp --tb=short
uv run --no-sync pytest -q tests/test_fixture_timing.py --basetemp=$z/first-tmp --tb=short
uv run --no-sync pytest -q tests/test_fixture_timing.py --basetemp=$z/second-tmp --tb=short
```

Before implementation the disabled case passed and the two enabled
consumers failed on an unrecognized option in 3.16 s (`red.log`).
After implementation all three passed in 4.86 s (`first.log`).
An untyped keyword expansion to `EvidenceWriter.emit` failed mypy.
An explicitly typed extra payload resolved the type mismatch.
The extended suite passed 20 tests in 5.31 s (`second.log`).

* A fixture with two parameters is created twice across four tests.
  Dynamic setup, yield cleanup and explicit callbacks keep LIFO order.
* A failed setup still cleans up. Both failures from two failing
  finalizers reach pytest and count as one failed teardown. A skipped
  fixture without callbacks records zero teardowns.
* Deterministic clock intervals of 15 and 30 ms enclose child intervals
  of 10 and 17 ms. Exclusive time is 5 + 13 ms for the parent and
  10 + 17 ms for the child, 45 ms total. Pending cleanup cannot produce
  a complete summary.
* Duplicate, malformed or missing worker measurements cannot contribute
  a partial total. The aggregate contains neither fixture labels nor
  parameter values. Local grouping is by scope and name.

## Cost on short cases

```powershell
uv run --no-sync python -m bench.fixture_timing "$z/pilot" --cases 12 --pairs 1
uv run --no-sync python -m bench.fixture_timing "$z/paired" --cases 1000 --pairs 4
```

`bench/fixture_timing.py` runs each arm in a fresh pytest process with
Testence enabled. Each synthetic case reads one module fixture through
a function fixture and checks a value. Each function fixture has two
cleanup callbacks. The benchmark checks the passing node set, attempt
count, setup, teardown and callback counts before accepting a pair.
Local ledgers are under `$z/paired/<pair>-<arm>/runs`. The console log
is `$z/paired.log`. Durations below are ledger wall milliseconds.

| Pair | Order | Off | On | On minus off |
|---|---|---:|---:|---:|
| 0 | Off first | 4075.3 | 3850.7 | −224.6 |
| 1 | On first | 4315.5 | 3549.1 | −766.4 |
| 2 | Off first | 3664.6 | 3531.3 | −133.3 |
| 3 | On first | 4050.6 | 3914.2 | −136.4 |

Median paired wall difference −180.5 ms. The run includes collection,
pytest, scheduling, filesystem and ledger overhead. The difference in
summed setup plus teardown was +3.2, −81.5, +8.4 and +16.3 ms.
This is too noisy to infer a speedup or a bound on the profiling cost.
Leave instrumentation off by default. Repeat on a quiet host and add
a focused measurement around the callback wrapper itself.

## Two worker control

Use a separate shell with the same environment. The pilot above supplies
the test file.

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
uv run --no-sync pytest -p testence.pytest_plugin -p xdist.plugin -n 2 --testence-fixture-timing --testence-runs-root "$z/shards" --basetemp="$z/shard-temp" -q --rootdir="$z/pilot" "$z/pilot/test_costs.py" *> "$z/shard.log"
if ($LASTEXITCODE) {Get-Content $z/shard.log -Tail 10;throw 'parallel'}
Get-Content $z/shard.log -Tail 3
@'
import sys
from pathlib import Path
from testence.timing import load
from testence.timing_aggregate import load_aggregate
(root,)=Path(sys.argv[1]).iterdir()
a,b=load(root),load_aggregate(root)
print(a["tests"],b["issues"],a["fixture_timing"]["setups"])
assert a["tests"]==12 and not b["issues"]
assert b["fixture_timing"]=={k:v for k,v in a["fixture_timing"].items() if k!="by_fixture"}
assert len(b["workers"])==2 and all(r["fixture_timing"] for r in b["workers"])
assert {r["name"]:r["setups"] for r in a["fixture_timing"]["by_fixture"]}==dict(i=12,local=12,shared=2)
assert {r['name']:r['teardowns'] for r in a['fixture_timing']['by_fixture']}==dict(i=0,local=12,shared=2)
print('all worker reports match')
'@|uv run --no-sync python - "$z/shards"
Get-Date -Format o
```

All 12 passed in 0.92 s (`$z/shard.log`). The first manual check expected
only the local and shared fixtures. The report also included the direct
parameter `i`, with 12 setups and no cleanup. The corrected count check
above passed on the same ledger. Both workers created the shared resource
once. Totals were 26 setups, 14 teardowns and 26 callbacks.

## Real replays

NextDish application `04f436f9`, suite `f1d6b5d5`, branch
`codex/nextdish-testence-local`, one worker, isolated loopback stand.
From `D:/Projects/ai_rest_gid_nd058/tests_e2e/testence` after the setup
in the suite README

```powershell
$q=(Get-Location).Path
$l="$q/.local"
. ./stand/local.ps1
$tv="D:/Projects/testence-s873/.venv/Scripts/python.exe"
Set-Location $q
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$env:TESTENCE_DEBUG_PORT='0'
$env:ND058_BANQUET_REUSE='1'
$a="test_banquet_template.py::test_banquet_template"
$b="test_banquet_template.py::test_banquet_persons"
foreach ($n in 146,147) {
  $id="nd058-$n"
  $env:ND058_RUN_ID=$id
  $tests=@(if($n -eq 146){$a;$b}else{$b;$a})
  uv run --no-project --python $tv testence run --project . --run-id $id -- @tests --testence-headless --testence-fixture-timing --testence-browser-reuse --basetemp=".local/tmp/$id" -q --tb=short --durations=6
  uv run --no-project --python $tv testence inspect "runs/$id" --json
  uv run --no-project --python $tv testence timing "runs/$id" --json
  uv run --no-project --python $tv testence timing "runs/$id" --aggregate --json
}
uv run --no-project --python $tv python stand/compare.py runs/nd058-143 runs/nd058-146
uv run --no-project --python $tv python stand/compare.py runs/nd058-144 runs/nd058-147
```

| Run | Order | pytest s | Server setup ms | Server teardown ms | Two manager setups ms | Two manager teardowns ms |
|---|---|---:|---:|---:|---:|---:|
| 146 | CORE-442 → CORE-445 | 71.56 | 27085.913 | 6097.781 | 3224.984 | 154.102 |
| 147 | CORE-445 → CORE-442 | 55.80 | 27659.928 | 4330.083 | 2401.934 | 122.316 |

Each run recorded one module-scoped `_banquet_processes` start and
teardown and two function-scoped `banquet_manager` starts and teardowns.
Both report modes agreed on 23 setups and 17 teardowns in all scopes.
No fixture failures or integrity errors. In each run both scenarios
were verified with 95 observations, 81 UI results, unchanged plan and
test digests, expectations and outcomes versus 143 or 144. UI policy
review was clean for both plans. CORE-445 still recorded the expected
409 when the stale preview was submitted. No inference about overall
suite speed follows from these two replays. The cost of the three
individual server processes inside the module fixture is still unknown.

Ignored evidence in the suite is under `runs/nd058-{146,147}/run.jsonl`,
`.local/nd058-{146,147}.log`, the respective `-inspect.json` files
and `.local/signals/nd058-{146,147}/`.

## Regression

From the framework checkout in the original environment with normal
plugin autoload, fresh processes and fresh temporary directories

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q --basetemp=$z/unit-temp
uv run --no-sync pytest examples -q --testence-headless --basetemp=$z/examples-temp
```

All five exits were zero. Formatting covered 409 files, lint passed,
mypy checked 135 files. The full suite passed 2329 tests with four
skips and one warning in 1788.25 s. The existing parameter ID escaping
test triggers a warning in `test_secret_outside_values.py`. Headless
examples passed five tests with one skip in 10.28 s. Logs under `$z`
are `gates.txt`, `format.log`, `lint.log`, `mypy.log`, `unit.log` and
`examples.log`. There was no repeat of the suite.
