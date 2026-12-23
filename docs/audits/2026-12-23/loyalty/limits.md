# S8-221 · Guest-only signals alongside two distinct failures

23 December 2026. Windows RU, Chromium 151.0.7922.34 headless,
Playwright 1.62.0, single worker. Testence e21a60d on codex/outcome-scopes.
NextDish 04f436f9, frontend da400a5d, tests a6640815 on
codex/nextdish-testence-local, mirrored to the shared suite. No release,
CI, application changes or external delivery. Stand stopped 03:05 UTC+3.

Run from tests_e2e/testence in the isolated NextDish checkout. LOYALTY.md
under CORE-322 contains startup, environment, exact replay and inspection
commands. See specs/loyalty-limits.md, test_loyalty_limits.py, loyalty_limits.py,
stand/window_db.py, stand/loyalty_db.py and stand/check_limits.py. A fresh
guest for each programme and two operators use independent sessions. The
first operator cancels one 12-point request against 62.50 RUB. The guest
rejects a second request for the same amount. Compare the intent identities,
read two real countdowns, check the network rate and query fresh storage.
The visit programme uses synthetic history with one active and one expired
grant. It changes only the test member's window start after verifying ownership.

| Run | Seconds | Passed / 59 | Observed requests | Signal bytes |
| --- | ---: | ---: | ---: | ---: |
| nd058-411 | 17.61 | 58 | 101 | 1492 |
| nd058-412 | 26.34 | 57 | 110 | 1816 |
| nd058-413 | 17.72 | 58 | 99 | 1279 |

All three runs reached and bound all 40 UI checks and evaluated 19 additional
checks. No integrity errors. All three are violated. The checks for the expired
operator row fail on both the missing explanation and the remaining action
(loyalty.ru.core-322.operator.expired). Two responses return issued, only one
permits redemption. The guest UI separates the grants correctly. ND-063 tracks
the operator defect. Code inspection only at f0bb3947. No redemption attempted.
The injected limits-stale control displays the old guest progress in the expired
window. Only loyalty.ru.core-322.expired.progress is newly violated. Removing
the control restores the original result. No skipped assertion or weakened
expectation. OTP budget required 878386 ms before 413, outside the test time.
Do not reset counters or infer full suite timing.

## Network and coverage

The primary summary had no errors in every run. The optional sibling reports
show 401 before guest authentication and two 422 responses on cash-events
in each run. One batch starts during guest.reject and one outside any named
step. ND-062 has an independent reproduction. Do not blame the guest rejection
for the batch. The visit-events 422 appeared only in 412. Two pending GETs in
411 and 412 were absent in 413. No capture limit hits. Unlabeled 404s remain
unclassified. No URLs, payloads, PINs or phone numbers in the sidecars.
Approval, PIN consumption, device and load claims remain outside this fixture.

Local paths are runs/nd058-411 through 413, .local/signals/nd058-<id>/
test_loyalty_limits.roles.json and the primary test_loyalty_limits.json.
In Testence outputs/s8155-20261221 see cycle-411.json and harness-221.log,
collect221.log, 221-ready.log. In NextDish see .local/nd058-221-readiness.
Preparation of 91 plans covered 160 cases in 7.20 s. 160 collected in
8.19 s, 1723 offline checks passed in 9.41 s. 39/68 critical RU browser
cases and 160/459 RU browser cases authored. Last full replay remains 134.

After loading the environment documented in NextDish LOYALTY.md:

```powershell
$checks=@(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py' | Sort-Object Name | ForEach-Object {"stand/"+$_.Name})
uv run --no-project --python $tv python registry.py
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-221 --tb=short
uv run --no-project --python $tv python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-221
uv run --no-project --python $tv python -m stand.review_cycle runs/nd058-411 runs/nd058-412 runs/nd058-413 specs/loyalty-limits.md limits-stale loyalty.ru.core-322.expired.progress
```

Use new temporary paths on replay. The review intentionally exits 1 on this
red baseline and writes a valid delta. Check that the only new failure is the
injected progress defect. Next repeat CORE-322 and CORE-299 after ND-063 is
fixed. Continue P0 CORE-340 and CORE-341, and [S8-119](row.md) for per-field
proof. For diagnostics, measure what remains pending at closing time without
waiting unconditionally for background requests or reassigning them to a click.
