# S8-92 · Bounded HTTP concurrency during preparation

## What changed

Testence 235b448 on codex/outcome-scopes adds an opt-in two-request
limit for independent GET probes. Preparation stays serial by default.
CLI `testence plan prepare plan.md --http-workers 2 --json`.
Python `prepare_plan(plan, project, http_workers=2)`.
Each group of adjacent HTTP probes is validated before dispatch.
Results preserve declaration order even when the second reply arrives
first. File and environment checks run on the calling thread after
earlier groups have drained. A new plan starts from fresh reads.
An explicit fix recipe run requires a single worker. Avoid overlap if
responses affect later requests, endpoints are rate limited or the
client uses stateful HTTP handlers. Per-check durations can overlap.
Use `timings.checks_ms` for elapsed time.

`src/testence/readiness.py` and `src/testence/cli.py` implement the option.
`tests/test_readiness.py` covers ordering, serial defaults, file and
environment barriers, 429, timeout settings, changed JSON data, CLI
exit 3, invalid worker counts, fix exclusion and configuration errors.
The first focused run before implementation had 11 failures. Six more
negative controls exposed malformed URL and status handling and
unredacted exception messages. Validate the status array before
deduplication and suppress free-form text from unexpected exceptions.
The final focused run passed 29 tests. The original framework defaults
and browser worker count were unchanged.

## Full plan measurements

Disposable NextDish RU checkout, application 04f436f9, fixtures 09337bb0
on codex/nextdish-testence-local, Windows 11 build 26300, Python 3.13.11,
pytest 9.1.1, Playwright 1.62.0, headless Chromium 151.0.7922.34,
Vite 8.4.2 and Uvicorn. Same local stand and approved paths as
[S8-91](../team-fixtures/README.md). Each period launches a separate
Python registry process. Include source checks, plan validation,
preparation, storage and process startup. Exclude comparison. The
46 plans run serially in each period. A uses one HTTP worker, B uses
two. No warm-up period excluded. The independent app helper rejects
unreviewed paths and origins for B. Normal replay remains serial unless
explicitly selected in this client.

| Pair | Order | A ms | B ms |
|---|---|---:|---:|
| 1 | AB | 21423.250 | 14343.178 |
| 2 | BA | 20267.444 | 13573.924 |
| 3 | BA | 19326.798 | 14165.054 |
| 4 | AB | 19402.672 | 13399.377 |

Median 19835.058 → 13869.489 ms. Median of paired (A − B) / A
31.983%, faster in all four pairs. No confidence interval or hosted
CI estimate. 736 receipts, 7,360 GETs and 2,208 environment checks
across the experiment. Compared every report to the first, then to
the prior serial run nd058-105 before the framework change. Equality
includes check IDs, types, strict booleans, details, fixes, blockers,
scenario assignments, plan digests and capabilities. Only timings
and per-probe durations were removed. All matched. The comparison
also passed against nd058-106. Seven additional client controls reject
receipt drift. Client suite 173/173, Ruff passed on 69 Python files.

## Reproduction

Run in `D:/Projects/ai_rest_gid_nd058/tests_e2e/testence` with the
prepared disposable stand, fresh IDs and a fresh output directory.
Use a full login cooldown before a replay. Do not mix the benchmark
with browser activity. The experimental client switch requires the
local Testence implementation. Serial mode also works without the
new keyword.

```powershell
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
. ./stand/local.ps1
Set-Location $Suite
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-project --python $tv python -m stand.bench_plans .local/plan-pairs-107
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence stand/check_preflight.py stand/check_compare.py stand/check_socket.py stand/check_team.py stand/check_bench_readiness.py -q --basetemp=.local/tmp/preflight-108
pwsh -NoProfile -File ./replay.ps1 -RunnerPython $tv -ReadinessHttpWorkers 2 -RunId nd058-106
uv run --no-project --python $tv python stand/compare.py runs/nd058-105 runs/nd058-106
uv run --no-project --python $tv testence timing runs/nd058-106 --aggregate --json
```

Local client evidence in `.local/plan-pairs-107/`, `.local/plan-pairs-107.log`,
`.local/preflight/nd058-106/`, `.local/nd058-106-inspect.json`,
`.local/nd058-106-compare.json`, `.local/nd058-106-op1.json` and
`runs/nd058-106/run.jsonl`. No raw reports committed.

## Full replay and decision

In nd058-106, preparation took 13.174 s vs 19.592 s in nd058-105.
Total wall time **increased** from 397.189 to 417.317 s. Pytest
took 399.28 s vs 374.15 s. Setup grew from 66.815 to 78.072 s,
calls from 290.104 to 303.214 s and teardown from 2.863 to 3.384 s.
The successful visibility, text, navigation and hidden waits grew by
4.271, 4.343, 3.716 and 3.434 s respectively. These overlap the phases.
One end-to-end pair does not establish cause. Keep the two-request
option explicit. S8-93 should separate time to render the authenticated
dashboard from observation latency under comparable machine load. For
27 menu-admin setups in nd058-106 the 25 analytics heading waits alone
took 16.784 s out of 37.277 s of setup. The owner check took 0.389 s.

All 115 scenarios matched by plan, source, policy and outcome.
All 1,054 observations matched by ID, source and outcome (684 UI,
283 custom, 87 API). No extra, missing or repeated tests and no
integrity errors. Exit 1, 91 verified and 24 violated. 1,005 assertions
passed, 49 failed and nine were unreached. Six failed text waits used
60.057 s, including CORE-147 step s9. CORE-269 still failed at events
347 and 351. No 429 or 500 in browser signals. One fewer 403 each
in test_academy_offer and test_reload_keeps_identity. The background
network summaries differed even with the same bound results. The
kitchen check passed and the isolated team accounts were retired.
See NextDish eff7cf8c, `docs/testcases/runs/2026-12-20-testence-ru115-http.yaml`.

## Framework verification

Run in `D:/Projects/testence-s873` with TESTENCE_DEBUG_PORT=0 and fresh
TEMP and TMP under `outputs/s892-20261220/tmp`. Use a new directory
for subsequent runs. Early diagnostic logs `red.log` and `badconfig.log`
precede the fixes. See `focused.log`, `format.log`, `lint.log`, `mypy.log`,
`unit.log` and `examples.log` in the same output root.

```powershell
uv run --no-sync pytest -q tests/test_readiness.py --basetemp=outputs/s892-20261220/focused-temp
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q --basetemp=outputs/s892-20261220/unit-temp
uv run --no-sync pytest examples -q --testence-headless --basetemp=outputs/s892-20261220/examples-temp
```

Format and lint passed across 401 files and mypy passed on 132.
2,221 tests passed, four skipped, one warning from the secret parameter
ID test in 1,210.53 s. Five examples passed and one skipped in 8.34 s.

## Application follow-up

The new NextDish case `training-admin.ru.core-253` at d3355ac0
uses two synthetic owners on a clean seed. The first owner creates a
workspace and connects a venue through the UI. The test verifies
the dashboard, usage from 0/3 to 1/3, the saved link and unavailable
repeat selection after reopening. An independent request to attach
the second synthetic venue must return 403. Read both API and database
state after the attempt. In nd058-107 all 21 required observations
passed. In nd058-108 the `foreign-option` control inserted the other
owner's bakery in the selector. Only `.closed` failed at event 123,
even though the actual authorization check and stored links remained
correct. See `.local/nd058-107-delta.json`. Both runs had one console
warning. Client controls also rejected duplicate links and swapped
owners. Reproduce using the client README with fresh IDs.
