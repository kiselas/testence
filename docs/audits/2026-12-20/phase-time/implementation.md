# S8-109 · Direct timing of failure diagnostics

Base `f26c20f` on `codex/outcome-scopes`. Environment and motivation
are recorded in the [phase investigation](README.md). Local change only.
All paths below refer to the dedicated checkout `D:/Projects/testence-s873`
or the local RU suite `D:/Projects/ai_rest_gid_nd058/tests_e2e/testence`
on `e1b7763b`. No application, plan or CI changes for these replays.

## Boundaries and compatibility

The pytest plugin starts a monotonic timer only for an attempted failure
pack with an engine, before the optional locator proposal. The status and
elapsed time, including a failed capture, travel on the same `test.end`
as the attempt. The stash resets at the next attempt. An omitted or
invalid measurement is unknown. A known absent capture contributes zero.
No duration is derived from a failed assertion, a `settle` operation or
a gap between pytest phases. A user-initiated settle remains ordinary
test work. Pack contents and the decision to collect one are unchanged.

`timing_attempts.py` matches start and end on the same worker and
identity. A conflicting identity or repeated proof suppresses the new
time estimate. The aggregate contains fixed labels and numeric values.
`timing.py` retains the historical phase sum and order. The new
`attempt_timing` field accompanies it, including in the comparison
summary. `timing_aggregate.py` reports the same new scope per worker
and for the whole run. Parallel attempts may overlap in wall time.
See [schema](../../../en/evidence-schema.md#failure-capture-time)
and [reference](../../../en/reference.md).

## Synthetic controls

Run from the framework checkout with a new unused output root for repeats.
`tests/test_attempt_timing.py` drives all four capture outcomes, including
an intentionally broken pack builder that must preserve the test's own
error. Other cases cover bad durations, private status strings, overlapping
workers, unpaired and mixed attempts, variants and old ledgers.
`tests/test_reruns.py` checks the failed attempt keeps its measurements
while the following successful one has no capture.

```powershell
$z='D:/Projects/testence-s873/outputs/s8109-20261220'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-sync pytest -q tests/test_attempt_timing.py --basetemp=$z/red-temp --tb=short
uv run --no-sync pytest -q tests/test_attempt_timing.py tests/test_reference_and_timing.py tests/test_timing_aggregate.py --basetemp=$z/focus-temp --tb=short
uv run --no-sync pytest -q tests/test_attempt_timing.py tests/test_reference_and_timing.py tests/test_timing_aggregate.py tests/test_reruns.py --basetemp=$z/gate-temp --tb=short
uv run --no-sync pytest -q tests/test_attempt_timing.py tests/test_reference_and_timing.py tests/test_timing_aggregate.py tests/test_reruns.py --basetemp=$z/fixed-temp --tb=short
```

* `red.log` had 25 missing-field failures in 13.38 s before implementation.
* `focus.log` had 70 passes in 16.76 s. Stricter duplicate controls then
  surfaced two bad fixtures in `gate.log` (81 passed, 2 failed in 46.60 s).
  The unbound writer had filled the same default proof for several manual
  attempt IDs. Use distinct proof IDs in the synthetic inputs. Both
  duplicate rejection controls stay in place.
* `fixed.log` had 83 passes in 44.67 s. The separate tests verify malformed
  or missing data cannot appear as zero measured capture time.

## Compatibility with five previous NextDish ledgers

Reproduce the read from the framework checkout. In both modes all 244
attempts from runs 130–134 had a known enclosing duration and no direct
capture measurement. Saved full reports agreed on the fields checked below.

```powershell
@'
from pathlib import Path
import json
from testence.timing import load
from testence.timing_aggregate import load_aggregate
root=Path('D:/Projects/ai_rest_gid_nd058/tests_e2e/testence')
for n in [130,131,132,133,134]:
    run=root/'runs'/f'nd058-{n}'
    a,b=load(run),load_aggregate(run)
    t=a["attempt_timing"]
    print(n,t,b["attempt_timing"],a["waited_ms"])
    assert t is not None and t==b["attempt_timing"]
    assert t["ms"]==b["attempt_ms"]
    assert t["failure_capture"]["ms"] is None and t["failure_capture"]["missing"]==a["tests"]
    assert all(r["attempt_timing"] is not None for r in a["by_test"])
    if n in (130,134):
        for i,r in enumerate([a,b]):
            orig=json.loads((root/f'.local/nd058-{n}-op{i}.json').read_text(encoding="utf-8-sig"))
            for k in ("wall_ms","wait_outcomes","phases_ms","polling","api","router_probes"):
                assert orig[k]==r[k],(i,k)
            if not i:
                assert a["waited_ms"]==orig["waited_ms"]
                for key in ["ms","call","setup","teardown","waited_ms","test"]:
                    assert [row[key] for row in a["by_test"]]==[row[key] for row in orig["by_test"]]
'@ | uv run --no-sync python -
```

## NextDish verification

The three actual browser replays ran sequentially after initial implementation,
before the final repeated proof guard. The original source and claims remain
unchanged. For each run, set `ND058_RUN_ID` in the same shell and use a
new ID on repeat. From the prepared suite

```powershell
$q=(Get-Location).Path
. ./stand/local.ps1
$tv="D:/Projects/testence-s873/.venv/Scripts/python.exe"
Set-Location $q
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$env:TESTENCE_DEBUG_PORT="0"
foreach ($n in 135,136,137) {
  $id="nd058-$n"
  $env:ND058_RUN_ID=$id
  $test=if ($n -eq 137) {"test_academy_analytics.py"} else {"test_academy_integrations.py"}
  $opt=@(if ($n -eq 136) {"--control";"private-coach"})
  uv run --no-project --python $tv testence run --project . --run-id $id @opt -- $test --testence-headless --testence-browser-reuse --basetemp=".local/tmp/$id" -q --tb=short --durations=4
  uv run --no-project --python $tv testence inspect "runs/$id" --json
}
uv run --no-project --python $tv python stand/compare.py runs/nd058-135 runs/nd058-136 --control-delta private-coach
uv run --no-project --python $tv python stand/compare.py runs/nd058-128 runs/nd058-137
```

| Run | Result | Attempt ms | Phases ms | Other ms | Capture ms | Settle ms |
|---|---|---:|---:|---:|---:|---:|
| 135 | CORE-268 verified, 18/18 | 7234.7 | 7219.1 | 15.6 | 0 | absent |
| 136 | CORE-268 private question control violated | 6460.3 | 6200.2 | 260.1 | 124.9 | 24.2 |
| 137 | CORE-265 existing violations | 8044.2 | 7418.1 | 626.1 | 526.5 | 374.2 |

Other time is attempt minus phases and includes capture. Settle is inside
capture here. Do not add these columns. Pytest took 7.43, 6.58 and 8.19 s
with exit codes 0, 1 and 1. No integrity errors. Only
`training-admin.ru.core-268.screen` changed in the control, event 82.
The first failed observation of CORE-265 is `initialform` at event 82.
All 52 outcomes, including `chart` at event 97, matched run 128. No
conclusion about overall performance follows from comparing these tests.
Local artifacts are `runs/nd058-{135,136,137}/run.jsonl`,
`.local/nd058-{135,136,137}.log` and the respective `-inspect.json` files.

## Final compatibility check and the banquet template

After the repeated proof guard, both reports still agreed on runs
130–137. Runs 138 and 139 used the guarded code on the same host and
NextDish tests `74877448`. The process setup and shutdown in 138 alone
account for 14.67 s and 4.53 s. The test call took 6.88 s. These times
do not establish the potential savings of any one fixture.

| Run | Result | Attempt ms | Phases ms | Other ms | Capture ms | Settle ms |
|---|---|---:|---:|---:|---:|---:|
| 138 | CORE-442 verified, 41/41 | 26095.1 | 26084.0 | 11.1 | 0 | absent |
| 139 | CORE-442 controlled wrong quantity | 37821.1 | 37602.7 | 218.4 | 114.5 | 1.3 |

Pytest took 26.22 s and 37.99 s. Only
`banquets.ru.core-442.againquantity1` failed in 139, event 205. The two
independent reads still passed at 217 and 219. No integrity failures.
See the reproduction on NextDish branch `codex/nextdish-testence-local`
at `60cf1317`, file `docs/testcases/runs/2026-12-20-testence-banquet.yaml`.
Local artifacts use the same paths as runs 135–137. From the suite
directory after the preparation above, check agreement as follows.

```powershell
@'
from pathlib import Path
from testence.timing import load
from testence.timing_aggregate import load_aggregate
for n in (135,136,137,138,139):
    p=Path(f"runs/nd058-{n}")
    a,b=load(p),load_aggregate(p)
    assert not b["issues"]
    assert a["attempt_timing"]==b["attempt_timing"]==b["workers"][0]["attempt_timing"]
    print(n,a["attempt_timing"],a["by_test"][0]["ms"],b["attempt_overhead_ms"],
          a["wait_outcomes"]["by_op"].get("settle",{}).get("ok"))
'@ | uv run --no-project --python $tv python -
```

## Regression

From the framework checkout with the same environment as the synthetic
controls, each command ran in a fresh process. Output is under `$z`.
Reserve new basetemp directories on repeat.

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q --basetemp=$z/unit-temp
uv run --no-sync pytest -q tests/test_diagnostic_sources.py --basetemp=$z/diagnostic-temp --tb=short
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q --basetemp=$z/unit2-temp
uv run --no-sync pytest examples -q --testence-headless --basetemp=$z/examples-temp
```

The first three checks passed in 144, 102 and 816 ms (`gates.txt`).
The first regression (`unit.log`) had 2308 passes, four skips, one
warning and one failure in 1595.41 s. In
`tests/test_diagnostic_sources.py::test_html_shows_legacy_custom_and_inconclusive_results`
the local `report.html` navigation timed out waiting for DOMContentLoaded
at 500 ms, before checking report contents. The same browser fixture
served an intentional text mismatch. The short timeout now applies
only around that mismatch. Navigation and positive assertions use the
normal engine timeout. The HTML assertions are unchanged. The focused
replay (`diagnostic.log`) passed all three tests in 5.53 s.

The repeated checks passed in 105, 82 and 826 ms, covering 405 formatted
files and 133 type-checked source files. See `gates2.txt`, `format2.log`,
`lint2.log` and `mypy2.log`.

The fresh full regression (`unit2.log`) passed 2309 tests with four
skips and one warning in 1025.04 s. The existing parametrized escaping
test in `test_secret_outside_values.py` triggers the warning about a
sensitive parameter in a pytest ID. Headless examples (`examples.log`)
passed five tests with one skip in 9.03 s. Both exit codes were zero.
The host was under variable load, so the two regression durations do
not measure an improvement. The next comparison needs equivalent source,
data, scheduling and proof outcomes in each arm.
