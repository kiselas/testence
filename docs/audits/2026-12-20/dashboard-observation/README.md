# S8-93 to S8-96 · Dashboard observation and bound controls

Measured on 2026-12-20 with the disposable NextDish RU stand, application
04f436f9, Testence 9a2aeeb (runtime 235b448), Python 3.13.11, Windows 11,
pytest 9.1.1, Chromium 151.0.7922.34, Playwright 1.62.0 and Vite 8.4.2.
Only synthetic owners. No external pilot or CI results.

## S8-93 · Where dashboard time goes

In nd058-117 the 27 menu administration setups took 31,747.1 ms in total.
Across 25 dashboard opening steps the navigation consumed 6,104.3 ms,
the wait for the heading 15,054.1 ms and the owner identity check 314.1 ms.
In nd058-109 the same sums were 6,212.2, 14,133.3 and 295.1 ms.
Group `step.end.duration_ms` by `step.start.intent` and case ID before
the setup phase ends. A long wait can include rendering and driver backoff.

The separate probe uses one form sign-in, a new context and a session
cookie for each navigation. After one warmup in each arm, run four
dev / bundle / bundle / dev blocks, pairing neighboring opposite modes.
Both modes require the exact heading, signed-in email, a unique venue
option and the visible selected venue. Before the series a hidden
heading, wrong owner and wrong venue must all fail and a delayed
heading must pass once it appears. Keep the application and its network
intact. This experiment contributes no coverage.

Use requestAnimationFrame in the new document to sample the first
non-empty box with visible CSS visibility and exact heading text. This
is a proxy for rendering. The first matching frame can follow the
Playwright observation. The signed difference from that sample to a
browser performance.now() read after the DSL returns includes evidence
and messaging overhead. It can be negative and cannot be equated to
pure driver cost. Total duration includes that extra reading and the
owner and venue checks. The experiment excludes context creation and
teardown, login, build time and local rate-limit waiting.

At NextDish 9a380b32 run the following in a new PowerShell from the
suite while the disposable stand is up. Output under
`.local/menu-bcded8d117874dfab2b3cf384ee27d51/samples.json`.
An initial attempt after the full run exhausted the owner's login budget
before sampling, see `.local/probe917-login.log`. Added the local expiry
gate. Its 257.604 s wait and the 2.906 s build are outside the table.

```powershell
pwsh -NoProfile -File ./stand/bench_menu.ps1 -RunnerPython $tv -Dashboard
```

| Metric, median in ms | Dev | Bundle |
|---|---:|---:|
| Navigation | 232.71 | 99.70 |
| Heading frame from time origin | 659.10 | 337.85 |
| DSL heading wait | 558.19 | 370.60 |
| Receipt minus frame | 124.35 | 130.00 |
| Identity and venue | 49.10 | 51.19 |
| Navigation through venue | 840.43 | 522.58 |

The bundle was faster in all eight pairs. Median per-pair saving was
38.79% for navigation through venue, 34.78% for the heading wait and
49.53% for the first sampled heading frame. No reported request or
console errors in the 18 samples. At this scale rebuilding for one
navigation would cost more than the saving. Validate parity across the
suite, including demo traffic and mobile checks, before changing servers.

## S8-95 · Observation cost

A standalone Chromium probe used an initially hidden h1 made visible
after a fixed delay. Read performance.now() straight after the exact
role check. Three ABBA blocks per delay on one page. Stock sends the
normal wait, the experimental arm uses the existing text candidate
helper in memory instead. The probe additionally verifies visibility
after each receipt. Medians in milliseconds.

| Requested delay | Stock | Experimental |
|---|---:|---:|
| 0 | 9.60 | 4.40 |
| 235 | 7.30 | 5.55 |
| 425 | 51.20 | 50.65 |

`uv run --no-sync python outputs/s895-20261220/probe.py` in the
Testence worktree writes `outputs/s895-20261220/results.json`.
The small page alone does not reproduce the dashboard lag. Keep
the normal standalone visibility path. Omitting handle adoption risks
losing a context-loss signal, as noted in
[the earlier assertion study](../../2026-12-19/assertion-costs/README.md).

### Split the application wait

In NextDish e30ce5c3 use the isolated RU stand and the script below.
This follow-up creates a temporary owner of a single coffee shop.
It does not reuse the bistro owner's account. Keep these observations
separate from the two-mode experiment. The script wraps the original
visibility calls, fingerprint capture and writer without changing
return values. It samples long tasks and animation frame gaps on the
page. Every sample checks the exact heading, identity and venue.

```powershell
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$bench = Join-Path .local ("phases-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $bench | Out-Null
uv run --no-project --python $tv python -m stand.bench_dashboard_phases $bench
```

See `.local/phases-337d64172b3b4483aeacac1fabcb0fe8/phases.json`
before splitting capture and writer (200 ms median receipt lag) and
`.local/phases-f372f30b87c24de9adf8914f195973bd/phases.json` after.
One warmup and eight measured fresh contexts per series. No console
or network errors in either set. Both test accounts disabled and
workspaces archived. Medians from the second probe in milliseconds.

| Scope | Median | Maximum |
|---|---:|---:|
| Engine visibility call | 629.45 | 653.34 |
| Receipt minus heading frame | 207.35 | 214.60 |
| After engine until DSL returns | 37.93 | 62.59 |
| Fingerprint capture | 37.54 | 62.26 |
| Writer emit for both step events | 0.65 | 0.84 |
| Clock read round trip | 2.14 | 2.23 |

The medians overlap and cannot be summed. In seven of eight contexts
a long task of at least 50 ms started within 60 ms after the heading
frame. Seven of eight waits needed five native windows. The observations
do not establish which work caused these tasks or how much time can
be saved by changing polling. Keep checks and diagnostic capture intact.

### S8-97 hypothesis

Profile fingerprint resolution on a loaded page using the same stable,
replaced, detached and duplicate controls. Record median, p95 and retained
handles. Compare the resulting fingerprints and error classes for every
variant before accepting even a small improvement. Reject stale or missing
evidence. The writer is a lower priority on the evidence above.

## S8-94 · Authoring state checks

In the read-only Academy scenario `training-admin.ru.core-256`,
a missing form field consumed two consecutive ten-second timeouts.
In nd058-111 the accessible names of time zone and mode were incomplete.
Steps s60, s61, s72 and s73 waited for two fields in a soft group.
See `runs/nd058-111/test_academy_expired.py__test_academy_expired/pack/aria.txt`.
The earlier nd058-110 stopped at s41 on a wrong heading level in a group card.
Corrected the locators against the form and scoped accessible heading.
Kept the expected options, permissions, history and independent reads.

`Actions._ui_check` waits for visibility, checks enabled or disabled, then
rechecks visibility for a bound state assertion. An unbound state check
takes a different path. In nd058-112 there were 27 adjacent pairs of an
unbound visibility step and a bound disabled step on the same target.
Removed 26 redundant visibility steps. The remaining one prepares an
explicit fault injection before the final assertion. The ledger does
not represent this intervening control as a DSL step. A suggestion to
review the source is appropriate. Automatic deletion would be unsafe.

| Metric | nd058-112 | nd058-113 |
|---|---:|---:|
| pytest seconds | 6.78 | 5.93 |
| DSL steps | 86 | 60 |
| timed operations | 139 | 113 |
| expect_visible count | 56 | 30 |
| expect_visible ms | 967.8 | 861.4 |
| total engine waits ms | 4,027.2 | 3,434.2 |
| required assertions passed | 49 | 49 |

Align the ordered `step.start.intent` lists using Python SequenceMatcher.
Every difference was a single deletion ending in ` visible` immediately
before the same target with ` disabled`. Joining those deleted step IDs to
`step.end.duration_ms` gives 291.5 ms total, 10.5 ms median and 27 ms maximum.
One pair cannot establish a wall-time gain. Clicks alone went from 650.1 to
229.6 ms. No such adjacent pairs were found in the prior 116-case nd058-109.

At d546da2c both controls only broke `training-admin.ru.core-256.save`
on s60, event 202. The first saw an enabled button and the second timed
out on visibility. All 49 observations were present with one violation,
no integrity errors and the API refusal and fresh database read still
passing. Compare `.local/nd058-113-delta.json` and
`.local/nd058-113-hidden-delta.json`. The good run recorded 43 UI,
three API and three custom observations. No changes to the runtime.

From the local suite with the isolated RU environment loaded, use fresh
run IDs and the same paths relative to `tests_e2e/testence`.

```powershell
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
uv run --no-project --python $tv testence run --project . --run-id nd058-113 -- test_academy_expired.py --testence-headless --testence-browser-reuse --basetemp=.local/tmp/nd058-113 -q --tb=short --durations=4
uv run --no-project --python $tv testence run --project . --run-id nd058-114 --control unlocked-save -- test_academy_expired.py --testence-headless --testence-browser-reuse --basetemp=.local/tmp/nd058-114 -q --tb=short --durations=4
uv run --no-project --python $tv testence run --project . --run-id nd058-115 --control hidden-save -- test_academy_expired.py --testence-headless --testence-browser-reuse --basetemp=.local/tmp/nd058-115 -q --tb=short --durations=4
uv run --no-project --python $tv python stand/compare.py runs/nd058-113 runs/nd058-114 --control-delta unlocked-save
uv run --no-project --python $tv python stand/compare.py runs/nd058-113 runs/nd058-115 --control-delta hidden-save
```

## Full replay and isolation

Run using PowerShell in the isolated NextDish checkout. Set `$tv` to
`D:/Projects/testence-s873/.venv/Scripts/python.exe`. Use a new run ID.
Run ND-058 full replays sequentially. Every login extends the local
300-second window. Shared IP and per-email budgets are 30 and five.
The local option waits for actual expiry before preparation, reads
only the synthetic Redis on loopback and never resets counters.

```powershell
pwsh -NoProfile -File ./replay.ps1 -RunnerPython $tv -ReadinessHttpWorkers 2 -WaitForLoginWindow -RunId nd058-117
uv run --no-project --python $tv python stand/compare.py runs/nd058-109 runs/nd058-117
uv run --no-project --python $tv testence timing runs/nd058-117 --json
uv run --no-project --python $tv testence timing runs/nd058-117 --aggregate --json
```

Stopped nd058-116 after 43 completed cases and 13 HTTP 429 responses.
This incomplete run had integrity errors and provides no acceptance.
In nd058-117 at 3f399067, explicit waiting took 121.887 s, preparing 48
plans took 14.077 s and pytest took 384.25 s out of 524.724 s wall time.
No 429s or integrity errors. Of 117 cases, 93 verified and 24 violated.
Of 1,133 required checks, 1,075 passed, 49 failed and nine were never
reached. Six failed text waits used 60.051 s. Exit 1. All 1,075 previously
observed outcomes across 116 common cases matched nd058-109, and all 49
new ones matched nd058-113. No skipped scenarios or weakened checks.
See NextDish c4a9803c, `docs/testcases/runs/2026-12-20-testence-ru117.yaml`
and `tests_e2e/testence/.local/nd058-117-compare.json`. The client
harness passed 210 checks including seven local budget controls.
Framework changes here are documentation only. Runtime verification
is recorded in [S8-92](../readiness-window/README.md).

## S8-96 · Leave the login window free for the next run

NextDish baseline 39764711, early scheduling 56fed61b, reports and
phase diagnostics e30ce5c3 on `codex/nextdish-testence-local`.
Move five late sign-ins to the front of the local suite on request.
All actions, credentials, browser context boundaries and server limits
remain the same. Keep the expiry gate. The opt-in collection hook
preserved all 118 distinct pytest IDs and the relative order of the
other 113. Both runs made the same 16 login requests by case ID and
status, 14 HTTP 204 and two expected 400 responses. No login retries.
The source event times estimate the interval since the last click.
Independently read the remaining expiry on loopback Redis.

| Metric, seconds | nd058-121 | nd058-122 |
|---|---:|---:|
| Wait for preceding activity before preparation | 228.206 | 148.259 |
| Prepare 49 plans | 14.781 | 15.173 |
| pytest | 380.26 | 381.73 |
| Last sign-in click end from ledger start | 358.422 | 64.015 |
| Time from that step until ledger end | 21.716 | 317.630 |
| Observed counter expiry after run | 271.197 | 0 |

The first expiry reading was five seconds after completion, the second
immediately after completion. This saves idle time before back-to-back
runs on this stand. The single replay itself took 1.47 s longer in pytest.
Earlier activity explains the different initial waits. Do not extrapolate
to live customer tests, shorter suites or hosts with different limits.

Both runs exited 1. Same 93 verified and 25 violated, 1,101 passed
assertions, 50 failed and nine unreached. Identical plans, test digests
and all 1,151 observed results. No integrity failures, duplicates,
429s or omitted tests. The one difference in per-test console and
method/status counts occurred on CORE-005 with two dashboard stats 403s
instead of one and three extra console errors. Both patterns existed
in the original order in nd058-106 and nd058-109. Investigate separately.

The new violation is `training-admin.ru.core-263.keyboard`, s37, event
690 in nd058-121 and 1008 in nd058-122. The upload button is disabled
in read-only mode. Tab from search through the two filters and press
Enter at the file input. Chromium opens a chooser which the test cancels.
No file is sent. Publication and archival requests were denied with
403, and fresh reads verified both stored versions. A stale preview
control added just `.first` on s34 in nd058-120 versus nd058-119.
See `.local/nd058-119-delta.json`. All 243 local harness checks passed.
At bc077dcc the total reached 246 with checks of three compact reports.
Previously six groups of failures were referenced without descriptions.
Added reproductions and provisional priorities. All 15 references in the
latest receipt resolve. Compared with e30ce5c3, only the six additions
to the defect list changed in each report. All results match the ledgers.

```powershell
pwsh -NoProfile -File ./replay.ps1 -RunnerPython $tv -ReadinessHttpWorkers 2 -WaitForLoginWindow -RunId nd058-121
pwsh -NoProfile -File ./replay.ps1 -RunnerPython $tv -ReadinessHttpWorkers 2 -WaitForLoginWindow -EarlyLogins -RunId nd058-122
uv run --no-project --python $tv python -m stand.login_timing runs/nd058-121 runs/nd058-122
uv run --no-project --python $tv python stand/compare.py runs/nd058-121 runs/nd058-122
```

The two local receipts are `docs/testcases/runs/2026-12-20-testence-ru118.yaml`
and `docs/testcases/runs/2026-12-20-testence-ru118-order.yaml`.
The suite README includes exact controls, verification and checkout
instructions. Always use new IDs. There are 999 uncovered case/profile
pairs out of 1,117, including the entire INTL profile.
