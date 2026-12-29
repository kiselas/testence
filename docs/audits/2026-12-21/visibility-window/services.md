# S8-144 · Verify NextDish service settings before dispatch

Testence `c2c4ee1`, NextDish `fc0e1c59` on app base `04f436f9`,
receipt commit `d0405381`. Profile ru, Windows 11 build 26300,
CPython 3.13.11, Playwright 1.62.0, Chromium 151.0.7922.34 headless.
Local browser reuse, isolated contexts and one worker. No release,
app, CI, timeout or expected-result changes. The accepted cases use
their existing text calls. They do not measure opt-in uniqueness.

## Failure and repair

[nd058-218](nextdish.md) lost the worker environment. The main stand
was up. Reports stopped at the initial pipe read and the banquet
process never returned a receipt. The previous synthetic checks did
not exercise missing variables. In NextDish, `stand/service_environment.py`
now validates the local marker and expected settings before opening
the two report accounts, launching the worker or starting either
private banquet server. A failure names only the settings and the
PowerShell preparation command. Existing child-side checks remain.

The first harness collection used all 28 files. It failed before
execution. `stand/check_kitchen.py` is a standalone SQL audit in the
application interpreter. The new test also imported a module with
a testence marker while the plugin was off. Extracted the report
account context into `stand/report_session.py` and tested it directly.
Ran all 27 pytest modules. All 811 tests passed in 11.33 s, including
39 new controls. Both missing and wrong values for each of nine
settings stop both launch paths. Tests also cover marker errors,
root .env, multiple missing settings and prevention of report seeding.
A local check loaded the real stand shell, confirmed it passed, then
removed DB_DSN, REDIS_PORT, RABBITMQ_HOST and AUTH_SECRET_KEY in turn,
restoring each after rejection. No raw values were output.

## Evidence

Run `nd058-220` passed in 429.71 s. Both cases verified, one attempt
each. All 105 steps succeeded. CORE-266 retained 37 checks and CORE-443
retained 18. All 21 UI observations were bound. There were 14 API and
20 custom observations. The signed-link expiry step s48 waited 296206.5 ms.
The five long UI waits took 2905.3, 2991.0, 2864.0, 6980.3 and 8681.3 ms.
Do not infer a speedup from one unpaired run.

The [strict comparison](review_nextdish.py) rejected six corruptions,
then exited 1 against nd058-214 on the changed test digest. Preserve
this result. A separate inspection of the two verified runs 219 and 220
found identical variant, policy, plan, step sequence, assertion IDs,
claim IDs, oracle kinds and outcomes. Only the CORE-266 test file changed.
15 expected payloads differed. The five seed rows and the unchanged
snapshot differed only in profile, position, cohort and venue IDs.
For XLSX, CSV and PDF each generated run ID agreed between the exact
row label, row and status selectors, file name and final list within
each attempt. CORE-443 had no changed expectations.

## Handoff

Use the commands in [S8-142](nextdish.md) with a fresh ID in the
isolated application root. The exact local replay and case receipts
are in NextDish `docs/testcases/runs/2026-12-21-testence-service-environment.yaml`.
The last replay was 220. Its ignored logs and evidence are under
`tests_e2e/testence/.local/nd058-220-*.log` and `runs/nd058-220`.
Only the verified Vite and uvicorn processes created for this run
were stopped. The three dedicated containers returned to exited
status and no listeners remained on the nine stand ports.

For the harness, from `tests_e2e/testence` with a fresh output directory,

```powershell
$tv='D:/Projects/testence-s873/.venv/Scripts/python.exe'
$z='D:/Projects/testence-s873/outputs/s8147-20261221'
$checks = @(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py' | Sort-Object Name | ForEach-Object {"stand/"+$_.Name})
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp="$z/nd058-harness-b" --tb=short *> "$z/nd058-harness-b.log"
```

From Testence, keep the exact mismatch visible.

```powershell
$runs='D:/Projects/ai_rest_gid_nd058/tests_e2e/testence/runs'
uv run --no-sync python docs/audits/2026-12-21/visibility-window/review_nextdish.py "$runs/nd058-214" "$runs/nd058-220" *> "$z/nd058-review147.log"
```
