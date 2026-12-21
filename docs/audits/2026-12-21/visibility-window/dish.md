# S8-151 · Separating dish count readiness and confirmation

The [earlier paired menu runs](menu-text.md) had a slow step s11 in
CORE-063. Those runs contain no renderer timestamps. We cannot
retroactively assign that 499 ms delay to the application or the driver.
These are new observations. No changes to the engine, plans or app.

## What the observer measures

[DishClock](dish_clock.py) attaches before navigation to the owner's
main frame on the isolated local stand. Chromium runs the observer
in its own world. It accepts only the seeded four counts used by
`kitchen.py` and `test_menu_admin.py`. The current Dishes.vue template
provides one direct text node inside the polite live region. Require
one match, a visible box with nonzero opacity along the ancestor chain,
and a nonempty client rect for the text. If a visibility transition
is pending, sample on animation frames too. Layout eligibility is not
a compositor receipt. Mutation sampling and layout reads can affect
the page. Do not mix the observed and unobserved timing series.

The [optional probe](nd_strict.py) measures the unmodified assertion
call. Four post-call clock brackets use the same unique document
context and allow 1 ms clock rounding. Intersect the brackets, use
their midpoint and report the remaining half width. Persist only
relative transitions and match state for the requested seed. No
synchronous probe traffic is added during the measured wait.

If the final continuous match was present before the call, assign
zero pre-match time. If it appeared during the call, split the
duration at that timestamp. Clamp to the call interval and label a
start inside clock uncertainty separately. Count the remainder as
confirmation latency including delivery. Reject an absent match,
a document swap, a lost signal during the call, nonfinite timestamps,
a width above ±5 ms or an impossible timeline. The p95 bounds apply
only to clock uncertainty, not host load or sampling error.

The [review](dish_review.py) checks the exact target in the matching
case, variant, attempt, proof and step against the original ledger.
It requires every one of the 23 counters in every run. Eight damaged
receipts per run cover missing, late, mismatched, misattributed,
unstable, imprecise, nonfinite and wrong-duration observations.

## Synthetic controls and matched replay

[Controls](dish_controls.py) use disposable data documents with an
independent main-world timestamp. Ready, late, replaced, and late
220 ms pulse cases passed in both modes. The expired pulse, stale
count beside a matching neighbor, hidden fragment, transparent
text and hidden duplicate could not supply a valid receipt. Duplicates
still raised Playwright strictness. The initial ready setup in
`controls1.log` did not establish the required phase. In the revised
setup the ready signal precedes the call by a deliberate 30 ms outside
the timed region. No live wait changed. Both modes passed all 16
browser controls in `controls2.log`.

[Replay](dish_replay.py) uses the 46 pre-match intervals from the
first two observed runs, rounded to milliseconds. Each arm gets the
same timer on a fresh document. Test an in-place change and a node
replacement for delayed cases, paired execution in both orders,
seed 8151. Zero-delay cases always start ready. Check each update
against a separate main-world timestamp, including the final visible
count and correct document. The [pair review](dish_pairs.py) requires
every schedule slot and its opposite-order counterpart. The first
attempt stopped before measurement because the reader expected five
fields after clock bounds added two. The error remains in `synth-a-0.log`.

| Series | Pairs | Faster | Total ms before → after | Confirmation p95 ms |
| --- | ---: | ---: | ---: | ---: |
| B, first assertion | 184 | 149 | 12790.71 → 12342.60 | 29.94 → 25.23 |
| C, after a visible neighbor check | 184 | 166 | 11513.08 → 11026.40 | 20.32 → 18.75 |
| D, current vs extended second interval | 184 | 93 | 10973.68 → 10829.56 | 17.89 → 8.49 |

B and C compare two reads with one. In the 76 ready pairs the
single-read median was 22.22 ms on a fresh document and 5.76 ms
after a separate visible check. That check was outside the timer.
Adding work just to move its cost would not demonstrate a net saving.
In C, on the 108 delayed pairs alone, p95 confirmation increased
from 21.23 to 29.99 ms. All seven combined lags above 22 ms came
from the 101–105 ms schedules.

D tests that specific hypothesis on the same timings. Treat it as
exploratory. The installed 1.62.0 driver in
`playwright/driver/package/lib/coreBundle.js` trims polling intervals
above a fifth of the wait budget in `retryWithProgressAndBackoff`.
A 100 ms window admits a 20 ms pause. A shorter one does not.
The isolated variant extends only the second native interval from
85 to 95 ms under the same 1500 ms deadline. Of 16 pairs scheduled
for 101–105 ms, 14 were faster and p95 lag fell 29.29 → 5.64 ms.
Among 16 later pairs, only five were faster and p95 grew from 19.21
to 34.81 ms. Across all 184, elapsed p95 rose from 138.51 to 144.13
ms. Moving the boundary transfers the cost to other updates.
**Reject D** and retain the original windows. No runtime change.

## Local results

| Run | Reads | Gate + preflight s | Pytest s | Ready / delayed | Until eligible ms | Confirmation ms | Confirmation p95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| nd058-225 | two | 30.16 | 66.02 | 10 / 13 | 1205.13 | 249.30 | 15.60 |
| nd058-226 | one | 258.03 | 64.82 | 9 / 14 | 1220.74 | 146.15 | 9.26 |
| nd058-227 | one | 260.10 | 62.25 | 6 / 17 | 1646.84 | 178.64 | 15.39 |
| nd058-228 | two | 262.06 | 63.11 | 6 / 17 | 1457.08 | 274.02 | 17.23 |

The four gate times include 0, 227.201, 228.266 and 232.417 seconds of
requested login-counter expiry. The last three include idle time used
for analysis. No counter was edited. The stand was stopped after 228.
All three containers exited successfully, the verified local listeners
stopped and all nine ports were clear.

- Confirmation improved in 41/46 pairs, from 523.31 to 324.79 ms
  total (37.94%). Its median fell from 10.22 to 6.54 ms. The two
  p95 estimates were 17.23 and 15.03 ms. Their clock ranges overlap
  (15.78–18.68 and 13.53–16.53 ms). Neither order showed worse p95.
- Time to layout eligibility increased from 2662.22 to 2867.58 ms.
  This accounts for 89.83% of the combined-mode counter duration.
  The whole counter check was essentially flat, 3185.53 → 3192.37 ms
  (+0.21%). Clock half width never exceeded 2.39 ms.
- The 27 pairs delayed on both sides had confirmation latency of
  351.46 → 235.15 ms, a 33.09% drop. For 12 pairs ready on both
  sides it was 79.78 → 49.07 ms. Seven changed readiness class.
  No sample was discarded. None fell in the boundary class.
- All successful text calls (360 per mode) took 6977.89 → 5975.74 ms
  (14.36% less). Among the 116 bound successes per mode, total time
  fell 1261.39 → 1016.10 ms but p95 rose 13.35 → 15.29 ms.
  The previous uninstrumented suite comparison went in the opposite
  direction to this series' 1.60% pytest reduction. No general
  end-to-end speedup is established.

Each run exited 1. All 97 required assertions reached a verdict, with
67 UI, 19 API and 11 custom observations. 22 cases were verified and
one violated. CORE-041 retained the missing seasonal tag in the guest
UI (`menu-admin.ru.core-041.tag`, s28) and fresh public catalogue
(`menu-admin.ru.core-041.published`, event 575). Owner storage passed.
Both strict comparisons matched 660 steps, 139 click fingerprints and
181 text checks, then exited 1 on seven changed expected API identifiers.
ID-only checks passed in both orders. The exact reports remain red.
The two pairs each rejected 14 corrupted text traces, four collateral
changes and 16 corrupted clock receipts.

## S8-152 · Navigation and heading readiness

[Visibility analysis](menu_visibility.py) also checks 221–224.
The 115 visible steps per run reconcile to per-attempt engine counts.
The script verifies the two known heading targets against the preceding
action and matches exact step identities across all eight runs.
Five controls reject wrong heading, wrong entry, missing or failed
step and counter drift. Durations include step recording. Never add
them to the overlapping engine timers.

| Path | Steps per run | Mean heading or other visible step total per run ms | Median per step ms | p95 ms | Mean preceding actions total per run ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| New owner context → dashboard | 21 | 11197.2 | 523.6 | 659.4 | 4602.6 |
| Form sign-in → dashboard | 2 | 1383.2 | 539.2 | 1096.6 | 137.4 |
| New storefront tab → venue | 8 | 2651.2 | 312.4 | 429.9 | 1757.2 |
| Other visible checks | 84 | 2871.8 | 11.8 | 168.0 | — |

Prioritize the 21 direct dashboard entries. In the next experiment
separate document loading, appearance of the expected heading, and
completion of the role check. Record only timing and aggregate resource
counts. Include the preceding navigation in the measured interval.
Keep fresh owner contexts, both UI logins, separate tabs, all role
locators and the full 97 outcomes. Exercise a stale heading, a hidden
copy, a duplicate, a late navigation and a different tab. Require
lower combined navigation and heading duration in both orders without
a p95 regression beyond uncertainty. First reproduce the reference
with the commands below and fresh IDs.

## Method and commands

Testence `6ed123b` with the opt-in clock in this directory on Windows 11 build 26300, CPython 3.13.11,
Playwright 1.62.0 with headless Chromium 151.0.7922.34.
NextDish `9bc83088`, local branch `codex/nextdish-testence-local`.
One worker, browser reuse within each process, no CI. The
[probe](nd_strict.py) records timings, step and assertion identifiers,
target kind, exactness and native wait counts on the loopback stand.
No page text, selector values or traffic are written to the timing log. Only the
baseline selects the two-stage branch before the first read. Neither
mode replays failed actions. Each run has its own login gate, read-only
preflight, process, fresh data, local journal and temporary directory.

Use unused IDs and fresh shells in the isolated NextDish checkout.
The stand requires its local setup and cached dependencies. Confirm
there is no root .env, no active nd058-testence service and no listener
on the stand ports. Start from the root of the isolated checkout.

```powershell
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
pwsh -NoProfile -File tests_e2e/testence/stand/start.ps1 -AppPython D:/Projects/ai_rest_gid/.venv/Scripts/python.exe *> tests_e2e/testence/.local/nd058-225-start.log
```

From `tests_e2e/testence` with the same runner path, execute the
following block separately for each pair of ID and mode.

```powershell
Set-Location ../..
$env:TESTENCE_DEBUG_PORT='0'
. ./tests_e2e/testence/stand/local.ps1
$env:ND058_BANQUET_REUSE='0'
$id='nd058-225'
$mode='two'
# Remaining ID and mode pairs in chronological order:
# nd058-226 combined, nd058-227 combined, nd058-228 two.
$app=(Get-Location).Path
Set-Location tests_e2e/testence
$env:PYTHONUTF8='1'
$env:TEMP=(Resolve-Path .local/tmp).Path
$env:TMP=$env:TEMP
. ./stand/credentials.ps1 -AppRoot $app -RunnerPython $tv
$ErrorActionPreference='Stop'
$pfx=@('run','--no-project','--python',$tv)
$env:ND058_RUN_ID=$id
if((Test-Path "runs/$id") -or (Test-Path ".local/tmp/$id")){throw 'used ID'}
Get-Date -Format o
uv run --no-project --python $env:ND058_APP_PYTHON python -m stand.login_window *> ".local/$id-window.log"
if($LASTEXITCODE){throw 'login window'}
uv @pfx python registry.py --registry "$app/docs/testcases/suites" --prepare ".local/preflight/$id" --http-workers 1 --read-only *> ".local/$id-prep.log"
if($LASTEXITCODE){throw 'preflight'}
Get-Date -Format o
$env:PYTHONPATH='D:/Projects/testence-s873/docs/audits/2026-12-21/visibility-window'
$env:PYTEST_ADDOPTS='-p nd_strict'
$env:ND_DISH_CLOCK='1'
$env:ND_TEXT_MODE=$mode
$env:ND_TEXT_TRACE=(Join-Path $env:TEMP "$id-text.jsonl")
if(Test-Path $env:ND_TEXT_TRACE){throw 'trace exists'}
uv @pfx testence run --project . --run-id $id -- test_menu_admin.py test_menu_tags.py --testence-headless --testence-browser-reuse --basetemp=".local/tmp/$id" -q --tb=short --durations=4 *> ".local/$id-replay.log"
$rc=$LASTEXITCODE
exit $rc
```

From Testence, preserve the strict exit status separately from the
ID diagnosis. Local receipts are under `runs/<id>`,
`.local/tmp/<id>-text.jsonl`, `.local/preflight/<id>` and
`.local/<id>-*.log` in the suite. No raw artifacts in source control.

```powershell
$z='D:/Projects/testence-s873/outputs/s8151-20261221'
$d='docs/audits/2026-12-21/visibility-window'
$s='D:/Projects/ai_rest_gid_nd058/tests_e2e/testence'
uv run --no-sync python "$d/nd_collection_review.py" "$s" nd058-225 nd058-226 *> "$z/nd151a-review.log"
uv run --no-sync python docs/audits/2026-12-21/nextdish-role/check_ids.py "$s/runs/nd058-225" "$s/runs/nd058-226" *> "$z/nd151a-ids.log"
uv run --no-sync python "$d/nd_collection_review.py" "$s" nd058-228 nd058-227 *> "$z/nd151b-review.log"
uv run --no-sync python docs/audits/2026-12-21/nextdish-role/check_ids.py "$s/runs/nd058-228" "$s/runs/nd058-227" *> "$z/nd151b-ids.log"
uv run --no-sync python "$d/dish_review.py" "$s" 225 226 228 227 *> "$z/nd151-clock.log"
uv run --no-sync python "$d/menu_visibility.py" "$s" 221 222 223 224 225 226 227 228 *> "$z/nd151-visible.log"
uv run --no-sync python "$d/menu_groups.py" "$s" 225 226 228 227 *> "$z/nd151-groups.log"
```

With a fresh output directory and the same variables, use the
following serial synthetic commands. Run B, C and D after 225
and 226 have produced their receipts. In this series they fit into
the idle portion of subsequent login gates and finished before the
preflight. Each invocation uses a fresh browser and an ephemeral port.

```powershell
$env:TESTENCE_DEBUG_PORT='0'
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
uv run --no-sync python "$d/dish_controls.py" *> "$z/controls2.log"
foreach ($i in 0,1) {
    $flags=@()
    if ($i) { $flags=@('--reverse') }
    uv run --no-sync python "$d/dish_replay.py" "$s" "$z/synth-b-$i.jsonl" 225 226 @flags *> "$z/synth-b-$i.log"
}
foreach ($i in 0,1) {
    $flags=@()
    if ($i) { $flags=@('--reverse') }
    uv run --no-sync python "$d/dish_replay.py" "$s" "$z/synth-c-$i.jsonl" 225 226 --primed @flags *> "$z/synth-c-$i.log"
}
foreach ($i in 0,1) {
    $flags=@()
    if ($i) { $flags=@('--reverse') }
    uv run --no-sync python "$d/dish_replay.py" "$s" "$z/synth-d-$i.jsonl" 225 226 --primed --shift @flags *> "$z/synth-d-$i.log"
}
uv run --no-sync python "$d/dish_pairs.py" "$z" "$s" bcd 225 226 *> "$z/nd151-bcd.log"
```

Audit-only changes. Formatting and lint passed across 455 files,
mypy across 136 and 14 documentation checks passed. The full runtime
regression is recorded in [S8-149](strict.md).

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc151" --tb=short *> "$z/doc151.log"
```
