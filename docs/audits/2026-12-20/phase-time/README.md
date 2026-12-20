# S8-109 · Why reported browser waits can exceed pytest phase time

Testence `6478739`, local application `04f436f9`, RU synthetic NextDish
tests on `codex/nextdish-testence-local`. Runs `nd058-130` and
`nd058-134` use tests `61ff3639` and `da4912fc`, respectively.
One headless Chromium 151.0.7922.34 worker on Windows 11 with pytest 9.1.1,
Python 3.13.11 and Playwright 1.62.0. See the [previous audit](../bound-values/README.md)
for the framework changes. Read only the ignored local ledgers.

## Two different scopes

On a failed call, `src/testence/pytest_plugin.py` emits `test.phase`
before collecting a failure pack. `src/testence/triage/pack.py` calls
`engine.settle()` so the snapshot can include in-flight changes. The engine
ledger is read during fixture cleanup. Its wait sum includes diagnostics.
The `ms` field in `testence timing` sums pytest phases. Time spent collecting
the failure pack between phases is outside that denominator.

In `nd058-130`, `test_academy_demo.py::test_academy_demo` had 167.0,
1,778.8 and 24.9 ms of setup, call and teardown. Browser operations took
2,369.8 ms including 810.6 ms of settle. The enclosing `test.end` measured
2,928.8 ms. The pack event occurred between the failed call and teardown.
The successful `nd058-131` shows the converse. Its single 299,871.9 ms
step is already visible in `profile.slow_steps` as s48 at line 261.
This deliberate expiry wait is outside the browser ledger. The existing
profile gives the location, without a structured reason for the delay.

## Reproduce the comparison

Run from `D:/Projects/ai_rest_gid_nd058/tests_e2e/testence` with
`$tv="D:/Projects/testence-s873/.venv/Scripts/python.exe"`. Each local
scenario in these runs has exactly one attempt. The diagnostic rejects
duplicate completed attempts. It is not a general xdist or retry reducer.

```powershell
uv run --no-project --python $tv testence timing runs/nd058-131 --json
@'
from pathlib import Path
import json,collections
for n in [130,131,132,133,134]:
 p=Path(f"runs/nd058-{n}/run.jsonl")
 if not p.exists():continue
 groups=collections.defaultdict(list)
 for e in map(json.loads,p.read_text(encoding="utf-8").splitlines()):
  if "test" in e:groups[e["test"]].append(e)
 stats=collections.defaultdict(collections.Counter)
 for k,events in groups.items():
  ends=[e for e in events if e["kind"]=="test.end"]
  if not ends: continue
  (end,)=ends
  duration=end["duration_ms"]
  phases=sum(e['duration_ms'] for e in events if e["kind"]=="test.phase")
  wait=sum(e["waited_ms"] for e in events if e["kind"]=="test.waits")
  settle=sum(e["by_op"].get("settle",{}).get("ms",0) for e in events if e["kind"]=="test.waits")
  pack=any(e["kind"]=="pack" for e in events)
  stats[pack].update({"n":1,"over_phases":int(wait>phases),"over_total":int(wait>duration),"over_without_settle":int(wait-settle>phases),"settle":settle,"delta":round(duration-phases,1)})
 print(n,{k:{x:round(y,1) for x,y in v.items()} for k,v in stats.items()})
'@ | uv run --no-project --python $tv python -
```

The first two columns separate attempts with and without a pack. Excess
counts use the original wait sum compared with the sum of phases. The
subtraction column is a diagnostic counterfactual only. Delta includes
all time outside phases. It cannot be attributed entirely to diagnostics.

| Run | Pack | Tests | Excess | Excess after subtracting settle | Settle ms | Delta ms |
|---|---|---:|---:|---:|---:|---:|
| 130 | no | 94 | 0 | 0 | 0 | 795.8 |
| 130 | yes | 26 | 11 | 0 | 7,298.6 | 10,717.9 |
| 131 | no | 1 | 0 | 0 | 0 | 15.7 |
| 132 | no | 1 | 0 | 0 | 0 | 10.0 |
| 133 | yes | 1 | 0 | 0 | 300.5 | 484.5 |
| 134 | no | 95 | 0 | 0 | 0 | 763.3 |
| 134 | yes | 26 | 11 | 0 | 7,784.0 | 11,665.8 |

Zero attempts exceeded the enclosing duration across these five runs.
The timing command and its aggregate mode agreed on 4,134 successful
operations (295,898.7 ms) and six failed operations (60,057.5 ms) in
`nd058-134`. Neither total represents idle time alone.

## Replay receipt

From the same suite after following the stand and export setup in its
README, with a new run ID for a repeat

```powershell
pwsh -NoProfile -File ./replay.ps1 -RunnerPython $tv -ReadinessHttpWorkers 2 -WaitForLoginWindow -EarlyLogins -RunId nd058-134
uv run --no-project --python $tv python stand/compare.py runs/nd058-130 runs/nd058-134
uv run --no-project --python $tv testence timing runs/nd058-134 --json
uv run --no-project --python $tv testence timing runs/nd058-134 --aggregate --json
uv run --no-project --python $tv python -m stand.login_timing runs/nd058-130 runs/nd058-134
```

Preparation took 22.535 s for 52 plans after a login gate of 173.366 s.
Total shell time was 974.490 s. Pytest took 773.72 s, exit 1. Of 121
scenarios, 95 verified and 26 violated, with no integrity errors.
Of 1,267 required checks, 1,191 passed, 67 failed and nine were unreached.
The 120 shared scenarios retained the same test and plan digests, policies
and all 1,221 observation outcomes. Their summed durations went from
442.769 to 426.689 s in one unpaired comparison. No causal inference.
CORE-266 added 340.012 s including 299.494 s of expiry waiting in
`test_academy_reports.py` line 261, step s48, events 2096 and 2097.
This accounts for 38.7% of the entire pytest runtime. All 37 checks passed.
The original CORE-268 replay `nd058-132` verified 18/18 in 6.10 s.
Its controlled private message exposure in `nd058-133` failed only
`training-admin.ru.core-268.screen` at event 82 in 6.28 s.

NextDish reports at `e1b7763b` under `docs/testcases/runs/` are
`2026-12-20-testence-ru121.yaml` and `2026-12-20-testence-reports.yaml`.
The ignored local artifacts include `runs/nd058-134/run.jsonl` and
`.local/nd058-134-{compare,op0,op1,inspect}.json`. See those receipts
for failing assertion IDs, missing observations and commands.

## Implementation and verification

The [implementation record](implementation.md) covers the two timing
reports, compatibility with 244 prior attempts and the NextDish controls.
The original acceptance criteria follow.

Report enclosing attempt time alongside phase time. Instrument the
diagnostic boundary explicitly before attributing elapsed time. Preserve
the full operation total. Check a user-initiated settle, a failed pack,
an interrupted attempt, duplicate test names across variants, worker
overlap and a legacy run without boundaries. Never classify a settle by its
name alone, cap the wait total at phase time or omit the diagnostic capture.
Use the replay above to check both report modes and compare all outcomes.
