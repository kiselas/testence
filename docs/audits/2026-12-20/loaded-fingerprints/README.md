# S8-97 and S8-98 · Fresh diagnostics on a populated page

## Question and scope

S8-95 measured 37.54 ms median for a dashboard heading snapshot during an
active owner login. On a stable local page with 250 sections, the same kind
of exact role lookup took 6.238, 6.489 and 6.725 ms median in three fresh
processes (p95 9.665, 10.224 and 10.550 ms, 32 reads each). The fixtures
differ. The difference cannot be attributed to one Playwright call. Keep
the role implementation intact. Next, instrument the page during login.

In NextDish `nd058-122` at 56fed61b, 119 of 2,787 stored step fingerprints
had a CSS description in the newly supported subset. This is an upper
bound before runtime scope, trace and driver guards. Sixteen descriptions
included 28 uses of the live region under view options, 27 dish links
and 16 password controls. The benchmark intentionally concentrates this
work. It estimates the cost of that subset only.

## S8-97 · Interrupted capture

A green UI check and the later diagnostic capture are distinct operations.
In a deterministic browser control we change the matched element's ID to
`obsolete` and remove, replace or adopt the node into an iframe between
matching and reading the match array. Before the fix each case overwrote
the last known green fingerprint. Check connectivity and owning document
after extracting a snapshot on both paths. Discard invalid results. Keep
the existing baseline, without dispatching another lookup or action. The
next ordinary step reads the replacement independently. This check does
not detect every possible change of a connected element in place.

## S8-98 · Narrow CSS diagnostics

For Playwright 1.62.0, allow one exact double-quoted attribute on the last
compound or alone, optionally below one class or ID ancestor. Require the
unmodified locator selector. Keep whitespace within values, escapes, flags,
other operators, chained attributes, scopes, frames and traces on the
existing path. Only the diagnostic read changes. Playwright still performs
the action, visibility, strictness and rendered-text check.

The browser controls compare first-match data with locator evaluation while
removing light DOM and nested open-shadow matches, including a mixed-case
input type. Across all three processes a stable button yielded `original`,
its replacement yielded `new`, a duplicate failed strictness and removal
failed visibility with an empty diagnostic. No increase in live JSHandle
or ElementHandle counts across the diagnostic-only intervals. The probe
uses private counters for measurement only.

| Process | Locator median / p95, ms | Direct median / p95, ms | Median paired saving | Faster pairs |
|---|---:|---:|---:|---:|
| 1 | 127.291 / 158.800 | 116.831 / 174.403 | 10.47% | 10/12 |
| 2 | 146.572 / 194.601 | 132.086 / 164.864 | 13.41% | 12/12 |
| 3 | 151.649 / 243.368 | 130.861 / 198.749 | 13.95% | 10/12 |
| Pooled | 147.736 / 194.601 | 129.215 / 188.317 | 12.95% | 32/36 |

Each timed replay includes 16 bound rendered-text checks, their steps,
evidence and fingerprint persistence. One warm-up block precedes six
locator/direct/direct/locator blocks in each process. Pair adjacent
opposite modes. Both modes use the connectivity guard. The summed difference
was 591.92 ms over 576 checks per mode. Process 1 had a worse p95. No
full-suite or thousand-case speedup can be extrapolated from these data.

## Reproduction

Windows 11 build 26300, Python 3.13.11, pytest 9.1.1, Chromium 151.0.7922.34.
Base 0e7976f in `D:/Projects/testence-s873`, local branch `codex/outcome-scopes`.
Use a fresh output directory for another run. Ignored receipts from this
run are under `outputs/s897-20261220` (red.log, focused.log, p1.log through
p3.log, gates.txt and per-gate logs).

```powershell
$z='D:/Projects/testence-s873/outputs/s897-20261220'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
# With the new tests applied to the base before the runtime patch
uv run --no-sync pytest -q tests/test_fingerprint_reuse.py -k 'detached_snapshot or attribute' --tb=short
# With the runtime patch
uv run --no-sync pytest -q tests/test_fingerprint_baselines.py tests/test_fingerprint_reuse.py tests/test_fingerprints.py tests/test_fingerprint_roles.py tests/test_playwright_wait.py --basetemp=$z/focused-temp --tb=short
1..3 | ForEach-Object { uv run --no-sync python bench/loaded_fingerprints.py > "$z/p$_.log" }
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q --basetemp=$z/unit-temp
uv run --no-sync pytest examples -q --testence-headless --basetemp=$z/examples-temp
```

Before implementation, seven failures (three stale writes and four cases
without the new fast path), ten passes and 22 unrelated tests deselected.
After implementation, 107 focused tests passed in 7.60 s.

Runtime commit `04e37d7`. Formatting, Ruff and mypy passed. The full
suite had 2,238 passes, four skips and one warning in 1,080.18 s. The
warning is the pytest parameter-ID exposure control in
`tests/test_secret_outside_values.py`. Headless examples had five passes
and one skip in 8.08 s. The skips remain outside the verified sample.

## Real UI follow-up

Local NextDish `codex/nextdish-testence-local` at 61ff3639, app 04f436f9.
The runner used this worktree's interpreter. CORE-268 changed a visible
retention field from 21 to 14 days. The value survived reload and fresh
API and database reads. Run `nd058-126` verified 18 assertions in 6.40 s.
`nd058-127` injected a synthetic private question into the owner's panel.
The single new failure was `training-admin.ru.core-268.screen`, event 82.
The 18 observations retained their identities. Raw input values are not
a suitable default for a public evidence log.

CORE-265 used five source records spanning two venues, jobs and cohorts.
In `nd058-128`, 17 of 52 assertions failed in 8.21 s. The form displayed
IDs instead of names, the trend showed three completions for one matching
employee, and even an empty assessment slice displayed five attempts.
The API independently reproduced the aggregation error. The negative
control `nd058-129` changed just the visible employee ID. Event 134 failed
`training-admin.ru.core-265.profile` in addition to the prior failures.
The strict byte-for-byte comparison of expectations across disposable
workspaces is inapplicable here. Separately recomputing the 28 dynamic
expectations from each run's own verified seed left all other outcomes
unchanged. This diagnostic grants no assurance to the red baseline.

Evidence is local to `D:/Projects/ai_rest_gid_nd058/tests_e2e/testence`
under `runs/<id>/run.jsonl`, `.local/<id>-inspect.json` and
`.local/nd058-126-delta.json`. To repeat an ordinary run with fresh
fixtures use the stand setup in that repository and the following command
from its suite directory. Use a new run ID for each replay.

```powershell
pwsh -NoProfile -File ./replay.ps1 -RunnerPython D:/Projects/testence-s873/.venv/Scripts/python.exe -ReadinessHttpWorkers 2 -WaitForLoginWindow -EarlyLogins -RunId nd058-next
```

## NextDish replay and paired page measurement

NextDish test revision 61ff3639, final report and benchmark at fbd269f7.
The replay command above used `-RunId nd058-130`. The app ran on Vite
8.4.2 with Uvicorn, one Chromium worker, fresh contexts, no retries.
All 51 plans prepared in 20.246 s. Pytest took 448.99 s. The wall clock
jumped during the login-budget wait, so exclude the wrapper from comparisons.
The run returned 1 with 94 verified, 26 violated, 1,154 passed assertions,
67 violations, nine unreached assertions and no integrity errors.
The first new violation in CORE-265 is step s24, event 400. See the
[observation log](../../../ru/nextdish-observations.md) for the repeated
filter, chart and assessment discrepancies.

Across the 118 common cases, test digests and 1,151 observed outcomes
matched. Summed case time rose from 378.431 to 430.061 s. Of 2,828
fingerprints, 121 matched the new attribute grammar. Joining by case,
variant, step, target, test, policy, plan and status matched all 119 prior
candidates with equal fingerprints. Their total step time rose from
6,823.7 to 8,633.1 ms, with 41 faster and the live-region median rising
from 100.0 to 143.55 ms. This includes application waits and actions.
The two runs do not establish a causal effect. No full-suite gain claimed.

To isolate the reader, open the real local dish list as the synthetic
owner, verify venue, count and dish, then pair locator/direct/direct/locator
on the stable count. One warm-up block and 24 measured blocks per fresh
process. Each slot times a separate snapshot and a bound text assertion
with its own fresh snapshot. Exclude final flush from this step timing.
The first process used the inline prototype. Rechecked its ledger with
the committed verifier. The next two used `stand.bench_count`.

| Sample | Capture median paired saving | Step median paired saving | Faster steps |
|---|---:|---:|---:|
| diagnostics130 | 38.99% | 9.07% | 30/48 |
| diagnostics130b | 37.75% | 9.83% | 35/48 |
| diagnostics130c | 33.67% | 11.96% | 38/48 |
| Pooled | 35.84% | 10.16% | 103/144 |

Pooled step median 15.935 → 13.925 ms, p95 21.989 → 21.926 ms.
All 300 bound results, including warm-up, retained matching fingerprints.
These measurements do not represent a transition while content is loading.
Run from the local NextDish suite after preparing the isolated stand.
Choose fresh directories and respect the login budget. Receipts are
`.local/diagnostics130{,b,c}/samples.json` and the adjacent run ledgers.

```powershell
. ./stand/local.ps1
$tv="D:/Projects/testence-s873/.venv/Scripts/python.exe"
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
uv run --no-project --python $tv python stand/compare.py runs/nd058-122 runs/nd058-130
uv run --no-project --python $tv python -m stand.analytics_evidence runs/nd058-128 runs/nd058-129
uv run --no-project --python $tv python -m stand.bench_count .local/diagnostics-next
```

## Next experiments

* **S8-99**. Bind `expect_value` to a plan without recording sensitive
  input. CORE-268 currently needs an additional read and custom assertion
  at three checkpoints. Require visible, unique controls, distinct zero
  and empty values, a stale value after reload, hidden and duplicate fields
  and a redaction control. Compare per-step median, p95 and evidence events.
  Keep unbound behaviour compatible. Preserve the independent API and
  database observations.
* **S8-100**. Measure snapshots during active login and scope resolution
  separately. Reject a faster scoped lookup if duplicate parent handling,
  shadow ordering, frames or the native strict action changes. Retain small
  gains when the paired measurements reproduce and controls agree.
