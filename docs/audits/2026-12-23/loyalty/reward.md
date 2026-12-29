# S8-217 · A reward can appear before its action is enabled

23 December 2026. Windows RU, Chromium via Playwright 1.62.0, Testence
8d44e1d, one worker. NextDish application 04f436f9, frontend tree da400a5d,
tests 17da84f0 on codex/nextdish-testence-local. No CI or product changes.
See tests_e2e/testence/LOYALTY.md for the stand, credential setup,
Invoke-LoyaltyCase commands and assertion IDs.

## Field case

In CORE-299 a second qualifying visit earns one reward. The operator
requests redemption, the guest approves and the operator enters the
displayed PIN. Bind the intent to the grant across six fresh DB reads.
Check both histories and the method in the operator's fresh history response.
The separate CORE-295 consent ordering failure remains open.

385 passed 34 checks. Attempt 386 stopped at the eleventh assertion
loyalty.ru.core-299.issued.status before injection. The status was already
Доступна while the action was disabled. The UI updates the selected member
before completing the refresh. Added a bound issued.enabled expectation,
keeping the exact scoped action and status read. No interaction retry.

| Run | pytest s | issued.enabled ms | Verdict |
| --- | ---: | ---: | --- |
| 387 | 13.09 | 25.1 | verified 35/35 |
| 388 | 10.48 | 53.4 | only loyalty.ru.core-299.guest.active failed |
| 389 | 7.55 | 47.1 | verified 35/35 |

Each reached 22 UI and 13 custom observations. The injected active copy
sat beside the correct consumed entry after reload. The other claims
including the debit count still passed. Cleanup left all five accounts
inactive, four consumed grants and one unspent. Scanner regression 390
verified 19/19 in 5.73 s. No full rerun after fixture changes.

## Reproduce the readiness boundary

From Testence with TESTENCE_DEBUG_PORT=0 run
`uv run --no-sync python docs/audits/2026-12-23/loyalty/button.py`.
This local DOM probe uses a CSS target to isolate enabled semantics from
role resolution. Each row is a single observation. Durations cover only
the native Testence expectation with a 900 ms budget.

| State | Immediate is_enabled | expect_enabled | Combined snapshot | ms |
| --- | --- | --- | --- | ---: |
| ready | yes | yes | yes | 4.0 |
| six frames | no | yes | yes | 119.0 |
| replacement after six frames | no | yes | yes | 123.2 |
| wrong label | yes | yes | no | 1.5 |
| hidden | yes | yes | no | 2.7 |
| spent | yes | yes | no | 1.6 |
| permanently disabled | no | no | no | 912.9 |

The sample checks presence, visibility, label, status and enabled state
together after the wait. It does not prove clickability or persistence.
Next test a single bounded predicate on alternating incompatible states,
duplicate and wrong-row controls. Require zero false accepts and compare
p50/p95 and browser calls against the separate checks.

## Preparation

In NextDish tests_e2e/testence with the LOYALTY.md environment run

```powershell
uv run --no-project --python $tv python registry.py --prepare .local/nd058-217-readiness --read-only
$env:PYTHONPATH="$pwd;$env:PYTHONPATH"
uv run --no-project --python $tv python "$fw/docs/audits/2026-12-23/loyalty/costs.py" .local/nd058-217-readiness
```

All 89 plans ready in 61.83 s. The 121 HTTP checks mapped to scenarios
took 2.490 s total. The 2015 other HTTP checks took 57.898 s total.
This is a cost breakdown. Some global checks may be mandatory. Preserve
failures, freshness and scope in any experiment. Collection reached 158
in 11.07 s and 1599 harness checks passed in 13.97 s.

Receipts in NextDish runs/nd058-387 through 390 and .local/nd058-217-readiness.
Testence outputs/s8155-20261221 contains cycle-387.json, button217.jsonl,
217-ready.log, harness-217.log and collect217.log.

All 32 configured IDs occur in scenario mappings across the entire
suite. The current preflight validates the full list for each plan.
There is no separately declared global group in this configuration.
Do not infer that any check can be dropped. A candidate batch mode
should first prove equivalence when a shared service fails between plans.

```powershell
$r=(Get-Content testence.json -Raw | ConvertFrom-Json).readiness
$mapped=@($r.scenarios.psobject.Properties | ForEach-Object {$_.Value} | Sort-Object -Unique)
Compare-Object ($r.checks.id | Sort-Object) $mapped
```
