# S8-90 · One fixture process per assignment

## Decision and boundary

Keep the helper in the local NextDish test suite. Share its interpreter
only within one case. Do not pool identities, server sessions, permission
snapshots, usage counters or browser contexts across these fixtures.
No Testence runtime change or new release. No CI/CD.

Windows 11 build 26300, Python 3.13.11, pytest 9.1.1, Testence 38f1c2f
(runtime 30a66f4), Playwright 1.62.0, bundled headless Chromium
151.0.7922.34, 1280 × 720, Vite 8.4.2 and Uvicorn. NextDish application
04f436f9, isolated loopback stand with a disposable Postgres database.
Client branch `codex/nextdish-testence-local`, directory
`D:/Projects/ai_rest_gid_nd058/tests_e2e/testence`.

## Why isolate a role assignment

`training-admin.ru.core-254` requires one new active learner. Archiving
a profile does not make that account new in the billing period. Use
a fresh owner, employee, venue, entitlement and workspace on each run.
The helper commits before UI login and reads again after assignment.
It retires only that owner and employee, archives their venue and
workspace, and leaves usage history intact. The UI creates Barista
and assigns it as the employee's primary training position. Verify
the two lists and quota after reload, compare the created position
and profile IDs, re-read permissions and match exactly one accounted
subject to this attempt's saved profile. The system role stays fixed.

The first setup hit a system role ID collision and rolled back.
`stand/team.py` reserves an isolated role ID derived from its venue.
The development sequence still needs a separate creation test.
The first 21 checks at d7e7863f gained an independent ledger binding
at ef4c0e76. In nd058-099 the case verified all 22 assertions while
the network summary exposed a 500 on the venue list. The synthetic
slug exceeded the response schema's 32-character limit. This was
a fixture error. No product defect was inferred.

The first directory check in nd058-100 defaulted to an API oracle
instead of the planned custom source. Assurance was inconclusive.
With the binding corrected, nd058-101 detected the original 500 at
`training-admin.ru.core-254.directory` (event 129), all 23 results
present. The helper now uses the full UUID as 32 hex characters.
At 69247753 nd058-102 verified 13 UI, seven API and three custom
observations (5.77 s pytest). In nd058-103 the separate `secondary-only`
control cleared the primary assignment after UI submission. The visible
position and usage remained correct. Only `.primary` failed at event
133, 6.18 s pytest. Neither run logged network errors. Each logged
one warning and one console error, cause unresolved.

## Fixture cost

In `stand/bench_team.py` A starts one process per create, fresh read
and retirement. B uses one app Python process and independent database
operations. Each timed period starts with a new UUID and ends after
cleanup. Assert equality of both empty snapshots, no accounted subjects
and distinct venues across all periods. Exclude one AB warm-up.
Raw paired times in `.local/team-bench-103.json` at 69247753.

| Order | A ms | B ms |
|---|---:|---:|
| BA | 1190.429 | 415.760 |
| BA | 1125.277 | 434.322 |
| AB | 1271.257 | 392.793 |
| AB | 1178.288 | 398.293 |
| BA | 1171.113 | 415.974 |
| BA | 1455.374 | 453.997 |
| AB | 1357.215 | 465.302 |
| AB | 1322.790 | 616.089 |

Medians 1230.843 and 425.148 ms. Median of the eight paired
(A − B) / A values 65.396%, B faster in all eight. An earlier
exploratory sample on the invalid slug also favored B in 8/8 pairs.
No browser actions are timed here. Do not extrapolate to a thousand
tests. The current suite uses this helper for one case.

## Readiness and next hypotheses

An early launch (nd058-104) inside the login window returned two
429 responses. Stopped the runner, retained its incomplete ledger
and excluded it from suite comparisons. No login policy changes.
Its preparation had completed before launch. Twelve mutations of
the CORE-254 preparation receipt passed the previous plan and scenario
check with a ready status. All twelve were rejected at 8ab0763c,
with all 115 original scenario mappings accepted. The local harness
now tests 14 mutations at each of preparation and audit. It checks
inventory, types, strict booleans, summary, assigned probes and their
success against project configuration. A consistency check does
not prove the origin of a report.

In nd058-099, 46 plans ran 920 fresh HTTP and 276 environment probes.
70 HTTP and 20 environment probes were directly referenced by a
scenario in the plan under preparation. The full set took 20.309 s
summed over probes, the referenced subset 1.465 s. No probes were
dropped. The count of unreferenced probes does not establish that any
can be omitted safely.

## S8-91 · Two simultaneous readiness reads

The isolated client benchmark at 1234a212 compares serial execution
with at most two read-only requests within each contiguous HTTP group.
Each period runs the actual Testence `_run_check` on all 20 HTTP and
six environment checks. A barrier closes each HTTP group before the
next environment check. Keep settings, timeout, transport and origin
unchanged. Include pool startup and shutdown in B. Compare every ID,
kind, verdict and sanitized detail in configuration order against
the warm-up, reject any failure and exclude one warm-up pair. No
browser or model calls. Synthetic guards cover dropped, repeated,
reordered, changed, failed and exceptional probes. Unreviewed check types,
paths or origins stop measurement. This uses a private helper
and is restricted to this local experiment.

| Order | Serial ms | Two reads ms |
|---|---:|---:|
| AB | 413.938 | 257.692 |
| BA | 430.511 | 250.251 |
| BA | 375.738 | 225.160 |
| AB | 356.560 | 238.172 |
| AB | 455.986 | 326.651 |
| BA | 367.060 | 342.130 |
| BA | 359.853 | 251.985 |
| AB | 302.835 | 246.647 |
| AB | 394.886 | 226.278 |
| BA | 391.659 | 271.931 |
| BA | 383.538 | 253.540 |
| AB | 391.338 | 259.439 |

All 12 pairs favored the window. Serial median 387.438 ms, window
median 252.763 ms, median paired reduction 33.454%. Across all 26
periods including warm-up, 520 fresh HTTP probes and 156 environment
checks matched. This measures a block of probes only. Normal readiness
remains serial. S8-92 should test the option with 46 full preparations,
balanced periods on a disposable stand, original failure and timeout
evidence, and full report equivalence except timings. Include out-of-order
responses, a deliberately failed probe, rate limits, mutable fixtures
and environmental barriers. Reject new errors or lost probes. Measure
the complete replay separately. Also check a wrong oracle source on
a second corpus before promoting the local preflight rule.

## Reproduction

From the prepared client suite on the isolated checkout. Use fresh IDs
and temporary paths on repetition. Allow 300 seconds without logins
before a full replay. The controlled run should exit 1.

```powershell
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
. ./stand/local.ps1
Set-Location $Suite
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-project --python $tv testence plan validate specs/academy-position.md --json
uv run --no-project --python $tv testence plan prepare specs/academy-position.md --project . --json
$env:ND058_RUN_ID='nd058-102'
uv run --no-project --python $tv testence run --project . --run-id nd058-102 -- test_academy_position.py --testence-headless --testence-browser-reuse --basetemp=.local/tmp/nd058-102 -q --tb=short --durations=4
$env:ND058_RUN_ID='nd058-103'
uv run --no-project --python $tv testence run --project . --run-id nd058-103 --control secondary-only -- test_academy_position.py --testence-headless --testence-browser-reuse --basetemp=.local/tmp/nd058-103 -q --tb=short --durations=4
uv run --no-project --python $tv python stand/compare.py runs/nd058-102 runs/nd058-103 --control-delta secondary-only
uv run --no-project --python $tv python -m stand.bench_team
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence stand/check_preflight.py stand/check_compare.py stand/check_socket.py stand/check_team.py stand/check_bench_readiness.py -q --basetemp=.local/tmp/preflight-106
uv run --no-project --python $tv python -m stand.bench_readiness
pwsh -NoProfile -File ./replay.ps1 -RunnerPython $tv -RunId nd058-105
uv run --no-project --python $tv python stand/compare.py runs/nd058-092 runs/nd058-105
uv run --no-project --python $tv testence inspect runs/nd058-105 --json
uv run --no-project --python $tv testence timing runs/nd058-105 --aggregate --json
```

Client harness 166 passed. Ruff formatting and lint passed across
67 Python files. The controls and replay use ignored `runs/<id>/run.jsonl`,
`.local/signals/<id>/`, `.local/<id>-inspect.json`,
`.local/nd058-102-delta.json` and `.local/readiness-bench-105.json`.
Raw evidence remains local.

Framework gates from `D:/Projects/testence-s873`, debug port 0 and
fresh TEMP and TMP under `outputs/s890-20261220/tmp`.

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q --basetemp=outputs/s890-20261220/unit-temp
uv run --no-sync pytest examples -q --testence-headless --basetemp=outputs/s890-20261220/examples-temp
```

Under `outputs/s890-20261220/` see `format.log`, `lint.log`, `mypy.log`,
`unit.log` and `examples.log`. Format and lint passed on 401 files,
mypy on 132. 2,201 tests passed, four skipped, one warning from
the test of secret parameter IDs in 1,181.70 s. Five examples passed
and one skipped in 7.61 s.

## Full local replay

NextDish 1234a212, receipt d6eff5bc in
`docs/testcases/runs/2026-12-20-testence-ru115.yaml`. Last run
`nd058-105` took 397.189 s, including 19.592 s of preparation
and 374.15 s of pytest, exit 1. No browser 429 or 500 responses.
All 46 plans passed the strengthened readiness guard, 1,196 probes.
91 verified, 24 violated, no retries, missing cases or integrity errors.
Of 1,063 required observations, 1,005 passed, 49 failed and nine
were unreached in failing cases. All 1,031 shared outcomes matched
nd058-092 and all 23 additional results matched nd058-102. Shared
test durations summed to 366.168 s versus 354.088 s previously.
No measured full-suite speedup. The new case took 4.328 s. All
49 fixture workspaces and venues across the experiments were archived,
both accounts inactive per fixture. Nine retained a primary assignment,
four controls had no primary assignment and 36 had empty usage.
Kitchen verification passed. See the client suite's `.local/` files
`nd058-105-compare.json`, `nd058-105-op1.json`, `check-kitchen-105.log`,
`check905-audit.log` and `preflight/nd058-105/`.

Six failing text checks accounted for 60.039 s, including CORE-147
step s9 and CORE-148 step s12. Retain the deadlines. In CORE-269 the
external traffic and incomplete usage row failed again at events
347 and 351. Resolve expectations for amount separators and review
the external traffic on a clean environment.

## Where setup time goes

Group `test.phase` setup durations by the `menu-admin.ru.` case
prefix. Join steps before each setup end by case and step ID. The
dashboard, analytics heading and owner identity each occurred 25
times per run. These figures overlap setup and engine totals.

| Run | 27 setups, s | Median setup ms | Open dashboard s | Wait for Analytics s | Check owner s |
|---|---:|---:|---:|---:|---:|
| nd058-092 | 30.474 | 1326.6 | 5.883 | 14.243 | 0.428 |
| nd058-099 | 30.549 | 1321.7 | 5.934 | 14.339 | 0.306 |
| nd058-105 | 30.893 | 1366.5 | 5.935 | 13.986 | 0.308 |

S8-93 should separate time to render the authenticated dashboard
from Playwright observation latency. Compare the same owner path
through Vite and the built frontend. Include a wrong-owner control,
a late heading and a stale venue. Require fresh contexts, unchanged
identity, analytics and venue assertions and complete outcome parity.
Do not optimize away the identity check.
